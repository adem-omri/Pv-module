from odoo import _, api, fields, models
from odoo.exceptions import UserError

class PvModele(models.Model):
    _name = 'pv.modele'
    _description = 'PV Template'

    name = fields.Char(string='Name', required=True)
    champ_ids = fields.One2many('pv.modele.champ', 'modele_id', string='Fields', copy=True)
    report_type_id = fields.Many2one('pv.report.type', string='Report type', ondelete='set null')
    report_type_color = fields.Integer(
        string='Report type color',
        related='report_type_id.color',
        store=True,
        readonly=True,
    )
    validation_workflow_id = fields.Many2one(
        'pv.validation.workflow',
        string='Validation workflow',
        help='If set, PVs generated from this template will follow this validation workflow.',
        ondelete='set null',
    )
    active = fields.Boolean(string='Active', default=True)

    def write(self, vals):
        # Inactive templates are archived and must be reactivated before edits.
        protected_fields = set(vals) - {'active'}
        if protected_fields and any(not rec.active for rec in self):
            raise UserError(_("Inactive templates are read-only. Reactivate the template to edit it."))
        return super(PvModele, self).write(vals)

    def unlink(self):
        for template in self:
            # Explicitly delete all PVs using this template
            pvs = self.env['pv.pv'].search([('modele_id', '=', template.id)])
            pvs.unlink()
        return super(PvModele, self).unlink()


