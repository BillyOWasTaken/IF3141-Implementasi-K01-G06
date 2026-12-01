from odoo import _, api, fields, models
from odoo.exceptions import UserError

MAX_RETRY = 3


class KintakunSyncLog(models.Model):
    _name = "kintakun.sync.log"
    _description = "Log Sinkronisasi ERP"
    _order = "sync_date desc, id desc"

    name = fields.Char(string="Nomor Log", required=True, readonly=True, default="/")
    log_type = fields.Selection(
        [
            ("stock", "Pemotongan Stok"),
            ("invoice", "Faktur Piutang"),
            ("payment", "Pembayaran"),
        ],
        string="Jenis Log",
        required=True,
        readonly=True,
    )
    state = fields.Selection(
        [
            ("success", "Berhasil"),
            ("failed", "Gagal, Mencoba Ulang"),
            ("pending", "Sinkronisasi Tertunda"),
            ("resolved", "Sudah Disinkron Ulang"),
        ],
        string="Status Sinkronisasi",
        required=True,
        readonly=True,
    )
    attempt_count = fields.Integer(string="Percobaan Ulang", readonly=True)
    sync_date = fields.Datetime(
        string="Waktu Sinkronisasi", required=True, readonly=True, default=fields.Datetime.now
    )
    user_id = fields.Many2one(
        "res.users", string="Pengguna", readonly=True, default=lambda self: self.env.user
    )
    sale_id = fields.Many2one("sale.order", string="Sales Order", readonly=True, index=True)
    partner_id = fields.Many2one(related="sale_id.partner_id", string="Agen", store=True)
    picking_id = fields.Many2one("stock.picking", string="Surat Jalan", readonly=True)
    invoice_id = fields.Many2one("account.move", string="Faktur", readonly=True)
    invoice_date = fields.Date(related="invoice_id.invoice_date", string="Tanggal Faktur")
    currency_id = fields.Many2one(related="invoice_id.currency_id")
    amount_total = fields.Monetary(related="invoice_id.amount_total", string="Total Tagihan")
    invoice_state = fields.Selection(related="invoice_id.state", string="Status Faktur")
    payment_state = fields.Selection(related="invoice_id.payment_state", string="Status Pembayaran")
    message = fields.Text(string="Keterangan", readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                vals["name"] = self.env["ir.sequence"].sudo().next_by_code("kintakun.sync.log")
        return super().create(vals_list)

    @api.model
    def _log(self, log_type, state, message, sale=None, picking=None, invoice=None):
        return self.sudo().create(
            {
                "log_type": log_type,
                "state": state,
                "message": message,
                "user_id": self.env.user.id,
                "sale_id": sale.id if sale else False,
                "picking_id": picking.id if picking else False,
                "invoice_id": invoice.id if invoice else False,
            }
        )

    def _retry(self, manual=False):
        for log in self.sudo():
            sale = log.sale_id
            if sale.invoice_status == "invoiced":
                log.write({"state": "resolved", "message": _("Faktur sudah terbentuk; tidak ada pencatatan ganda.")})
                log.picking_id._kintakun_set_sync_state("ok")
                continue
            invoice, error = sale._kintakun_create_invoice()
            if invoice:
                log.write({"state": "resolved", "invoice_id": invoice[:1].id})
                log.picking_id._kintakun_set_sync_state(
                    "ok", _("Sinkronisasi ulang berhasil: faktur %s terbentuk.", invoice[:1].name)
                )
                continue
            attempts = log.attempt_count + 1
            vals = {"attempt_count": attempts, "message": _("Percobaan ulang ke-%(n)s gagal: %(err)s", n=attempts, err=error)}
            if log.state == "failed" and attempts >= MAX_RETRY:
                vals["state"] = "pending"
            log.write(vals)
            if vals.get("state") == "pending":
                log.picking_id._kintakun_set_sync_state("pending", vals["message"])
                log._notify_it(error)
            elif manual:
                log.picking_id._message_log(body=vals["message"])
        return True

    def _notify_it(self, error):
        group = self.env.ref("kintakun_base.group_manajer_it")
        target = self.picking_id or self
        for user in group.users.filtered(lambda u: u.active and not u.share):
            target.activity_schedule(
                "mail.mail_activity_data_todo",
                user_id=user.id,
                summary=_("Sinkronisasi Tertunda: %s", self.sale_id.name),
                note=error,
            )

    def action_retry(self):
        for log in self:
            if log.state not in ("failed", "pending") or log.log_type != "invoice":
                raise UserError(_("Hanya log faktur yang gagal atau tertunda yang dapat disinkron ulang."))
        return self._retry(manual=True)

    @api.model
    def _cron_retry_failed(self):
        self.search([("state", "=", "failed"), ("log_type", "=", "invoice")])._retry()
