from unittest.mock import patch

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from odoo.addons.sale.models.sale_order import SaleOrder

from .common import B2BCommon


@tagged("post_install", "-at_install")
class TestOrderAuthorization(B2BCommon):
    def setUp(self):
        super().setUp()
        self.agent_reguler.with_user(self.user_manajer_finance).credit_limit = 1500000

    def test_credit_limit_write_guard(self):
        with self.assertRaises(AccessError):
            self.agent_reguler.with_user(self.user_staf_sales).credit_limit = 9000000
        self.assertEqual(self.agent_reguler.kintakun_credit_limit, 1500000)
        self.assertEqual(self.agent_reguler.with_user(self.user_staf_sales).kintakun_credit_available, 1500000)

    def test_order_within_limit_needs_no_approval(self):
        order = self._new_order(self.agent_reguler, quantity=10)
        self.assertFalse(order.kintakun_needs_approval)
        order.action_confirm()
        self.assertEqual(order.state, "sale")

    def test_order_over_limit_requires_director(self):
        order = self._new_order(self.agent_reguler, quantity=20)
        self.assertEqual(order.kintakun_credit_exposure, 1900000)
        self.assertTrue(order.kintakun_needs_approval)
        with self.assertRaises(UserError):
            order.action_confirm()

        order.with_user(self.user_staf_sales).action_kintakun_request_approval()
        self.assertEqual(order.kintakun_approval_state, "pending")
        self.assertIn(self.user_direktur, order.activity_ids.user_id)
        with self.assertRaises(AccessError):
            order.with_user(self.user_manajer_sales).action_kintakun_approve_order()

        order.with_user(self.user_direktur).action_kintakun_approve_order()
        self.assertEqual(order.kintakun_approval_state, "approved")
        self.assertFalse(order.kintakun_needs_approval)
        order.action_confirm()
        self.assertEqual(order.state, "sale")

    def test_amount_increase_after_approval_needs_new_approval(self):
        order = self._new_order(self.agent_reguler, quantity=20)
        order.action_kintakun_request_approval()
        order.with_user(self.user_direktur).action_kintakun_approve_order()
        order.order_line.product_uom_qty = 30
        self.assertTrue(order.kintakun_needs_approval)
        with self.assertRaises(UserError):
            order.action_confirm()

    def test_rejected_order_stays_blocked(self):
        order = self._new_order(self.agent_reguler, quantity=20)
        order.action_kintakun_request_approval()
        order.with_user(self.user_direktur).action_kintakun_reject_order()
        self.assertEqual(order.kintakun_approval_state, "rejected")
        with self.assertRaises(UserError):
            order.action_confirm()


@tagged("post_install", "-at_install")
class TestSyncRetry(B2BCommon):
    def _deliver_with_failing_invoice(self):
        def failing(self, *args, **kwargs):
            raise UserError("Modul keuangan tidak dapat dihubungi")

        order, picking = self._confirmed_picking()
        self._pass_check(picking)
        with patch.object(SaleOrder, "_create_invoices", failing):
            picking.button_validate()
            log = order.sudo().kintakun_sync_log_ids.filtered(lambda l: l.log_type == "invoice")
            self.assertEqual(log.state, "failed")
            self.assertEqual(picking.kintakun_sync_state, "retrying")
            Log = self.env["kintakun.sync.log"]
            Log._cron_retry_failed()
            Log._cron_retry_failed()
            self.assertEqual(log.attempt_count, 2)
            self.assertEqual(log.state, "failed")
            Log._cron_retry_failed()
        return order, picking.sudo(), log

    def test_three_failed_retries_become_pending_and_notify_it(self):
        order, picking, log = self._deliver_with_failing_invoice()
        self.assertEqual(log.attempt_count, 3)
        self.assertEqual(log.state, "pending")
        self.assertEqual(picking.kintakun_sync_state, "pending")
        self.assertIn(self.user_manajer_it, picking.activity_ids.user_id)
        self.assertTrue(any("tidak dapat dihubungi" in (m.body or "") for m in picking.message_ids))
        self.assertTrue(picking.with_user(self.user_manajer_it).read(["name", "kintakun_sync_state"]))
        self.assertTrue(log.with_user(self.user_manajer_it).read(["message"]))

        log.with_user(self.user_manajer_it).action_retry()
        self.assertEqual(log.state, "resolved")
        self.assertEqual(picking.kintakun_sync_state, "ok")
        self.assertEqual(len(order.sudo().invoice_ids), 1)
        log.write({"state": "pending"})
        log.action_retry()
        self.assertEqual(len(order.sudo().invoice_ids), 1)


@tagged("post_install", "-at_install")
class TestRoleScreens(B2BCommon):
    def test_staf_sales_opens_delivery_from_order(self):
        order, _picking = self._confirmed_picking(self.agent_reguler)
        order = order.with_user(self.user_staf_sales)
        self.assertEqual(order.delivery_count, 1)
        self.assertEqual(order.action_view_delivery()["res_id"], order.sudo().picking_ids.id)

    def test_procurement_opens_replenishment(self):
        self._confirmed_picking(self.agent_reguler, quantity=60)
        Orderpoint = self.env["stock.warehouse.orderpoint"].with_user(self.user_manajer_procurement)
        Orderpoint.action_open_orderpoints()
        point = Orderpoint.search([("product_id", "=", self.product.id)])
        self.assertEqual(point.qty_to_order, 10)
        menu = self.env.ref("stock.menu_reordering_rules_replenish")
        self.assertIn(menu.id, self.env["ir.ui.menu"].with_user(self.user_manajer_procurement)._visible_menu_ids())
