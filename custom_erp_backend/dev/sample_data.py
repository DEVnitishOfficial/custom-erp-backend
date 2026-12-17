"""Sample data for development: a GST-registered company, items and customers.

Run it (developer mode only; safe to run again, it skips what exists):

    bench --site dev.localhost execute custom_erp_backend.dev.sample_data.create

What it makes, so the selling and buying screens can be tried with real GST and TDS:
- the default company becomes GST-registered in Delhi (a test GSTIN and a company address),
  only if it has no GSTIN yet
- 6 items (4 goods, 2 services) with HSN/SAC codes, 18% GST, selling prices and buying
  prices (60% of the selling price)
- 50 of each stock item in the company's default warehouse, as opening stock (a Stock
  Reconciliation "Opening Stock" against the Temporary Opening account, so it is not
  counted as income or expense), only for items with no stock there, so deliveries can be
  submitted
- an expense account "Professional Fees" under Indirect Expenses, the expense account of
  the consulting item, so a consultant's bill is not booked as cost of goods sold
- 4 customers: in Delhi (in-state, CGST + SGST), in Maharashtra and Karnataka
  (out-of-state, IGST), and an unregistered walk-in customer
- 3 suppliers with PAN and GSTIN: a goods supplier in Delhi (no TDS), a consultant in
  Maharashtra (TDS 194J, professional fees 10%) and a contractor in Karnataka (TDS 194C, 2%).
  The TDS categories are India Compliance's.
- a bank account "HDFC Bank" under Bank Accounts, the company's default bank account, used
  by the bank modes of payment (Wire Transfer, Cheque, Bank Draft)
- a "Rejected Goods" warehouse, for goods refused at receipt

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
	("CONSULT-HR", "Consulting (per hour)", "Services", "998311", 18, 0, "Hour", 2500),
]

# Buying prices are this share of the selling price.
BUYING_SHARE = 0.6

CUSTOMERS = [
	# name, state, state code, city, pincode, PAN-like middle part (None = unregistered)
	("Sharma Traders", "Delhi", "07", "New Delhi", "110005", "AAKFS1234B"),
	("Kiran Retail", "Maharashtra", "27", "Mumbai", "400001", "AAGCK5678C"),
	("Nova Systems", "Karnataka", "29", "Bengaluru", "560001", "AAECN9012D"),
	("Walk-in Customer", "Delhi", "07", "New Delhi", "110001", None),
]


SUPPLIERS = [
	# name, supplier group, state, state code, city, pincode, PAN, TDS category (None = no TDS)
	("Apex Furniture Supplies", "Local", "Delhi", "07", "New Delhi", "110020", "AAFCA4321P", None),
	(
		"Bright Consulting LLP",
		"Services",
		"Maharashtra",
		"27",
		"Pune",
		"411001",
		"AAKFB7788Q",
		"Professional Fees - Company",
	),
	(
		"Metro Contractors",
		"Services",
		"Karnataka",
		"29",
		"Bengaluru",
		"560002",
		"AAHFM5566R",
		"Payment to Contractors (Others) - Company",
	),
]

BANK_ACCOUNT = "HDFC Bank"
REJECTED_WAREHOUSE = "Rejected Goods"
BANK_MODES = ("Wire Transfer", "Cheque", "Bank Draft")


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
	for row in SUPPLIERS:
		_make_supplier(*row)
	_make_bank_account(company, abbr)
	_make_rejected_warehouse(company)
	_make_professional_fees_account(company, abbr)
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

	selling = frappe.db.get_single_value("Selling Settings", "selling_price_list") or "Standard Selling"
	buying = frappe.db.get_single_value("Buying Settings", "buying_price_list") or "Standard Buying"
	for price_list, rate in ((selling, price), (buying, round(price * BUYING_SHARE))):
		if not frappe.db.exists("Item Price", {"item_code": code, "price_list": price_list}):
			frappe.get_doc(
				{
					"doctype": "Item Price",
					"item_code": code,
					"price_list": price_list,
					"price_list_rate": rate,
				}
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


def _make_supplier(name, group, state, state_code, city, pincode, pan, tds_category):
	if frappe.db.exists("Supplier", name):
		return

	gstin = make_gstin(state_code, pan)
	frappe.get_doc(
		{
			"doctype": "Supplier",
			"supplier_name": name,
			"supplier_group": group,
			"supplier_type": "Company",
			"pan": pan,
			"gstin": gstin,
			"gst_category": "Registered Regular",
			"tax_withholding_category": tds_category,
		}
	).insert(ignore_permissions=True)

	frappe.get_doc(
		{
			"doctype": "Address",
			"address_title": name,
			"address_type": "Billing",
			"address_line1": "5 Industrial Area",
			"city": city,
			"state": state,
			"pincode": pincode,
			"country": "India",
			"gstin": gstin,
			"gst_category": "Registered Regular",
			"is_primary_address": 1,
			"links": [{"link_doctype": "Supplier", "link_name": name}],
		}
	).insert(ignore_permissions=True)
	print(f"Supplier {name} ({state}, {gstin}, TDS: {tds_category or 'none'})")


def _make_bank_account(company: str, abbr: str):
	"""A bank account for payments: the company's default, and the bank modes of payment use it."""
	account = f"{BANK_ACCOUNT} - {abbr}"
	if not frappe.db.exists("Account", account):
		parent = frappe.db.get_value(
			"Account", {"company": company, "account_type": "Bank", "is_group": 1}, "name"
		)
		frappe.get_doc(
			{
				"doctype": "Account",
				"account_name": BANK_ACCOUNT,
				"company": company,
				"parent_account": parent,
				"account_type": "Bank",
				"account_currency": frappe.get_cached_value("Company", company, "default_currency"),
			}
		).insert(ignore_permissions=True)
		print(f"Bank account {account}")

	if not frappe.get_cached_value("Company", company, "default_bank_account"):
		frappe.db.set_value("Company", company, "default_bank_account", account)

	for mode in BANK_MODES:
		mode_doc = frappe.get_doc("Mode of Payment", mode)
		if not any(row.company == company for row in mode_doc.accounts):
			mode_doc.append("accounts", {"company": company, "default_account": account})
			mode_doc.save(ignore_permissions=True)


def _make_rejected_warehouse(company: str):
	if frappe.db.exists("Warehouse", {"warehouse_name": REJECTED_WAREHOUSE, "company": company}):
		return
	parent = frappe.db.get_value("Warehouse", {"company": company, "is_group": 1}, "name")
	warehouse = frappe.get_doc(
		{
			"doctype": "Warehouse",
			"warehouse_name": REJECTED_WAREHOUSE,
			"company": company,
			"parent_warehouse": parent,
		}
	).insert(ignore_permissions=True)
	print(f"Warehouse {warehouse.name}")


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
			{
				"item_code": code,
				"qty": 50,
				"warehouse": warehouse,
				"valuation_rate": round(price * BUYING_SHARE),
			}
		)

	if not rows:
		return
	# Opening stock is balanced against Temporary Opening (an asset account), as ERPNext's
	# opening-stock flow does; a Material Receipt would book it as Stock Adjustment, an expense.
	temporary = frappe.db.get_value(
		"Account", {"company": company, "account_type": "Temporary", "is_group": 0}, "name"
	)
	entry = frappe.get_doc(
		{
			"doctype": "Stock Reconciliation",
			"purpose": "Opening Stock",
			"company": company,
			"expense_account": temporary,
			"items": rows,
		}
	)
	entry.insert()
	entry.submit()
	print(f"Opening stock in {warehouse}: {entry.name}.")


def _make_professional_fees_account(company: str, abbr: str):
	"""An expense account for consultants' bills, set on the consulting item."""
	account = f"Professional Fees - {abbr}"
	if not frappe.db.exists("Account", account):
		parent = frappe.db.get_value(
			"Account", {"company": company, "account_name": "Indirect Expenses", "is_group": 1}, "name"
		)
		frappe.get_doc(
			{
				"doctype": "Account",
				"account_name": "Professional Fees",
				"company": company,
				"parent_account": parent,
				"root_type": "Expense",
			}
		).insert(ignore_permissions=True)
		print(f"Expense account {account}")

	item = frappe.get_doc("Item", "CONSULT-HR")
	row = next((d for d in item.item_defaults if d.company == company), None)
	if not row:
		row = item.append("item_defaults", {"company": company})
	if row.expense_account != account:
		row.expense_account = account
		item.save(ignore_permissions=True)
		print(f"CONSULT-HR expenses go to {account}")
