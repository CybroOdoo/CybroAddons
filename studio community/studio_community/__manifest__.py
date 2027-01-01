{
    'name': "Studio for Community",
    'version': '1.0.0',
    'category': 'Customizations',
    'summary': "Customise apps, models, fields, views and menus from the interface",
    'description': """
Build and customise Odoo Community from the interface: create apps and models,
add, rename and remove fields, edit form, list, kanban, search, calendar,
pivot and graph views, organise menus, manage access rights, build simple PDF
reports and export every customisation as an installable module.
""",
    'author': "Cybrosys Technologies",
    'company': "Cybrosys Technologies",
    'maintainer': "Cybrosys Technologies",
    'website': "https://www.cybrosys.com",
    'depends': ['web'],
    'data': [
        'security/studio_community_security.xml',
        'security/ir.access.csv',
        'views/studio_customization_views.xml',
        'wizard/studio_export_views.xml',
        'views/studio_community_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'studio_community/static/src/studio_action/studio_variables.scss',
            'studio_community/static/src/**/*',
        ],
        'web.assets_tests': [
            'studio_community/static/tests/tours/**/*',
        ],
        'web.assets_unit_tests': [
            'studio_community/static/tests/**/*.test.js',
        ],
    },
    'images': ['static/description/banner.gif'],
    'license': 'LGPL-3',
    'application': True,
    'installable': True,
}
