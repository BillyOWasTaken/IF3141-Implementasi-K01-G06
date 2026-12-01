from odoo.exceptions import AccessError, ValidationError
from odoo.tests import tagged

from .common import KintakunCommon


@tagged("post_install", "-at_install")
class TestAgentMaster(KintakunCommon):
    def test_agent_code_generated(self):
        self.assertTrue(self.agent_reguler.agent_code)
        self.assertNotEqual(self.agent_reguler.agent_code, self.agent_prioritas.agent_code)

    def test_agent_requires_region(self):
        with self.assertRaises(ValidationError):
            self.env["res.partner"].create({"name": "Tanpa Wilayah", "is_kintakun_agent": True})

    def test_staf_sales_updates_contact_only(self):
        agent = self.agent_reguler.with_user(self.user_staf_sales)
        agent.write({"phone": "0812-0000-1111", "street": "Jl. Baru No. 1"})
        self.assertEqual(self.agent_reguler.phone, "0812-0000-1111")
        with self.assertRaises(AccessError):
            agent.write({"agent_tier": "prioritas"})
        with self.assertRaises(AccessError):
            agent.write({"agent_tier_proposed": "prioritas"})
        with self.assertRaises(AccessError):
            agent.write({"agent_region_id": self.region_jakarta.id})
        self.assertEqual(self.agent_reguler.agent_tier, "reguler")

    def test_staf_sales_cannot_create_priority_agent(self):
        vals = {
            "name": "Agen Baru",
            "is_kintakun_agent": True,
            "agent_region_id": self.region_bandung.id,
        }
        Partner = self.env["res.partner"].with_user(self.user_staf_sales)
        self.assertEqual(Partner.create(vals).agent_tier, "reguler")
        with self.assertRaises(AccessError):
            Partner.create(dict(vals, name="Agen Baru 2", agent_tier="prioritas"))

    def test_tier_change_needs_director_approval(self):
        agent = self.agent_reguler.with_user(self.user_manajer_sales)
        with self.assertRaises(AccessError):
            agent.write({"agent_tier": "prioritas"})
        agent.agent_tier_proposed = "prioritas"
        agent.action_kintakun_propose_tier()
        self.assertEqual(self.agent_reguler.agent_tier_state, "pending")
        self.assertEqual(self.agent_reguler.agent_tier, "reguler")
        self.assertIn(self.user_direktur, self.agent_reguler.activity_ids.user_id)
        with self.assertRaises(AccessError):
            agent.action_kintakun_approve_tier()
        self.agent_reguler.with_user(self.user_direktur).action_kintakun_approve_tier()
        self.assertEqual(self.agent_reguler.agent_tier, "prioritas")
        self.assertFalse(self.agent_reguler.agent_tier_state)
        self.assertFalse(self.agent_reguler.activity_ids)

    def test_rejected_tier_change_keeps_tier(self):
        agent = self.agent_reguler.with_user(self.user_manajer_sales)
        agent.agent_tier_proposed = "prioritas"
        agent.action_kintakun_propose_tier()
        self.agent_reguler.with_user(self.user_direktur).action_kintakun_reject_tier()
        self.assertEqual(self.agent_reguler.agent_tier, "reguler")
        self.assertFalse(self.agent_reguler.agent_tier_proposed)

    def test_priority_agent_created_only_by_director(self):
        vals = {
            "name": "Agen Prioritas Baru",
            "is_kintakun_agent": True,
            "agent_tier": "prioritas",
            "agent_region_id": self.region_bandung.id,
        }
        with self.assertRaises(AccessError):
            self.env["res.partner"].with_user(self.user_manajer_sales).create(vals)
        agent = self.env["res.partner"].with_user(self.user_direktur).create(vals)
        self.assertEqual(agent.agent_tier, "prioritas")

    def test_staf_sales_cannot_manage_regions(self):
        with self.assertRaises(AccessError):
            self.env["kintakun.region"].with_user(self.user_staf_sales).create(
                {"name": "Wilayah Liar", "code": "X"}
            )

    def test_company_uses_rupiah(self):
        self.assertEqual(self.env.company.currency_id, self.env.ref("base.IDR"))
        self.assertEqual(self.env.company.country_id, self.env.ref("base.id"))
        self.assertTrue(self.env.company.logo)
        order = self.env["sale.order"].create({"partner_id": self.agent_reguler.id})
        self.assertEqual(order.currency_id, self.env.ref("base.IDR"))

    def test_role_selection_switches_access(self):
        user = self.user_staf_sales
        self.assertEqual(user.kintakun_role, "staf_sales")
        user.with_user(self.user_manajer_it).kintakun_role = "staf_inventory"
        self.assertEqual(user.kintakun_role, "staf_inventory")
        self.assertTrue(user.has_group("stock.group_stock_user"))
        self.assertFalse(user.has_group("kintakun_base.group_staf_sales"))
        self.assertFalse(user.has_group("sales_team.group_sale_salesman_all_leads"))
        self.assertTrue(user.has_group("base.group_user"))
        self.assertTrue(user.has_group("product.group_discount_per_so_line"))
