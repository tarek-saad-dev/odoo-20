from odoo import fields, models


class AccountAccount(models.Model):
    _inherit = 'account.account'

    drvo_quick_entry = fields.Boolean(
        string='Offer in DRVO quick entry',
        help='Show this income or expense account as a category in the DRVO quick entry.',
    )
