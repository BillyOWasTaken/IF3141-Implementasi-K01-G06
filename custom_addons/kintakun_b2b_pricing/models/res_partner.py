from odoo import _, api, fields, models
from odoo.exceptions import AccessError

from .pricing_rule import TIER_PRICELISTS


class ResPartner(models.Model):
    _inherit = "res.partner"

    kintakun_receivable = fields.Monetary(
        string="Piutang Berjalan",
        compute="_compute_kintakun_receivable",
        currency_field="currency_id",
    )

    kintakun_credit_limit = fields.Monetary(
        string="Batas Kredit",
        compute="_compute_kintakun_receivable",
        currency_field="currency_id",
    )
    kintakun_credit_available = fields.Monetary(
        string="Sisa Kredit",
        compute="_compute_kintakun_receivable",
        currency_field="currency_id",
    )

    def _compute_kintakun_receivable(self):
        for partner in self:
            sudo = partner.sudo()
            partner.kintakun_receivable = sudo.credit
            partner.kintakun_credit_limit = sudo.credit_limit
            partner.kintakun_credit_available = (
                sudo.credit_limit - sudo.credit - sudo.credit_to_invoice if sudo.credit_limit else 0.0
            )

    def _kintakun_assign_pricelist(self):
        for partner in self.filtered(lambda p: p.is_kintakun_agent and p.agent_tier):
            pricelist = self.env.ref(TIER_PRICELISTS[partner.agent_tier])
            if partner.sudo().property_product_pricelist != pricelist:
                partner.sudo().property_product_pricelist = pricelist

    @api.model_create_multi
    def create(self, vals_list):
        partners = super().create(vals_list)
        partners._kintakun_assign_pricelist()
        return partners

    def write(self, vals):
        if "credit_limit" in vals and not self.env.su:
            if not (
                self.env.user.has_group("kintakun_base.group_manajer_finance")
                or self.env.user.has_group("kintakun_base.group_direktur")
            ):
                raise AccessError(_("Batas kredit agen hanya dapat diubah oleh Manajer Finance atau Direktur Utama."))
            if set(vals) == {"credit_limit"}:
                return super(ResPartner, self.sudo()).write(vals)
        res = super().write(vals)
        if {"is_kintakun_agent", "agent_tier"} & set(vals):
            self._kintakun_assign_pricelist()
        return res
