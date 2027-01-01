# DRVO custom add-ons

Add-ons maintained by DRVO TECH on top of stock Odoo 20 Community. Nothing in `odoo/` or `addons/` is modified.

| Add-on | Purpose | Install where |
|---|---|---|
| `drvo_project_finance` | Project finance service: figures from posted analytic lines, management adjustments (never journal entries), finance roles and permissions, quick entry through native invoices and the payment wizard. | Any database that needs it |
| `drvo_finance_workspace` | Arabic-first RTL workspace (OWL client action) on top of `drvo_project_finance`. | Any database that needs it |
| `drvo_finance_demo` | Synthetic demonstration company, projects, transactions and users; blocks all outgoing email. | **Demo database only** |

## Rules

- Security is enforced on the server (`ir.access`, groups, service checks). The workspace only hides what the server refuses anyway.
- Financial records are created only through the ORM and Odoo's own methods (`action_post`, `account.payment.register`). No SQL writes.
- Management adjustments are separate records, visible to the management role only. Cancelling keeps the record and the reason; deleting is refused.
- No credentials in this repository. Demo passwords are generated on the server.

## Tests

```
odoo-bin -d <db> -i drvo_finance_demo --test-enable --test-tags /drvo_finance_demo --stop-after-init
```

Run them only on a throwaway database: installing `drvo_finance_demo` loads the demo company into it.

## Server

`addons_path` must end with `/opt/odoo20/src/custom_addons`. The demo database is managed by
`ops/odoo-20-demo.sh` in `drvo-infrastructure`.
