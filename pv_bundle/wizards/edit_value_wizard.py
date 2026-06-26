from odoo import models, fields, api

class EditValueWizard(models.TransientModel):
    _name = 'pv.edit.value.wizard'
    _description = 'Wizard to edit a PV field value'

    champ_id = fields.Many2one('pv.pv.champ', string='Field', required=True)
    type_champ = fields.Selection(related='champ_id.type_champ')

    value_char = fields.Char(string='Value')
    value_date = fields.Date(string='Value')
    value_integer = fields.Integer(string='Value')
    value_float = fields.Float(string='Value')
    value_percentage = fields.Float(string='Value')
    value_boolean = fields.Boolean(string='Value')
    value_selection = fields.Selection(selection='_get_selection_options', string='Selection')

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        champ = self.env['pv.pv.champ'].browse(self.env.context.get('active_id'))
        res['champ_id'] = champ.id
        res['value_char'] = champ.valeur_char
        res['value_date'] = champ.valeur_date
        res['value_integer'] = champ.valeur_integer
        res['value_float'] = champ.valeur_float
        res['value_percentage'] = champ.valeur_percentage
        res['value_boolean'] = champ.valeur_boolean
        res['value_selection'] = champ.valeur_selection
        return res

    def _get_selection_options(self):
        # Called at fields_get time with an empty recordset; use context instead of ensure_one
        champ_id = self.env.context.get('active_id') or self.env.context.get('default_champ_id')
        opts = []
        if champ_id:
            champ = self.env['pv.pv.champ'].browse(champ_id)
            if champ and champ.modele_champ_id and champ.modele_champ_id.option_ids:
                for o in champ.modele_champ_id.option_ids.sorted('sequence'):
                    # single-column configuration: label equals value
                    opts.append((o.value, o.value))
        return opts

    def action_save_value(self):
        self.ensure_one()
        self.champ_id.write({
            'valeur_char': self.value_char,
            'valeur_date': self.value_date,
            'valeur_integer': self.value_integer,
            'valeur_float': self.value_float,
            'valeur_percentage': self.value_percentage,
            'valeur_boolean': self.value_boolean,
            'valeur_selection': self.value_selection,
        })
        return {'type': 'ir.actions.act_window_close'}
