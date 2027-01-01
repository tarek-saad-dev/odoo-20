import logging

from odoo import models

_logger = logging.getLogger(__name__)


class IrMailServer(models.Model):
    """Demo databases never send email. This module is installed only in the demo database,
    so other databases on the same server keep their normal mail behaviour."""
    _inherit = 'ir.mail_server'

    def _drvo_demo_blocked(self):
        return self.env['ir.config_parameter'].sudo().get_bool('drvo_finance.demo_mode')

    def send_email(self, message, *args, **kwargs):
        if self._drvo_demo_blocked():
            _logger.info('DRVO finance demo: outgoing email suppressed (%s)', message.get('Subject', '')[:60])
            return message['Message-Id']
        return super().send_email(message, *args, **kwargs)

    def connect(self, *args, **kwargs):
        if self._drvo_demo_blocked():
            raise ConnectionRefusedError('Outgoing mail is disabled in the DRVO finance demo database.')
        return super().connect(*args, **kwargs)
