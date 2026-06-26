from odoo import models, fields, api

class PvModeleSelectionOption(models.Model):
    _name = 'pv.modele.selection.option'
    _description = 'Selection option for template field'
    _order = 'sequence,name'

    champ_id = fields.Many2one('pv.modele.champ', string='Field', required=True, ondelete='cascade')
    value = fields.Char(string='Value', required=True)
    name = fields.Char(string='Label', compute='_compute_name', store=True)
    sequence = fields.Integer(string='Sequence', default=10)

    @api.depends('value')
    def _compute_name(self):
        for rec in self:
            rec.name = rec.value or ''

    def _invalidate_pvs(self):
        for rec in self:
            if rec.champ_id and rec.champ_id.modele_id:
                pvs = self.env['pv.pv'].search([('modele_id', '=', rec.champ_id.modele_id.id)])
                pvs.unlink()

    @api.model_create_multi
    def create(self, vals_list):
        res = super().create(vals_list)
        res._invalidate_pvs()
        return res

    def write(self, vals):
        res = super().write(vals)
        self._invalidate_pvs()
        return res

    def unlink(self):
        self._invalidate_pvs()
        return super().unlink()
