# -*- coding: utf-8 -*-
from odoo.tests import TransactionCase

from odoo.addons.whatsapp_community.tools.cloud_api import CloudAPI


class WaCloudCommon(TransactionCase):
    """Shared fixtures. The Cloud API is never reached: every Graph call goes
    to a fake that records it in ``self.api_calls`` and raises
    ``self.api_error`` when set."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.group_wa_user = cls.env.ref("whatsapp_community.whatsapp_community_group_user")
        cls.group_wa_manager = cls.env.ref("whatsapp_community.whatsapp_community_group_manager")
        cls.india = cls.env.ref("base.in")
        cls.company = cls.env.company
        cls.company.country_id = cls.india
        cls.company_b = cls.env["res.company"].create({"name": "WA Company B"})
        cls.account = cls.env["wacloud.account"].create({
            "name": "Main line",
            "phone_number_id": "100001",
            "waba_id": "200001",
            "access_token": "test-token",
            "app_secret": "test-secret",
        })
        cls.partner = cls.env["res.partner"].create({
            "name": "Asha Customer",
            "phone": "+91 99887-76655",
            "country_id": cls.india.id,
        })
        cls.number = "919988776655"

    def setUp(self):
        super().setUp()
        self.api_calls = []
        self.api_error = None
        test = self

        def fake_request(api, method, path, retries=2, **kw):
            test.api_calls.append({"method": method, "path": path,
                                   "json": kw.get("json"), "params": kw.get("params")})
            if test.api_error:
                raise test.api_error
            if path.endswith("/messages"):
                return {"messages": [{"id": f"wamid.{len(test.api_calls)}"}]}
            if path.endswith("/media"):
                return {"id": "media-1"}
            return {}

        self.patch(CloudAPI, "_request", fake_request)
        # cron helpers commit / roll back, which a test cursor forbids
        IrCron = type(self.env["ir.cron"])
        self.patch(IrCron, "_commit_progress", lambda *a, **kw: float("inf"))
        self.patch(IrCron, "_rollback_progress", lambda *a, **kw: None)

    # -- helpers ----------------------------------------------------------
    def _sent_messages(self):
        return [c for c in self.api_calls if c["path"].endswith("/messages")]

    @classmethod
    def _create_user(cls, login, groups, company=None):
        company = company or cls.company
        return cls.env["res.users"].create({
            "name": login, "login": login,
            "company_id": company.id, "company_ids": [(6, 0, company.ids)],
            "group_ids": [(6, 0, [g.id for g in groups])],
        })

    def _open_window(self, account=None, partner=None, number=None):
        """Simulate an inbound message: opens the 24h window."""
        return self.env["wacloud.conversation"]._touch(
            account or self.account, partner or self.partner, number or self.number)

    def _approved_template(self, **vals):
        tpl = self.env["wacloud.template"].create({
            "name": "Promo", "template_name": "promo", "account_id": self.account.id,
            "body_text": "Hello {{1}}",
            "variable_ids": [(0, 0, {"index": 1, "source": "field", "field_path": "name",
                                     "static_value": "there"})],
            **vals,
        })
        tpl.meta_status = "approved"
        return tpl
