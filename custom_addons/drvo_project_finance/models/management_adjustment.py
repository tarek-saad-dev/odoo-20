from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class DrvoManagementAdjustment(models.Model):
    """Management-only estimate applied to a project's profitability.

    It never creates or changes a journal entry: official accounting stays complete and unchanged.
    A real expense must be recorded through its normal accounting document instead.
    """
    _name = 'drvo.management.adjustment'
    _description = 'Management adjustment (estimate, outside the ledger)'
    _inherit = ['mail.thread']
    _order = 'date desc, id desc'

    name = fields.Char(string='Reference', readonly=True, copy=False, default='/')
    project_id = fields.Many2one('project.project', required=True, index=True, tracking=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company, index=True)
    currency_id = fields.Many2one(related='company_id.currency_id', store=True)
    date = fields.Date(required=True, default=fields.Date.context_today, tracking=True)
    adjustment_type = fields.Selection([
        ('cost_allocation', 'Cost allocation'),
        ('provision', 'Provision / estimate'),
        ('other', 'Other'),
    ], required=True, default='cost_allocation', tracking=True)
    category = fields.Char()
    description = fields.Text(required=True, tracking=True)
    amount = fields.Monetary(required=True, tracking=True, help='Positive amount that reduces management profit.')
    state = fields.Selection([
        ('confirmed', 'Confirmed'),
        ('cancelled', 'Cancelled'),
    ], default='confirmed', required=True, tracking=True, copy=False)
    confirmed_by = fields.Many2one('res.users', readonly=True, copy=False)
    confirmed_at = fields.Datetime(readonly=True, copy=False)
    cancel_reason = fields.Text(readonly=True, copy=False)
    cancelled_by = fields.Many2one('res.users', readonly=True, copy=False)
    source_reference = fields.Char(help='Optional reference to the source of the estimate.')
    client_token = fields.Char(index=True, copy=False, readonly=True)

    _client_token_uniq = models.Constraint(
        'unique (client_token, company_id)',
        'This adjustment was already submitted.',
    )

    @api.constrains('amount')
    def _check_amount(self):
        for adj in self:
            if adj.amount <= 0:
                raise ValidationError(_('The adjustment amount must be greater than zero.'))

    @api.constrains('project_id', 'company_id')
    def _check_project_company(self):
        for adj in self:
            if adj.project_id.company_id and adj.project_id.company_id != adj.company_id:
                raise ValidationError(_('The project belongs to another company.'))

    @api.model_create_multi
    def create(self, vals_list):
        now = fields.Datetime.now()
        for vals in vals_list:
            if vals.get('name', '/') == '/':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'drvo.management.adjustment', sequence_date=vals.get('date')) or '/'
            vals.setdefault('confirmed_by', self.env.uid)
            vals.setdefault('confirmed_at', now)
        return super().create(vals_list)

    def write(self, vals):
        protected = {'project_id', 'amount', 'date', 'company_id'}
        if protected & set(vals) and any(adj.state == 'cancelled' for adj in self):
            raise UserError(_('A cancelled adjustment cannot be changed.'))
        return super().write(vals)

    def unlink(self):
        raise UserError(_('Adjustments are never deleted. Cancel the adjustment with a reason instead.'))

    def action_cancel(self, reason):
        reason = (reason or '').strip()
        if not reason:
            raise UserError(_('Please give a reason for the cancellation.'))
        for adj in self:
            if adj.state == 'cancelled':
                continue
            adj.write({'state': 'cancelled', 'cancel_reason': reason, 'cancelled_by': self.env.uid})
            adj.message_post(body=_('Cancelled: %s', reason))
        return True
