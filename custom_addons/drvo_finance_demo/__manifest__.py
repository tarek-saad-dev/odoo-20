{
    'name': 'DRVO Finance Demo Data',
    'summary': 'Synthetic company, projects, transactions and users for the DRVO ERP Finance sales preview',
    'description': """
Demo-only module. Install it only in an isolated demonstration database.

Loads a synthetic Egyptian company in EGP, three projects with posted invoices, bills and payments,
and three demo users (accountant, financial manager, management). Loading is idempotent: running it
again does not duplicate anything. All partners use example.com addresses and outgoing mail is disabled.
""",
    'version': '20.0.0.1.1',
    'category': 'Hidden',
    'author': 'DRVO TECH',
    'license': 'LGPL-3',
    'depends': ['drvo_project_finance', 'drvo_finance_workspace', 'l10n_eg', 'contacts'],
    'data': ['data/demo_settings.xml'],
    'post_init_hook': 'post_init_hook',
    'installable': True,
}
