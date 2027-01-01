{
    'name': 'DRVO Project Finance',
    'summary': 'Project profitability from posted accounting, management adjustments and limited finance permissions',
    'description': """
Reusable DRVO ERP backend:

* Project financial figures computed from posted journal items on each project's analytic account
  (no parallel ledger, no SQL writes).
* Management-only estimated adjustments, kept outside the official ledger, with audit trail.
* Finance roles (accountant, financial manager, management) and a small set of permissions that
  management can grant to accountants, enforced on the server.
""",
    'version': '20.0.0.1.0',
    'category': 'Accounting/Accounting',
    'author': 'DRVO TECH',
    'license': 'LGPL-3',
    'depends': ['account', 'analytic', 'project', 'project_account', 'mail'],
    'data': [
        'security/groups.xml',
        'security/ir.access.csv',
        'data/sequence.xml',
        'views/adjustment_views.xml',
    ],
    'installable': True,
    'application': False,
}
