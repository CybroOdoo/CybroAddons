from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestStudioTour(HttpCase):

    def test_studio_tour(self):
        self.start_tour(
            '/odoo/action-studio_community.studio_community_action_home',
            'studio_community_tour', login='admin',
        )
        self.assertIn('x_tour_book', self.env)
        self.assertIn('x_new_text', self.env['x_tour_book']._fields)
        self.assertEqual(self.env['x_tour_book']._fields['x_new_text'].string, "Author")
