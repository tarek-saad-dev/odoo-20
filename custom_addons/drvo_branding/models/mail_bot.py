from markupsafe import Markup

from odoo import models


def drvo_welcome(lang):
    if (lang or '').startswith('ar'):
        return Markup("أهلاً بك 👋<br/>أنا <b>DRVO Bot</b>، المساعد الآلي في DRVO ERP.<br/>"
                      "هنا ستصلك تنبيهات النظام والرسائل المهمة. وللمساعدة تواصل مع فريق DRVO.")
    return Markup("Welcome 👋<br/>I'm <b>DRVO Bot</b>, the assistant in DRVO ERP.<br/>"
                  "System notices and important messages will reach you here. For help, contact the DRVO team.")


def drvo_reply(lang):
    if (lang or '').startswith('ar'):
        return Markup("شكراً لرسالتك. أنا مساعد آلي ولا أستطيع الرد على الرسائل؛ للمساعدة تواصل مع فريق DRVO.")
    return Markup("Thanks for your message. I'm an automated assistant and can't reply; for help, contact the DRVO team.")


class MailBot(models.AbstractModel):
    """DRVO Bot: no Odoo onboarding tour and no links to odoo.com."""
    _inherit = 'mail.bot'

    def _get_answer(self, channel, body, message, command=False):
        bot = self.env.ref('base.partner_root')
        if channel.channel_type == 'chat' and bot in channel.channel_member_ids.partner_id:
            return drvo_reply(self.env.user.lang)
        return False


class ResUsers(models.Model):
    _inherit = 'res.users'

    def _init_odoobot(self):
        self.ensure_one()
        bot_id = self.env['ir.model.data']._xmlid_to_res_id('base.partner_root')
        channel = self.env['discuss.channel']._get_or_create_chat([bot_id, self.partner_id.id])
        channel.sudo().message_post(author_id=bot_id, body=drvo_welcome(self.lang), message_type='comment',
                                    silent=True, subtype_xmlid='mail.mt_comment')
        self.sudo().odoobot_state = 'disabled'
        return channel
