from odoo import models


class ResUsersSettings(models.Model):
    _inherit = 'res.users.settings'

    def write(self, vals):
        res = super().write(vals)
        if (
            not self.env.context.get('minimal_theme_skip_sync')
            and 'color_scheme' in self._fields
            and vals.get('color_scheme') in ('light', 'dark')
            and self.env.user.has_group('base.group_system')
        ):
            user_settings = self.env.user.res_users_settings_id
            if user_settings and user_settings in self:
                self.env['ir.config_parameter'].sudo().set_bool(
                    'minimal_backend_theme.dark_mode',
                    vals['color_scheme'] == 'dark',
                )
        return res
