# custom-erp-backend

`custom_erp_backend` is Tyloones' Frappe app for the **custom-erp** product. It holds our backend code on top of ERPNext v16 and India Compliance: APIs for the Next.js frontend, new DocTypes, hooks and fixtures.

- **What stays standard:** ERPNext's flows, DocTypes and fields. We never edit `frappe`, `erpnext` or `india_compliance`. Anything we change or add goes into this app.
- **Requires:** `erpnext` and `india_compliance` (set in `required_apps` in `hooks.py`), so they are always installed before this app.
- **API paths** look like `/api/method/custom_erp_backend.<module>.<function>`.

> **Taking over this project?** What is finished, what is left and how to continue are in the custom-erp repo: [docs/12 – Status and handover](https://github.com/Tyloones-Development/custom-erp/blob/main/docs/12-status-and-handover.md) and, for Claude Code, [docs/13 – Context for Claude](https://github.com/Tyloones-Development/custom-erp/blob/main/docs/13-context-for-claude.md). The APIs are described in [docs/04 – Backend app](https://github.com/Tyloones-Development/custom-erp/blob/main/docs/04-backend-app.md).

## Where this app lives

Development runs in the dev container of the [custom-erp](https://github.com/Tyloones-Development/custom-erp) repo. Read its README first. In the dev bench, this repo sits here:

```
custom-erp/development/frappe-bench/apps/
├── frappe/  erpnext/  india_compliance/   (downloaded, never edited)
└── custom_erp_backend/                    ← this repo
```

## Folder structure

```
custom_erp_backend/                 ← repo root (bench installs apps from here)
├── custom_erp_backend/             ← the Python package
│   ├── api/                        APIs for the Next.js frontend (one file per area)
│   │   ├── session.py              who is logged in: roles, CSRF token, company, setup state
│   │   ├── transaction.py          prepare: fill and calculate a sales or buying document without saving
│   │   └── payment.py              prepare_payment: a Payment Entry from the invoices or bills it settles
│   ├── dev/sample_data.py          test data for the dev site (developer mode only)
│   ├── hooks.py                    how the app plugs into Frappe (events, overrides, fixtures)
│   ├── modules.txt                 the app's modules
│   ├── patches.txt  patches/       data migration patches
│   ├── custom_erp_backend/         the default module (DocTypes go here)
│   ├── config/  public/  templates/  www/
│   └── __init__.py                 app version
├── pyproject.toml                  Python package settings
├── .pre-commit-config.yaml         ruff, eslint, prettier, pyupgrade
├── LICENSE
└── README.md
```

## APIs

Our APIs live in `custom_erp_backend/api/`, one file per area. Call them at `/api/method/custom_erp_backend.api.<file>.<function>`. Standard ERPNext data (Sales Order, Customer, and so on) does not need our own API: use Frappe's built-in `/api/resource/...` and `/api/method/...`.

| Method | URL | Returns |
| --- | --- | --- |
| GET | `/api/method/custom_erp_backend.api.session.get_session_info` | Logged out: `{"user": "Guest"}`. Logged in: `user`, `full_name`, `csrf_token`, `roles`, `company`, `currency`, `companies`, `today`, `setup_complete`, `user_image`, `user_type`. |
| POST | `/api/method/custom_erp_backend.api.transaction.prepare` | `doc` (an unsaved Quotation, Sales Order, Delivery Note, Sales Invoice, Purchase Order, Purchase Receipt or Purchase Invoice), `party_changed`. Returns it filled and calculated by ERPNext (prices, addresses, GST, TDS, stock per row), without saving. |
| POST | `/api/method/custom_erp_backend.api.payment.prepare_payment` | Builds an unsaved Payment Entry (receive or pay) with ERPNext's `get_payment_entry`, allocated to the given invoices or bills. |

**Why `get_session_info` exists:** Frappe accepts POST, PUT and DELETE from a logged-in user only with the session's CSRF token in the `X-Frappe-CSRF-Token` header. Desk gets the token from its page HTML. Our Next.js frontend has no such page, so it asks this API.

## Installation

In the custom-erp dev container (the bench folder is `/workspace/development/frappe-bench`):

```bash
cd /workspace/development/frappe-bench
bench get-app git@github.com:Tyloones-Development/custom-erp-backend.git --branch main
bench --site dev.localhost install-app custom_erp_backend
```

## Contributing

This app uses `pre-commit` for code formatting and linting. Enable it once:

```bash
cd apps/custom_erp_backend
pre-commit install
```

Pre-commit runs these tools:

- ruff
- eslint
- prettier
- pyupgrade

## License

MIT. See [LICENSE](LICENSE).
