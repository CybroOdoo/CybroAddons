import odoo.http
from odoo import api, models

_PENDING_DARK_SYNC_DBS = set()


def is_dark_install_request(env):
    """Return True when the current HTTP session is actively in dark theme."""
    req = odoo.http.request_var.get(None)
    if not req:
        return False
    httprequest = getattr(req, 'httprequest', None)
    if httprequest and httprequest.cookies.get('color_scheme') == 'dark':
        return True
    session = getattr(req, 'session', None)
    uid = getattr(session, 'uid', None) or env.uid
    if uid and 'res.users.settings' in env:
        user_settings = env['res.users'].sudo().browse(uid).res_users_settings_id
        if user_settings and getattr(user_settings, 'color_scheme', False) == 'dark':
            return True
    return False


def consume_pending_dark_sync(env):
    """Consume the post-install marker once in the HTTP request that triggered install."""
    try:
        _PENDING_DARK_SYNC_DBS.remove(env.cr.dbname)
    except KeyError:
        return
    ICP = env['ir.config_parameter'].sudo()
    if ICP.get_str('minimal_backend_theme.dark_mode', None) is None and is_dark_install_request(env):
        ICP.set_bool('minimal_backend_theme.dark_mode', True)


def post_init_hook(env):
    """Preserve dark mode when the theme is installed from a dark-themed UI."""
    ICP = env['ir.config_parameter'].sudo()
    if ICP.get_str('minimal_backend_theme.dark_mode', None) is not None:
        return
    if is_dark_install_request(env):
        ICP.set_bool('minimal_backend_theme.dark_mode', True)
    else:
        # Registry.new() runs load_modules() inside a blank contextvars.Context(),
        # so the HTTP request is only visible once ir.module.module.next() runs.
        _PENDING_DARK_SYNC_DBS.add(env.cr.dbname)


class IrModuleModule(models.Model):
    _inherit = 'ir.module.module'

    @api.model
    def next(self):
        consume_pending_dark_sync(self.env)
        return super().next()
