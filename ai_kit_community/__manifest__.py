# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
{
    "name": "AI Assistant for Odoo20 Community",
    "version": "20.0.1.0.0",
    "category": "Productivity",
    "summary": "AI assistant with approvals, knowledge search with citations, document reading, voice, images, smart fields, sales and accounting helpers, privacy controls and budgets, with any cloud or local model",
    "description": """
AI Kit brings AI to Odoo Community with your own provider keys or local models:
an assistant that looks up and changes data with the user's own rights and
asks before every change, knowledge collections with cited answers, document
reading with a review screen, dictation, read-aloud and image generation,
AI search, smart fields, AI server actions, helpers for CRM, Sales and
Invoicing, scheduled digests, writing tools, masking of personal data, an
audit log, usage and cost tracking, budgets and a kill switch.
""",
    "author": "Cybrosys Techno Solutions",
    "company": "Cybrosys Techno Solutions",
    "maintainer": "Cybrosys Techno Solutions",
    "website": "https://www.cybrosys.com",
    "depends": ["mail", "html_editor", "base_automation"],
    "data": [
        "security/ai_kit_community_security.xml",
        "security/ir.access.csv",
        "data/ai_kit_provider_data.xml",
        "data/ai_kit_prompt_data.xml",
        "data/ai_kit_tool_data.xml",
        "data/ir_cron_data.xml",
        "data/ai_kit_assistant_data.xml",
        "views/ai_kit_provider_views.xml",
        "views/ai_kit_usage_views.xml",
        "views/ai_kit_conversation_views.xml",
        "views/ai_kit_tool_views.xml",
        "views/ai_kit_smart_field_views.xml",
        "views/ai_kit_knowledge_views.xml",
        "views/ai_kit_extraction_views.xml",
        "views/ai_kit_pack_views.xml",
        "views/ai_kit_digest_templates.xml",
        "views/ai_kit_assistant_views.xml",
        "views/ai_kit_mcp_views.xml",
        "views/ai_kit_bot_views.xml",
        "views/ai_kit_bot_templates.xml",
        "views/ai_kit_governance_views.xml",
        "views/res_config_settings_views.xml",
        "views/ai_kit_community_menus.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "ai_kit_community/static/src/**/*",
            ("remove", "ai_kit_community/static/src/public_bot/**/*"),
        ],
        "web.assets_frontend": [
            "ai_kit_community/static/src/public_bot/**/*",
        ],
        "web.assets_unit_tests": [
            "ai_kit_community/static/src/public_bot/public_bot.js",
            "ai_kit_community/static/src/public_bot/public_bot.xml",
            "ai_kit_community/static/tests/**/*_helpers.js",
            "ai_kit_community/static/tests/**/*.test.js",
        ],
        "web.assets_tests": [
            "ai_kit_community/static/tests/tours/**/*",
        ],
    },
    "post_init_hook": "post_init_hook",
    "images": ["static/description/banner.gif"],
    "license": "LGPL-3",
    "installable": True,
    "application": True,
}
