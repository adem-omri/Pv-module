from odoo import models, fields, api


class EditRowValueWizard(models.TransientModel):
    _name = 'pv.edit.row.value.wizard'
    _description = 'Wizard to edit a single sub-field value in a complex-field row'

    row_value_id = fields.Many2one('pv.pv.champ.row.value', string='Row value', required=True)
    subfield_name = fields.Char(related='row_value_id.subfield_id.name', readonly=True, string='Sub-field')
    type_champ = fields.Selection(related='row_value_id.type_champ', readonly=True)

    value_char = fields.Char(string='Value')
    value_date = fields.Date(string='Value')
    value_integer = fields.Integer(string='Value')
    value_float = fields.Float(string='Value')
    value_percentage = fields.Float(string='Value')
    value_boolean = fields.Boolean(string='Value')

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        rv_id = res.get('row_value_id') or self.env.context.get('default_row_value_id')
        if rv_id:
            rv = self.env['pv.pv.champ.row.value'].browse(rv_id)
            res['row_value_id'] = rv.id
            res['value_char'] = rv.valeur_char
            res['value_date'] = rv.valeur_date
            res['value_integer'] = rv.valeur_integer
            res['value_float'] = rv.valeur_float
            res['value_percentage'] = rv.valeur_percentage
            res['value_boolean'] = rv.valeur_boolean
        return res

    def action_save(self):
        self.ensure_one()
        rv = self.row_value_id
        vals = {}
        if rv.type_champ == 'char':
            vals['valeur_char'] = self.value_char
        elif rv.type_champ == 'date':
            vals['valeur_date'] = self.value_date
        elif rv.type_champ == 'integer':
            vals['valeur_integer'] = self.value_integer
        elif rv.type_champ == 'float':
            vals['valeur_float'] = self.value_float
        elif rv.type_champ == 'percentage':
            vals['valeur_percentage'] = self.value_percentage
        elif rv.type_champ == 'boolean':
            vals['valeur_boolean'] = self.value_boolean
        rv.write(vals)
        return self._return_to_row_form()

    def action_cancel(self):
        self.ensure_one()
        return self._return_to_row_form()

    def _return_to_row_form(self):
        row_id = self.env.context.get('return_row_id') or (self.row_value_id and self.row_value_id.row_id.id)
        if not row_id:
            return {'type': 'ir.actions.act_window_close'}
        return {
            'type': 'ir.actions.act_window',
            'name': 'Create Rows',
            'res_model': 'pv.pv.champ.row',
            'res_id': row_id,
            'view_mode': 'form',
            'views': [(self.env.ref('pv_bundle.view_pv_champ_row_form').id, 'form')],
            'target': 'new',
        }
