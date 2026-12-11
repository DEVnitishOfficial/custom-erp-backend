# custom-erp-backend

`custom_erp_backend` is Tyloones' Frappe app for the **custom-erp** product. It holds our backend code on top of ERPNext v16 and India Compliance: APIs for the Next.js frontend, new DocTypes, hooks and fixtures.

- **What stays standard:** ERPNext's flows, DocTypes and fields. We never edit `frappe`, `erpnext` or `india_compliance`. Anything we change or add goes into this app.
- **Requires:** `erpnext` and `india_compliance` (set in `required_apps` in `hooks.py`), so they are always installed before this app.
- **API paths** look like `/api/method/custom_erp_backend.<module>.<function>`.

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
