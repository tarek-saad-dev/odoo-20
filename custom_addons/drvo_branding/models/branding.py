from odoo import api, models
from odoo.tools import BinaryBytes
from odoo.tools.misc import file_open

ODOO_DEFAULT_EMAIL_COLORS = {'#875A7B', '#875a7b', '#FFFFFF', '#ffffff', False, ''}


def _image(path, name):
    with file_open(path, 'rb') as fh:
        return BinaryBytes(fh.read(), name)


class DrvoBranding(models.AbstractModel):
    _name = 'drvo.branding'
    _description = 'DRVO ERP branding'

    @api.model
    def apply(self):
        """Brand what lives in data. Runs on install and on every upgrade; never overrides a company's own
        logo or colors, only Odoo's defaults."""
        bot = self.env.ref('base.partner_root', raise_if_not_found=False)
        if bot and bot.name in ('OdooBot', 'Odoo Bot'):
            bot.with_context(tracking_disable=True).write({'name': 'DRVO Bot', 'image_1920': _image('drvo_branding/static/img/icon512.png', 'drvo-bot.png')})
        self.env['ir.config_parameter'].sudo().set_str('web.web_app_name', 'DRVO ERP')
        self._rewrite_bot_onboarding(bot)
        for company in self.env['res.company'].sudo().search([]):
            vals = {}
            if company.uses_default_logo:
                vals['logo'] = _image('drvo_branding/static/img/wordmark.png', 'drvo-erp.png')
            # portal pages (including the login page) and emails take their colors from these fields
            if 'email_secondary_color' in company._fields and company.email_secondary_color in ODOO_DEFAULT_EMAIL_COLORS:
                vals['email_secondary_color'] = '#101D32'
            if 'email_primary_color' in company._fields and company.email_primary_color in ODOO_DEFAULT_EMAIL_COLORS | {'#000000'}:
                vals['email_primary_color'] = '#FFFFFF'
            if vals:
                company.write(vals)
        return True

    def _rewrite_bot_onboarding(self, bot):
        """Welcome messages the bot already sent with Odoo's tour become the DRVO welcome, and the tour stops."""
        if not bot or 'odoobot_state' not in self.env['res.users']._fields:
            return
        from .mail_bot import drvo_welcome
        Message = self.env['mail.message'].sudo()
        for msg in Message.search([('author_id', '=', bot.id), ('model', '=', 'discuss.channel')]):
            body = (msg.body or '').lower()
            if 'odoo' in body or 'emoji' in body:
                members = self.env['discuss.channel'].sudo().browse(msg.res_id).channel_member_ids.partner_id - bot
                user = members.user_ids[:1]
                msg.body = drvo_welcome(user.lang if user else 'ar')
        users = self.env['res.users'].sudo().with_context(active_test=False).search(
            [('odoobot_state', 'not in', [False, 'not_initialized', 'disabled'])])
        users.write({'odoobot_state': 'disabled'})
