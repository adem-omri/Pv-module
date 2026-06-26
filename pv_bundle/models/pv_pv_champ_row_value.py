from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

TYPE_CHAMP_SUB_SELECTION = [
    ('char', 'Text'),
    ('date', 'Date'),
    ('integer', 'Integer'),
    ('float', 'Decimal'),
    ('percentage', 'Percentage'),
    ('selection', 'Selection'),
    ('boolean', 'Boolean'),
]

class PvPvChampRowValue(models.Model):
    _name = 'pv.pv.champ.row.value'
    _description = 'Sub-field value in a row'

    row_id = fields.Many2one('pv.pv.champ.row', string='Parent row', required=True, ondelete='cascade')
    subfield_id = fields.Many2one('pv.modele.subfield', string='Template sub-field', required=True)
    type_champ = fields.Selection(TYPE_CHAMP_SUB_SELECTION, string='Sub-field Type', required=True)

    def name_get(self):
        result = []
        for rec in self:
            label = rec.subfield_id.name if rec.subfield_id else _('Value')
            val = ''
            if rec.type_champ == 'char' and rec.valeur_char:
                val = rec.valeur_char
            elif rec.type_champ == 'integer' and rec.valeur_integer:
                val = str(rec.valeur_integer)
            elif rec.type_champ == 'float' and rec.valeur_float:
                val = str(rec.valeur_float)
            elif rec.type_champ == 'percentage' and rec.valeur_percentage:
                val = str(rec.valeur_percentage) + '%'
            elif rec.type_champ == 'boolean':
                val = _('Yes') if rec.valeur_boolean else _('No')
            elif rec.type_champ == 'date' and rec.valeur_date:
                val = str(rec.valeur_date)
            if val:
                name = '%s: %s' % (label, val)
            else:
                name = label
            result.append((rec.id, name))
        return result

    # Value fields
    valeur_char = fields.Char(string='Char Value')
    valeur_date = fields.Date(string='Date Value')
    valeur_integer = fields.Integer(string='Integer Value')
    valeur_float = fields.Float(string='Float Value')
    valeur_percentage = fields.Float(string='Percentage Value')
    valeur_boolean = fields.Boolean(string='Boolean Value')
    valeur_selection = fields.Char(string='Selection Value')

    value_input = fields.Char(string='Value', compute='_compute_value_input', inverse='_inverse_value_input', store=False)

    @api.depends('valeur_char', 'valeur_date', 'valeur_integer', 'valeur_float', 'valeur_percentage', 'valeur_boolean', 'type_champ')
    def _compute_value_input(self):
        for rec in self:
            if rec.type_champ == 'char': rec.value_input = rec.valeur_char
            elif rec.type_champ == 'integer': 
                rec.value_input = str(rec.valeur_integer) if rec.valeur_integer or rec.valeur_integer == 0 else ''
            elif rec.type_champ == 'float': 
                rec.value_input = str(rec.valeur_float) if rec.valeur_float or rec.valeur_float == 0.0 else ''
            elif rec.type_champ == 'percentage': 
                rec.value_input = str(rec.valeur_percentage) if rec.valeur_percentage or rec.valeur_percentage == 0.0 else ''
            elif rec.type_champ == 'boolean': 
                rec.value_input = 'True' if rec.valeur_boolean else 'False'
            elif rec.type_champ == 'date': 
                rec.value_input = str(rec.valeur_date) if rec.valeur_date else ''
            elif rec.type_champ == 'selection':
                rec.value_input = rec.valeur_selection or ''
            else:
                rec.value_input = ''

    def _inverse_value_input(self):
        for rec in self:
            val = (rec.value_input or '').strip()
            if not val:
                rec.valeur_char = False
                rec.valeur_integer = 0
                rec.valeur_float = 0.0
                rec.valeur_percentage = 0.0
                rec.valeur_boolean = False
                rec.valeur_date = False
                continue

            try:
                if rec.type_champ == 'char':
                    rec.valeur_char = val
                elif rec.type_champ == 'integer':
                    rec.valeur_integer = int(val)
                elif rec.type_champ == 'float':
                    rec.valeur_float = float(val)
                elif rec.type_champ == 'percentage':
                    rec.valeur_percentage = float(val)
                elif rec.type_champ == 'boolean':
                    if val.lower() not in ['true', 'false', '0', '1', 'yes', 'no', 'vrai', 'faux', 'y', 'n', 't', 'f']:
                        raise ValueError()
                    rec.valeur_boolean = val.lower() in ['true', '1', 'yes', 'vrai', 'y', 't']
                elif rec.type_champ == 'date':
                    rec.valeur_date = fields.Date.to_date(val)
                elif rec.type_champ == 'selection':
                    rec.valeur_selection = val
            except Exception:
                raise ValidationError(
                    _("Data Entry Error: The value '%(value)s' is not a valid %(type)s.") % {
                        'value': val,
                        'type': rec.type_champ.capitalize(),
                    }
                )

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records:
            if rec.row_id and rec.row_id.champ_id and rec.row_id.champ_id.pv_id:
                rec.row_id.champ_id.pv_id._recompute_state_if_needed()
        return records

    def write(self, vals):
        res = super().write(vals)
        for rec in self:
            if rec.row_id and rec.row_id.champ_id and rec.row_id.champ_id.pv_id:
                rec.row_id.champ_id.pv_id._recompute_state_if_needed()
        return res

    def action_edit_value(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Edit Value'),
            'res_model': 'pv.edit.row.value.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_row_value_id': self.id,
                'return_row_id': self.row_id.id,
            },
        }
