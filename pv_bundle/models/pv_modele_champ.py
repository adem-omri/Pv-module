from odoo import models, fields, api

TYPE_CHAMP_SELECTION = [
    ('char', 'Text'),
    ('date', 'Date'),
    ('integer', 'Integer'),
    ('float', 'Decimal'),
    ('percentage', 'Percentage'),
    ('selection', 'Selection'),
    ('boolean', 'Boolean'),
    ('complex', 'Complex'),
]

COND_OPERATOR_SELECTION = [
    ('=', 'Equal to'),
    ('!=', 'Different from'),
    ('>', 'Greater than'),
    ('<', 'Less than'),
]

class PvModeleChamp(models.Model):
    _name = 'pv.modele.champ'
    _description = 'Field of a PV Template'
    _order = 'sequence, id'

    modele_id = fields.Many2one('pv.modele', string='PV Template', ondelete='cascade')
    name = fields.Char(string='Field Label', required=True)
    type_champ = fields.Selection(TYPE_CHAMP_SELECTION, string='Field Type', required=True)
    required = fields.Boolean(string='Required', default=False)
    sequence = fields.Integer(string='Sequence', default=10)
    subfield_ids = fields.One2many('pv.modele.subfield', 'champ_id', string='Sub-fields', copy=True)
    option_ids = fields.One2many('pv.modele.selection.option', 'champ_id', string='Options', copy=True)
    assignment_only = fields.Boolean(string='Assignment Only', help='If checked, this field is only used by project assignments (internal).')
    carry_over = fields.Boolean(string="Carry over to next PV", default=False)

    # Conditional visibility logic
    condition_field_id = fields.Many2one('pv.modele.champ', string='Depends on', domain="[('modele_id', '=', modele_id), ('id', '!=', id)]")
    condition_operator = fields.Selection(COND_OPERATOR_SELECTION, string='Operator')
    condition_value = fields.Char(string='Condition Value')

    def _invalidate_pvs(self):

        for rec in self:
            if rec.modele_id:
                pvs = self.env['pv.pv'].search([('modele_id', '=', rec.modele_id.id)])
                pvs.unlink()

    @api.model_create_multi
    def create(self, vals_list):
        res = super(PvModeleChamp, self).create(vals_list)
        if not all(vals.get('carry_over') is True for vals in vals_list):
            res._invalidate_pvs()
        return res

    def write(self, vals):
        res = super().write(vals)
        if set(vals.keys()) - {'carry_over'}:
            self._invalidate_pvs()
        return res

    def unlink(self):
        self._invalidate_pvs()
        return super(PvModeleChamp, self).unlink()


