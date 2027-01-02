{
    'name': 'DRVO ERP Branding',
    'summary': 'DRVO ERP name, logo, colors, favicon, share image and /app addresses across the web client and login',
    'description': """
Presents the system as DRVO ERP: login page, page titles, favicon, share (Open Graph) image,
brand colors, user menu, error dialog titles, the bot's name, and browser addresses under /app
instead of /odoo. Stock Odoo files are not modified: everything is done with template inheritance,
a controller override and the router hooks Odoo provides for custom web clients.
""",
    'version': '20.0.0.1.1',
    'category': 'Hidden',
    'author': 'DRVO TECH',
    'license': 'LGPL-3',
    'depends': ['web', 'mail', 'mail_bot'],
    'data': [
        'views/branding_templates.xml',
        'data/branding_data.xml',
    ],
    'assets': {
        'web._assets_primary_variables': [
            ('prepend', 'drvo_branding/static/src/scss/primary_variables.scss'),
        ],
        'web.assets_frontend': [
            'drvo_branding/static/src/scss/login.scss',
        ],
        'web.assets_backend': [
            'drvo_branding/static/src/js/branding.js',
        ],
    },
    'installable': True,
}
