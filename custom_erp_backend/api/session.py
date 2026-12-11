"""Session APIs for the Next.js frontend.

URL: /api/method/custom_erp_backend.api.session.<function>
"""

import frappe
from frappe.sessions import get_csrf_token
from frappe.utils import get_fullname


@frappe.whitelist(allow_guest=True, methods=["GET"])
def get_session_info() -> dict:
	"""Return who is logged in.

	For a logged-in user it also returns the CSRF token. The frontend must send it in the
	`X-Frappe-CSRF-Token` header with every POST, PUT and DELETE request. Desk gets the same
	token from its page HTML; a separate frontend has to ask for it.
	"""
	user = frappe.session.user
	if user == "Guest":
		return {"user": "Guest"}

	return {
		"user": user,
		"full_name": get_fullname(user),
		"csrf_token": get_csrf_token(),
	}
