from odoo import fields, models


class DrvoPermissionLog(models.Model):
    _name = 'drvo.permission.log'
    _description = 'DRVO finance permission change'
    _order = 'id desc'

    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    changed_by = fields.Many2one('res.users', required=True, readonly=True)
    user_id = fields.Many2one('res.users', string='Accountant', required=True, readonly=True)
    summary = fields.Text(required=True, readonly=True)
