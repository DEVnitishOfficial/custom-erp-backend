"""Session APIs for the Next.js frontend.

URL: /api/method/custom_erp_backend.api.session.<function>
"""

import frappe
from frappe.sessions import get_csrf_token
from frappe.utils import get_fullname, nowdate


@frappe.whitelist(allow_guest=True, methods=["GET"])
def get_session_info() -> dict:
	"""Return who is logged in, and what the app frame needs to show them.

	For a logged-in user it returns:
	- user, full_name, user_image, user_type ("System User" can use the app;
	  "Website User" cannot)
	- roles: the user's ERPNext roles; the frontend shows only the menu items they allow
	- company, currency: the user's default company and its currency
	- companies: the companies the user may see
	- today: today's date on the server ("YYYY-MM-DD", system time zone), so the
	  browser's clock or time zone never decides a posting date
	- setup_complete: False until the setup wizard has run
	- csrf_token: the frontend must send it in the `X-Frappe-CSRF-Token` header with
	  every POST, PUT and DELETE request. Desk gets the same token from its page HTML;
	  a separate frontend has to ask for it.
	"""
	user = frappe.session.user
	if user == "Guest":
		return {"user": "Guest"}

	user_image, user_type = frappe.get_cached_value("User", user, ["user_image", "user_type"])
	company = frappe.defaults.get_user_default("Company")

	return {
		"user": user,
		"full_name": get_fullname(user),
		"user_image": user_image,
		"user_type": user_type,
		"roles": frappe.get_roles(user),
		"company": company,
		"currency": frappe.get_cached_value("Company", company, "default_currency") if company else None,
		"companies": _get_companies(company),
		"today": nowdate(),
		"setup_complete": frappe.is_setup_complete(),
		"csrf_token": get_csrf_token(),
	}


def _get_companies(default: str | None) -> list[str]:
	"""Companies the user may read (their User Permissions apply)."""
	try:
		return frappe.get_list("Company", pluck="name", order_by="name asc", limit_page_length=0)
	except frappe.PermissionError:
		return [default] if default else []
