{
    'name': 'DRVO Finance Workspace',
    'summary': 'Arabic-first finance workspace for projects: dashboard, projects, quick entry, management view, reports',
    'description': """
An RTL workspace inside Odoo for project finance. It reads posted accounting figures through
drvo_project_finance and opens native Odoo records for the details. Access is enforced on the server;
the workspace only hides what the server already refuses.
""",
    'version': '20.0.0.1.1',
    'category': 'Accounting/Accounting',
    'author': 'DRVO TECH',
    'license': 'LGPL-3',
    'depends': ['drvo_project_finance', 'drvo_branding', 'web'],
    'data': [
        'views/workspace_actions.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'drvo_finance_workspace/static/src/scss/*.scss',
            'drvo_finance_workspace/static/src/js/**/*.js',
            'drvo_finance_workspace/static/src/xml/**/*.xml',
        ],
    },
    'installable': True,
    'application': True,
}
