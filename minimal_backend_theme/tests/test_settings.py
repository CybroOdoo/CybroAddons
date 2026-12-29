import odoo.http
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged

from .common import ThemeHttpCase
from odoo.addons.minimal_backend_theme import post_init_hook


@tagged('post_install', '-at_install')
class TestThemeSettings(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Start from the defaults whatever the database holds (rolled back).
        cls.env['ir.config_parameter'].sudo().search(
            [('key', '=like', 'minimal_backend_theme.%')],
        ).unlink()
        cls.Settings = cls.env['res.config.settings']
        cls.regular_user = new_test_user(cls.env, login='theme_settings_user', groups='base.group_user')

    def _save(self, **values):
        self.Settings.create(values).execute()

    def test_defaults(self):
        self.assertEqual(self.Settings._minimal_theme_get_settings(), {
            'menu_layout': 'horizontal',
            'dark_mode': False,
            'compact': False,
            'full_width': False,
            'can_edit': True,
        })
        self.assertFalse(
            self.Settings.with_user(self.regular_user)._minimal_theme_get_settings()['can_edit'])

    def test_saved_settings_are_read_back(self):
        self._save(
            minimal_theme_menu_layout='vertical',
            minimal_theme_dark_mode=True,
            minimal_theme_compact=True,
            minimal_theme_full_width=True,
        )
        settings = self.Settings._minimal_theme_get_settings()
        self.assertEqual(
            {key: settings[key] for key in ('menu_layout', 'dark_mode', 'compact', 'full_width')},
            {'menu_layout': 'vertical', 'dark_mode': True, 'compact': True, 'full_width': True},
        )

    def test_quick_settings_and_settings_page_share_values(self):
        """What Quick settings saves is what the Settings page shows."""
        self.Settings.minimal_theme_set_option('menu_layout', 'vertical')
        self.Settings.minimal_theme_set_option('compact', True)
        self.Settings.minimal_theme_set_option('full_width', True)
        self.Settings.minimal_theme_set_option('dark_mode', True)
        form = self.Settings.create({})
        self.assertEqual(form.minimal_theme_menu_layout, 'vertical')
        self.assertTrue(form.minimal_theme_compact)
        self.assertTrue(form.minimal_theme_full_width)
        self.assertTrue(form.minimal_theme_dark_mode)

        # And the other way round: saving the Settings page.
        form.minimal_theme_compact = False
        form.execute()
        self.assertFalse(self.Settings._minimal_theme_get_settings()['compact'])

    def test_only_administrators_change_options(self):
        with self.assertRaises(AccessError):
            self.Settings.with_user(self.regular_user).minimal_theme_set_option('compact', True)
        self.assertFalse(self.Settings._minimal_theme_get_settings()['compact'])

    def test_option_values_are_validated(self):
        with self.assertRaises(ValidationError):
            self.Settings.minimal_theme_set_option('menu_layout', 'diagonal')
        with self.assertRaises(ValidationError):
            self.Settings.minimal_theme_set_option('compact', 'yes')
        with self.assertRaises(ValidationError):
            self.Settings.minimal_theme_set_option('base.secret', True)

    def _color_scheme(self, cookie=None):
        request = type('Request', (), {})()
        request.httprequest = type('HttpRequest', (), {'cookies': {'color_scheme': cookie} if cookie else {}})()
        token = odoo.http.request_var.set(request)
        try:
            return self.env['ir.http'].color_scheme()
        finally:
            odoo.http.request_var.reset(token)

    def test_color_scheme_follows_the_shared_option(self):
        self.assertEqual(self._color_scheme(), 'light')
        self.assertEqual(self._color_scheme('dark'), 'light', "the color_scheme cookie (set by the web client for core widgets) does not decide it")
        self.Settings.minimal_theme_set_option('dark_mode', True)
        self.assertEqual(self._color_scheme(), 'dark')
        self.assertEqual(self._color_scheme('light'), 'dark')

    def test_settings_view_has_section(self):
        arch = self.Settings.get_views([(False, 'form')])['views']['form']['arch']
        self.assertIn('minimal_theme_menu_layout', arch)
        self.assertIn('minimal_theme_search_model_ids', arch)

    def _run_post_init(self, cookie=None, uid=None):
        request = type('Request', (), {})()
        request.httprequest = type('HttpRequest', (), {'cookies': {'color_scheme': cookie} if cookie else {}})()
        request.session = type('Session', (), {'uid': uid})()
        token = odoo.http.request_var.set(request)
        try:
            post_init_hook(self.env)
        finally:
            odoo.http.request_var.reset(token)

    def test_post_init_preserves_dark_theme(self):
        ICP = self.env['ir.config_parameter'].sudo()
        ICP.search([('key', '=', 'minimal_backend_theme.dark_mode')]).unlink()
        self._run_post_init(cookie='light')
        self.assertFalse(self.Settings._minimal_theme_get_settings()['dark_mode'])

        self._run_post_init(cookie='dark')
        self.assertTrue(self.Settings._minimal_theme_get_settings()['dark_mode'])

        # Simulate Registry.new() running post_init_hook outside the HTTP request
        # followed by ir.module.module.next() inside the HTTP request.
        ICP.search([('key', '=', 'minimal_backend_theme.dark_mode')]).unlink()
        post_init_hook(self.env)
        self.assertFalse(self.Settings._minimal_theme_get_settings()['dark_mode'])
        request = type('Request', (), {})()
        request.httprequest = type('HttpRequest', (), {'cookies': {'color_scheme': 'dark'}})()
        request.session = type('Session', (), {'uid': self.env.uid})()
        token = odoo.http.request_var.set(request)
        try:
            self.env['ir.module.module'].next()
        finally:
            odoo.http.request_var.reset(token)
        self.assertTrue(self.Settings._minimal_theme_get_settings()['dark_mode'])

        # An explicit preference is never overwritten.
        ICP.set_bool('minimal_backend_theme.dark_mode', False)
        self._run_post_init(cookie='dark')
        self.assertFalse(self.Settings._minimal_theme_get_settings()['dark_mode'])

        if 'color_scheme' in self.env['res.users.settings']._fields:
            ICP.search([('key', '=', 'minimal_backend_theme.dark_mode')]).unlink()
            self.regular_user.res_users_settings_id.color_scheme = 'dark'
            self._run_post_init(uid=self.regular_user.id)
            self.assertTrue(self.Settings._minimal_theme_get_settings()['dark_mode'])


@tagged('post_install', '-at_install')
class TestDarkModeHttp(ThemeHttpCase):

    def test_webclient_sets_matching_color_scheme_cookie_and_bundle(self):
        if 'color_scheme' in self.env['res.users.settings']._fields:
            self.env.ref('base.user_admin').res_users_settings_id.color_scheme = 'system'
        self.authenticate('admin', 'admin')

        response = self.url_open('/odoo')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.cookies.get('color_scheme'), 'light')
        self.assertIn('web.assets_web.min.css', response.text)
        self.assertNotIn('web.assets_web_dark.min.css', response.text)

        self.set_option('dark_mode', True)
        response = self.url_open('/odoo')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.cookies.get('color_scheme'), 'dark')
        self.assertIn('web.assets_web_dark.min.css', response.text)

    def test_enterprise_preferences_theme_syncs_and_applies(self):
        if 'color_scheme' not in self.env['res.users.settings']._fields:
            self.skipTest("requires web_enterprise per-user Theme preference")

        Settings = self.env['res.config.settings']
        admin = self.env.ref('base.user_admin')
        admin.with_user(admin).write({'color_scheme': 'dark'})
        self.assertTrue(Settings._minimal_theme_get_settings()['dark_mode'])

        self.authenticate('admin', 'admin')
        response = self.url_open('/odoo')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.cookies.get('color_scheme'), 'dark')
        self.assertIn('web.assets_web_dark.min.css', response.text)

        admin.with_user(admin).write({'color_scheme': 'light'})
        self.assertFalse(Settings._minimal_theme_get_settings()['dark_mode'])
        response = self.url_open('/odoo')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.cookies.get('color_scheme'), 'light')
        self.assertIn('web.assets_web.min.css', response.text)

        # Quick settings / General settings still override an earlier Light preference.
        Settings.minimal_theme_set_option('dark_mode', True)
        self.assertEqual(admin.res_users_settings_id.color_scheme, 'dark')
        response = self.url_open('/odoo')
        self.assertEqual(response.cookies.get('color_scheme'), 'dark')
        self.assertIn('web.assets_web_dark.min.css', response.text)

        # Regular users changing their own Theme preference do not alter shared Dark Mode.
        Settings.minimal_theme_set_option('dark_mode', False)
        regular = new_test_user(self.env, login='theme_pref_user', password='theme_pref_user', groups='base.group_user')
        regular.with_user(regular).write({'color_scheme': 'dark'})
        self.assertFalse(Settings._minimal_theme_get_settings()['dark_mode'])
        self.authenticate('theme_pref_user', 'theme_pref_user')
        response = self.url_open('/odoo')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.cookies.get('color_scheme'), 'dark')
        self.assertIn('web.assets_web_dark.min.css', response.text)
