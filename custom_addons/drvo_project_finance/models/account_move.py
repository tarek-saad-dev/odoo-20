from odoo import _, fields, models
from odoo.exceptions import AccessError

# Permission a restricted accountant needs to post each kind of document.
POST_PERMISSION = {
    'in_invoice': 'drvo_project_finance.group_perm_create_expense',
    'in_refund': 'drvo_project_finance.group_perm_create_expense',
    'out_invoice': 'drvo_project_finance.group_perm_create_revenue',
    'out_refund': 'drvo_project_finance.group_perm_create_revenue',
}


class AccountMove(models.Model):
    _inherit = 'account.move'

    # Set by the DRVO quick entry so that a repeated submission returns the first document
    # instead of creating a second one.
    drvo_client_token = fields.Char(index=True, copy=False, readonly=True)

    _drvo_client_token_uniq = models.Constraint(
        'unique (drvo_client_token, company_id)',
        'This transaction was already submitted.',
    )

    def _drvo_check_post_permission(self):
        """Accountants limited by DRVO permissions may only post the document kinds they were granted.

        Applies in every screen (quick entry and native forms). Financial managers, management,
        other users and superuser operations are not restricted here.
        """
        if self.env.su:
            return
        user = self.env.user
        if not user.has_group('drvo_project_finance.group_drvo_accountant') \
                or user.has_group('drvo_project_finance.group_drvo_financial_manager'):
            return
        for move in self:
            xmlid = POST_PERMISSION.get(move.move_type)
            if xmlid and not user.has_group(xmlid):
                kind = _('expenses') if move.move_type.startswith('in_') else _('revenues')
                raise AccessError(_('You are not allowed to record %(kind)s. Ask management to grant this permission.',
                                    kind=kind))

    def action_post(self):
        self._drvo_check_post_permission()
        return super().action_post()
