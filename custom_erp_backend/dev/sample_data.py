"""Sample data for development: a GST-registered company, items and customers.

Run it (developer mode only; safe to run again, it skips what exists):

    bench --site dev.localhost execute custom_erp_backend.dev.sample_data.create

What it makes, so selling screens can be tried with real GST:
- the default company becomes GST-registered in Delhi (a test GSTIN and a company address),
  only if it has no GSTIN yet
- 5 items (4 goods, 1 service) with HSN/SAC codes, 18% GST and selling prices
- 50 of each stock item in the company's default warehouse (a submitted Material Receipt),
  only for items with no stock there, so deliveries can be submitted
- 4 customers: in Delhi (in-state, CGST + SGST), in Maharashtra and Karnataka
  (out-of-state, IGST), and an unregistered walk-in customer

The GSTINs are made up but pass the check digit, so India Compliance accepts them.
Never run this on a real site.
"""

import frappe

CODE_POINT_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"

ITEMS = [
	# item_code, item_name, item_group, hsn, gst template rate, stock item, uom, price
	("CHAIR-ERGO", "Ergonomic Office Chair", "Products", "940320", 18, 1, "Nos", 8500),
	("DESK-STD", "Standard Office Desk", "Products", "940320", 18, 1, "Nos", 12000),
	("LAPTOP-14", "Laptop 14 inch", "Products", "847130", 18, 1, "Nos", 56000),
	("KEYBOARD-W", "Wireless Keyboard", "Products", "847160", 18, 1, "Nos", 1450),
	("SETUP-HR", "Installation and setup (per hour)", "Services", "998314", 18, 0, "Hour", 750),
]

CUSTOMERS = [
	# name, state, state code, city, pincode, PAN-like middle part (None = unregistered)
	("Sharma Traders", "Delhi", "07", "New Delhi", "110005", "AAKFS1234B"),
	("Kiran Retail", "Maharashtra", "27", "Mumbai", "400001", "AAGCK5678C"),
	("Nova Systems", "Karnataka", "29", "Bengaluru", "560001", "AAECN9012D"),
	("Walk-in Customer", "Delhi", "07", "New Delhi", "110001", None),
]


def make_gstin(state_code: str, pan: str) -> str:
	"""A GSTIN with a correct check digit (same algorithm as India Compliance)."""
	body = f"{state_code}{pan}1Z"
	factor, total, mod = 1, 0, len(CODE_POINT_CHARS)
	for char in body:
		digit = factor * CODE_POINT_CHARS.find(char)
		total += (digit // mod) + (digit % mod)
		factor = 2 if factor == 1 else 1
	return body + CODE_POINT_CHARS[(mod - (total % mod)) % mod]


def create():
	if not frappe.conf.developer_mode:
		frappe.throw("Sample data is for development sites only (developer_mode is off).")

	company = frappe.defaults.get_global_default("company") or frappe.get_all("Company", pluck="name")[0]
	abbr = frappe.get_cached_value("Company", company, "abbr")

	_register_company(company)
	for row in ITEMS:
		_make_item(company, abbr, *row)
	for row in CUSTOMERS:
		_make_customer(*row)
	_add_opening_stock(company)

	frappe.db.commit()
	print(f"Sample data ready for {company}.")


def _register_company(company: str):
	if frappe.db.get_value("Company", company, "gstin"):
		print(f"Company {company} already has a GSTIN, left as it is.")
		return

	gstin = make_gstin("07", "AAICT4321E")
	address = frappe.get_doc(
		{
			"doctype": "Address",
			"address_title": company,
			"address_type": "Billing",
			"address_line1": "12 Connaught Place",
			"city": "New Delhi",
			"state": "Delhi",
			"pincode": "110001",
			"country": "India",
			"gstin": gstin,
			"gst_category": "Registered Regular",
			"is_your_company_address": 1,
			"is_primary_address": 1,
			"links": [{"link_doctype": "Company", "link_name": company}],
		}
	).insert(ignore_permissions=True)

	frappe.db.set_value("Company", company, {"gstin": gstin, "gst_category": "Registered Regular"})
	print(f"Company {company}: GSTIN {gstin}, address {address.name}")


def _make_item(company, abbr, code, name, group, hsn, rate, is_stock, uom, price):
	if not frappe.db.exists("Item", code):
		frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": code,
				"item_name": name,
				"item_group": group,
				"gst_hsn_code": hsn,
				"is_stock_item": is_stock,
				"stock_uom": uom,
				"include_item_in_manufacturing": 0,
				"taxes": [{"item_tax_template": f"GST {rate}% - {abbr}"}],
			}
		).insert(ignore_permissions=True)
		print(f"Item {code}")

	price_list = frappe.db.get_single_value("Selling Settings", "selling_price_list") or "Standard Selling"
	if not frappe.db.exists("Item Price", {"item_code": code, "price_list": price_list}):
		frappe.get_doc(
			{"doctype": "Item Price", "item_code": code, "price_list": price_list, "price_list_rate": price}
		).insert(ignore_permissions=True)


def _make_customer(name, state, state_code, city, pincode, pan):
	if frappe.db.exists("Customer", name):
		return

	gstin = make_gstin(state_code, pan) if pan else None
	category = "Registered Regular" if gstin else "Unregistered"
	frappe.get_doc(
		{
			"doctype": "Customer",
			"customer_name": name,
			"customer_type": "Company" if gstin else "Individual",
			"gstin": gstin,
			"gst_category": category,
		}
	).insert(ignore_permissions=True)

	frappe.get_doc(
		{
			"doctype": "Address",
			"address_title": name,
			"address_type": "Billing",
			"address_line1": "1 Main Road",
			"city": city,
			"state": state,
			"pincode": pincode,
			"country": "India",
			"gstin": gstin,
			"gst_category": category,
			"is_primary_address": 1,
			"is_shipping_address": 1,
			"links": [{"link_doctype": "Customer", "link_name": name}],
		}
	).insert(ignore_permissions=True)
	print(f"Customer {name} ({state}, {gstin or 'unregistered'})")


def _add_opening_stock(company: str):
	"""Stock to deliver from: 50 of each stock item at 60% of its selling price."""
	warehouse = frappe.get_cached_value("Company", company, "default_warehouse")
	if not warehouse:
		print("The company has no default warehouse: no stock added.")
		return

	rows = []
	for code, _name, _group, _hsn, _rate, is_stock, _uom, price in ITEMS:
		if not is_stock:
			continue
		if frappe.db.get_value("Bin", {"item_code": code, "warehouse": warehouse}, "actual_qty"):
			continue
		rows.append(
			{"item_code": code, "qty": 50, "t_warehouse": warehouse, "basic_rate": round(price * 0.6)}
		)

	if not rows:
		return
	entry = frappe.get_doc(
		{
			"doctype": "Stock Entry",
			"stock_entry_type": "Material Receipt",
			"company": company,
			"items": rows,
		}
	)
	entry.insert()
	entry.submit()
	print(f"Stock added in {warehouse}: {entry.name}.")
