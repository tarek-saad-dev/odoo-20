from urllib.parse import urlsplit, urlunsplit

from odoo import http
from odoo.http import request

from odoo.addons.web.controllers.home import Home


def _to_app(location):
    """'/odoo/...' -> '/app/...' (relative or absolute URL); anything else unchanged."""
    parts = urlsplit(location or '')
    if parts.path == '/odoo' or parts.path.startswith('/odoo/'):
        return urlunsplit(parts._replace(path='/app' + parts.path[len('/odoo'):]))
    return location


class DrvoHome(Home):
    """The web client answers at /app. Old /odoo addresses redirect there, so the address bar shows /app."""

    @http.route(['/web', '/odoo', '/odoo/<path:subpath>', '/scoped_app/<path:subpath>', '/app', '/app/<path:subpath>'],
                type='http', auth='none', readonly=Home._web_client_readonly)
    def web_client(self, s_action=None, **kw):
        req = request.httprequest
        if req.method == 'GET' and (req.path == '/odoo' or req.path.startswith('/odoo/')):
            query = req.query_string.decode()
            return request.redirect(_to_app(req.path) + (f'?{query}' if query else ''), 302)
        return super().web_client(s_action=s_action, **kw)

    @http.route('/', type='http', auth='none')
    def index(self, s_action=None, db=None, **kw):
        response = super().index(s_action=s_action, db=db, **kw)
        if response.headers.get('Location'):
            response.headers['Location'] = _to_app(response.headers['Location'])
        return response
