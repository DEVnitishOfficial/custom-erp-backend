"""Payment APIs for the Next.js Receivables and Payables screens.

URL: /api/method/custom_erp_backend.api.payment.<function>

Desk makes a Payment Entry in the browser ("Create → Payment", then "Get Outstanding
Invoices" and allocating by hand), with JavaScript our frontend does not have. Here
ERPNext's own get_payment_entry builds it from the first invoice, and the user's split
across invoices and their mode of payment are put in. Nothing is saved: the form saves
the returned document with frappe.client.save, where ERPNext validates it again.
"""

import frappe
from erpnext.accounts.doctype.journal_entry.journal_entry import get_default_bank_cash_account
from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry, get_reference_details
from frappe import _
from frappe.utils import flt

# The invoices a payment can be allocated against here.
REFERENCE_DOCTYPES = ("Sales Invoice", "Purchase Invoice")


@frappe.whitelist(methods=["POST"])
def prepare_payment(
	allocations: str | list,
	paid_amount: float | None = None,
	mode_of_payment: str | None = None,
	posting_date: str | None = None,
) -> dict:
	"""A Payment Entry for one party's invoices, filled by ERPNext but not saved.

	- allocations: [{"reference_doctype": "Sales Invoice", "reference_name": "SINV-…",
	  "allocated_amount": 1000}, …], all for the same customer or supplier. A Sales Invoice
	  makes a "Receive" entry, a Purchase Invoice a "Pay" entry (net of TDS: ERPNext's
	  outstanding amount already leaves the TDS out).
	- paid_amount: what was paid; empty means the sum of the allocations. More than that
	  stays unallocated (an advance), as in Desk.
	- mode_of_payment: its account for the company (Mode of Payment Account) becomes the
	  bank or cash account; empty keeps ERPNext's default.

	Returns the Payment Entry as it would be saved.
	"""
	rows = frappe.parse_json(allocations) if isinstance(allocations, str) else allocations
	rows = [frappe._dict(r) for r in rows or [] if flt(r.get("allocated_amount")) > 0]
	if not rows:
		frappe.throw(_("Allocate the payment to at least one invoice."))
	if any(r.reference_doctype not in REFERENCE_DOCTYPES for r in rows):
		frappe.throw(_("Payments can be allocated to sales and purchase invoices only."))

	total = sum(flt(r.allocated_amount) for r in rows)
	paid = flt(paid_amount) or total
	if paid < total:
		frappe.throw(_("The amount paid is less than the amounts allocated."))

	first = rows[0]
	# Checks Payment Entry create and the invoice's read permission.
	pe = get_payment_entry(first.reference_doctype, first.reference_name, party_amount=paid)

	party_account = pe.paid_from if pe.payment_type == "Receive" else pe.paid_to
	pe.set("references", [])
	for row in rows:
		party = frappe.db.get_value(row.reference_doctype, row.reference_name, pe.party_type.lower())
		if party != pe.party:
			frappe.throw(_("{0} is not for {1}.").format(row.reference_name, pe.party))
		details = get_reference_details(
			row.reference_doctype,
			row.reference_name,
			pe.party_account_currency,
			pe.party_type,
			pe.party,
			party_account,
		)
		pe.append(
			"references",
			{
				"reference_doctype": row.reference_doctype,
				"reference_name": row.reference_name,
				"allocated_amount": flt(row.allocated_amount),
				**{k: v for k, v in details.items() if k != "allocated_amount"},
			},
		)

	if mode_of_payment:
		_set_bank_account(pe, mode_of_payment)
	if posting_date:
		pe.posting_date = posting_date

	pe.paid_amount = paid
	pe.received_amount = paid  # same currency: the company's

	frappe.db.savepoint("prepare_payment")
	try:
		pe.setup_party_account_field()
		pe.set_missing_values()
		pe.set_missing_ref_details(force=True)
		pe.set_exchange_rate()
		pe.set_amounts()
		pe.set_title()
		return pe.as_dict(convert_dates_to_str=True)
	finally:
		frappe.db.rollback(save_point="prepare_payment")


def _set_bank_account(pe, mode_of_payment: str):
	"""The company's account for this mode of payment (Cash → Cash - TS, Wire Transfer → the bank)."""
	mode_type = frappe.get_cached_value("Mode of Payment", mode_of_payment, "type") or "Bank"
	bank = get_default_bank_cash_account(
		pe.company, mode_type, mode_of_payment=mode_of_payment, fetch_balance=False
	)
	if not bank or not bank.get("account"):
		frappe.throw(_("Mode of payment {0} has no account for {1}.").format(mode_of_payment, pe.company))

	pe.mode_of_payment = mode_of_payment
	if pe.payment_type == "Receive":
		pe.paid_to = bank.account
		pe.paid_to_account_currency = bank.account_currency
		pe.paid_to_account_type = frappe.db.get_value("Account", bank.account, "account_type")
	else:
		pe.paid_from = bank.account
		pe.paid_from_account_currency = bank.account_currency
		pe.paid_from_account_type = frappe.db.get_value("Account", bank.account, "account_type")
