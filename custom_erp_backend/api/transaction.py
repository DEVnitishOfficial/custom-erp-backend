"""Transaction APIs for the Next.js document forms: selling (quotation, order, delivery,
invoice) and buying (purchase order, goods receipt, purchase bill).

URL: /api/method/custom_erp_backend.api.transaction.<function>

Desk recalculates a document in the browser as you type, with ERPNext's JavaScript
(about 7,000 lines). Our frontend has no copy of that code. Instead it sends the
document here while the user edits, and ERPNext's own Python fills and calculates it,
without saving. The save itself still goes through frappe.client.save, where ERPNext
validates and calculates again.
"""

import frappe
from erpnext.accounts.doctype.tax_withholding_entry.tax_withholding_entry import PurchaseTaxWithholding
from erpnext.accounts.party import get_party_details
from frappe import _
from frappe.utils import flt

SELLING = {"party_type": "Customer", "price_list_field": "selling_price_list"}
BUYING = {"party_type": "Supplier", "price_list_field": "buying_price_list"}

# Only these DocTypes can be prepared here. Add more as their screens are built.
SUPPORTED = {
	"Quotation": {**SELLING, "party_field": "party_name", "date_field": "transaction_date"},
	"Sales Order": {**SELLING, "party_field": "customer", "date_field": "transaction_date"},
	"Delivery Note": {**SELLING, "party_field": "customer", "date_field": "posting_date"},
	"Sales Invoice": {**SELLING, "party_field": "customer", "date_field": "posting_date"},
	"Purchase Order": {**BUYING, "party_field": "supplier", "date_field": "transaction_date"},
	"Purchase Receipt": {**BUYING, "party_field": "supplier", "date_field": "posting_date"},
	"Purchase Invoice": {**BUYING, "party_field": "supplier", "date_field": "posting_date"},
}

# Fields taken over from get_party_details when the customer or supplier changes: the
# addresses, GSTINs and place of supply (India Compliance), the tax template and its tax
# rows. A field the DocType lacks is skipped. (A supplier's TDS category goes on each
# purchase bill row, filled by set_missing_values; only a TDS group is on the header.)
PARTY_FIELDS = (
	"customer_name",
	"customer_address",
	"address_display",
	"shipping_address_name",
	"shipping_address",
	"company_address",
	"company_address_display",
	"company_gstin",
	"billing_address_gstin",
	"customer_gstin",
	"gst_category",
	"place_of_supply",
	"tax_category",
	"taxes_and_charges",
	"taxes",
	"selling_price_list",
	"price_list_currency",
	"currency",
	"payment_terms_template",
	"contact_person",
	"contact_display",
	"contact_email",
	"contact_mobile",
	"territory",
	"customer_group",
	# buying
	"supplier_name",
	"supplier_address",
	"supplier_gstin",
	"supplier_group",
	"billing_address",
	"billing_address_display",
	"shipping_address_display",
	"dispatch_address",
	"dispatch_address_display",
	"is_reverse_charge",
	"buying_price_list",
	"tax_withholding_group",
	"credit_to",
	"due_date",
)


@frappe.whitelist(methods=["POST"])
def prepare(doc: str | dict, party_changed: bool = False) -> dict:
	"""Fill and calculate a document without saving it.

	- party_changed: the customer or supplier was changed; take addresses, place of
	  supply, price list and taxes from ERPNext (get_party_details, which India
	  Compliance extends), replacing the old ones.
	- New rows get the DocType's defaults, as in a new Desk form (for example a
	  purchase bill row's "Consider for Tax Withholding").
	- Item rows with only item_code and qty get their name, UOM, rate from the price
	  list and GST rate, as Desk does when an item is picked.
	- Totals, taxes, rounding and the amount in words are calculated by ERPNext.
	- Purchase bills: TDS for the supplier's category (rate, threshold) is worked out
	  as on save, as a tax row that lowers the amount to pay.
	- Rows with a warehouse get the stock there now (actual_qty); rows of items not
	  kept in stock (services) get none.

	Returns the document as it would be saved. Nothing is written to the database.
	"""
	data = frappe.parse_json(doc) if isinstance(doc, str) else frappe._dict(doc)
	doctype = data.get("doctype")
	if doctype not in SUPPORTED:
		frappe.throw(_("Documents of type {0} can't be prepared here.").format(doctype))

	is_new = not data.get("name") or not frappe.db.exists(doctype, data.get("name"))
	if is_new:
		frappe.has_permission(doctype, "create", throw=True)
	else:
		frappe.has_permission(doctype, "write", doc=data.get("name"), throw=True)

	party_changed = frappe.parse_json(party_changed) if isinstance(party_changed, str) else party_changed
	config = SUPPORTED[doctype]

	frappe.db.savepoint("prepare_document")
	try:
		document = frappe.get_doc(data)
		document._set_defaults()

		party = document.get(config["party_field"])
		if party and party_changed:
			_apply_party_details(document, party, config)

		if document.get("items"):
			document.set_missing_values(for_validate=False)
			document.calculate_taxes_and_totals()
			if doctype == "Purchase Invoice":
				# Same call as PurchaseInvoice.validate; it recalculates the totals itself.
				PurchaseTaxWithholding(document).on_validate()
			if hasattr(document, "set_total_in_words"):
				document.set_total_in_words()

		result = document.as_dict(convert_dates_to_str=True)
		_refresh_stock(document, result)
		return result
	finally:
		# set_missing_values never writes, but roll back anything a hook might have done.
		frappe.db.rollback(save_point="prepare_document")


def _apply_party_details(document, party: str, config: dict):
	price_list_field = config["price_list_field"]
	details = get_party_details(
		party=party,
		party_type=config["party_type"],
		doctype=document.doctype,
		company=document.company,
		posting_date=document.get(config["date_field"]),
		price_list=document.get(price_list_field),
		currency=document.get("currency"),
	)
	# The old party's tax rows must not stay.
	document.set("taxes", [])
	for field in PARTY_FIELDS:
		if field in details and document.meta.has_field(field):
			# get_party_details gives no price list unless the party has one: keep the document's.
			if field == price_list_field and not details.get(field):
				continue
			document.set(field, details.get(field))
	if not document.get(price_list_field):
		settings = "Selling Settings" if config["party_type"] == "Customer" else "Buying Settings"
		document.set(price_list_field, frappe.db.get_single_value(settings, price_list_field))


def _refresh_stock(document, result: dict):
	"""ERPNext fills actual_qty once, when the item is picked; after a warehouse
	change it would show the old warehouse's stock. Read it again for every row.
	Items not kept in stock (services) get None, so the form shows no stock for them
	(as_dict would turn None into 0, so this works on the returned dict)."""
	items_field = document.meta.get_field("items")
	if not items_field or not frappe.get_meta(items_field.options).has_field("actual_qty"):
		return
	for row in result.get("items") or []:
		if not row.get("item_code"):
			continue
		if not frappe.get_cached_value("Item", row["item_code"], "is_stock_item"):
			row["actual_qty"] = None
		elif row.get("warehouse"):
			row["actual_qty"] = flt(
				frappe.db.get_value(
					"Bin", {"item_code": row["item_code"], "warehouse": row["warehouse"]}, "actual_qty"
				)
			)
