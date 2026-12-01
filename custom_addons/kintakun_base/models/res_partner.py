from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

AGENT_TIERS = [("reguler", "Reguler"), ("prioritas", "Prioritas")]
MANAGER_GROUPS = ("kintakun_base.group_manajer_sales", "kintakun_base.group_manajer_it")
DIRECTOR_GROUP = "kintakun_base.group_direktur"


class ResPartner(models.Model):
    _inherit = "res.partner"

    is_kintakun_agent = fields.Boolean(string="Agen B2B", tracking=True)
    agent_code = fields.Char(string="Kode Agen", copy=False, tracking=True)
    agent_tier = fields.Selection(
        AGENT_TIERS, string="Tier Agen", default="reguler", tracking=True
    )
    agent_region_id = fields.Many2one(
        "kintakun.region", string="Wilayah", tracking=True, ondelete="restrict"
    )
    agent_tier_proposed = fields.Selection(
        AGENT_TIERS, string="Usulan Tier", copy=False, tracking=True
    )
    agent_tier_state = fields.Selection(
        [("pending", "Menunggu Persetujuan Direktur")],
        string="Status Usulan Tier",
        copy=False,
        readonly=True,
        tracking=True,
    )

    _sql_constraints = [
        ("agent_code_uniq", "unique(agent_code)", "Kode agen harus unik."),
    ]

    @api.constrains("is_kintakun_agent", "agent_tier", "agent_region_id")
    def _check_agent_master(self):
        for partner in self:
            if partner.is_kintakun_agent and not (
                partner.agent_tier and partner.agent_region_id
            ):
                raise ValidationError(
                    _("Agen B2B '%s' wajib memiliki tier dan wilayah.", partner.name)
                )

    def _kintakun_is_master_manager(self):
        return self.env.su or any(self.env.user.has_group(g) for g in MANAGER_GROUPS)

    def _kintakun_is_director(self):
        return self.env.su or self.env.user.has_group(DIRECTOR_GROUP)

    def _kintakun_director_users(self):
        return self.env.ref(DIRECTOR_GROUP).users.filtered(lambda u: u.active and not u.share)

    def action_kintakun_propose_tier(self):
        if not self._kintakun_is_master_manager():
            raise AccessError(_("Hanya Manajer Sales yang dapat mengajukan perubahan tier agen."))
        for partner in self:
            if not partner.agent_tier_proposed or partner.agent_tier_proposed == partner.agent_tier:
                raise UserError(_("Pilih usulan tier yang berbeda dari tier saat ini untuk '%s'.", partner.name))
            partner.agent_tier_state = "pending"
            label = dict(AGENT_TIERS)[partner.agent_tier_proposed]
            for user in partner._kintakun_director_users():
                partner.sudo().activity_schedule(
                    "mail.mail_activity_data_todo",
                    user_id=user.id,
                    summary=_("Persetujuan tier agen %s", partner.name),
                    note=_("Usulan perubahan tier menjadi %s.", label),
                )
        return True

    def _kintakun_decide_tier(self, approve):
        if not self._kintakun_is_director():
            raise AccessError(_("Hanya Direktur Utama yang dapat memutuskan perubahan tier agen."))
        todo = self.env.ref("mail.mail_activity_data_todo")
        for partner in self:
            if partner.agent_tier_state != "pending":
                raise UserError(_("Tier agen '%s' tidak sedang menunggu persetujuan.", partner.name))
            vals = {"agent_tier_state": False, "agent_tier_proposed": False}
            if approve:
                vals["agent_tier"] = partner.agent_tier_proposed
            partner.write(vals)
            partner.activity_ids.filtered(lambda a: a.activity_type_id == todo).sudo().action_feedback(
                feedback=_("Disetujui") if approve else _("Ditolak")
            )
        return True

    def action_kintakun_approve_tier(self):
        return self._kintakun_decide_tier(True)

    def action_kintakun_reject_tier(self):
        return self._kintakun_decide_tier(False)

    @api.model_create_multi
    def create(self, vals_list):
        is_director = self._kintakun_is_director()
        for vals in vals_list:
            if not vals.get("is_kintakun_agent"):
                continue
            if vals.get("agent_tier", "reguler") != "reguler" and not is_director:
                raise AccessError(
                    _(
                        "Agen prioritas hanya dapat ditetapkan dengan persetujuan Direktur Utama. "
                        "Buat agen sebagai Reguler lalu ajukan perubahan tier."
                    )
                )
            if not vals.get("agent_code"):
                vals["agent_code"] = self.env["ir.sequence"].next_by_code(
                    "kintakun.agent"
                )
        return super().create(vals_list)

    def write(self, vals):
        if "agent_tier" in vals and not self._kintakun_is_director():
            if self.filtered(lambda p: p.is_kintakun_agent and p.agent_tier != vals["agent_tier"]):
                raise AccessError(
                    _(
                        "Perubahan tier agen memerlukan persetujuan Direktur Utama. "
                        "Isi Usulan Tier lalu klik 'Ajukan Perubahan Tier'."
                    )
                )
        if "agent_tier_proposed" in vals and not self._kintakun_is_master_manager():
            raise AccessError(_("Hanya Manajer Sales yang dapat mengusulkan tier agen."))
        if not self._kintakun_is_master_manager():
            for field in ("agent_region_id",):
                if field not in vals:
                    continue
                changed = self.filtered(
                    lambda p, f=field: p.is_kintakun_agent
                    and (p[f].id if f == "agent_region_id" else p[f]) != vals[f]
                )
                if changed:
                    raise AccessError(
                        _(
                            "Wilayah agen hanya dapat diubah oleh Manajer Sales."
                        )
                    )
        return super().write(vals)
