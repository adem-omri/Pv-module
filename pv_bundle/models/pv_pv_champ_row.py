from odoo import models, fields, api

class PvPvChampRow(models.Model):
    _name = 'pv.pv.champ.row'
    _description = 'Row of a complex field'
    _order = 'sequence'

    champ_id = fields.Many2one('pv.pv.champ', string='Parent complex field', required=True, ondelete='cascade')
    value_ids = fields.One2many('pv.pv.champ.row.value', 'row_id', string='Values', copy=True, prefetch=True)
    sequence = fields.Integer(string='Sequence', default=10)
    values_display = fields.Char(string='Values Summary', compute='_compute_values_display')

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if not res.get('value_ids'):
            champ_id = self.env.context.get('default_champ_id')
            if champ_id:
                champ = self.env['pv.pv.champ'].browse(champ_id)
                subfields = champ.modele_champ_id.subfield_ids if champ.modele_champ_id else self.env['pv.modele.subfield']
                if subfields:
                    res['value_ids'] = [(0, 0, {
                        'subfield_id': sf.id,
                        'type_champ': sf.type_champ,
                    }) for sf in subfields]
        return res

    @api.depends('value_ids.valeur_char', 'value_ids.valeur_date', 'value_ids.valeur_integer', 'value_ids.valeur_float', 'value_ids.valeur_percentage', 'value_ids.valeur_boolean')
    def _compute_values_display(self):
        for rec in self:
            parts = []
            for v in rec.value_ids:
                if not v.subfield_id or not v.subfield_id.name:
                    continue
                label = v.subfield_id.name

                val_str = ''
                if v.type_champ == 'char':
                    val_str = v.valeur_char or ''
                elif v.type_champ == 'integer':
                    val_str = '' if v.valeur_integer is False or v.valeur_integer is None else str(v.valeur_integer)
                elif v.type_champ == 'float':
                    val_str = '' if v.valeur_float is False or v.valeur_float is None else str(v.valeur_float)
                elif v.type_champ == 'percentage':
                    if v.valeur_percentage is False or v.valeur_percentage is None:
                        val_str = ''
                    else:
                        val_str = f"{v.valeur_percentage}%"
                elif v.type_champ == 'boolean':
                    val_str = 'Yes' if v.valeur_boolean else 'No'
                elif v.type_champ == 'date':
                    val_str = str(v.valeur_date) if v.valeur_date else ''

                if val_str:
                    parts.append(f"{label}: {val_str}")
                else:
                    parts.append(label)

            rec.values_display = ", ".join(parts)

    @api.onchange('champ_id')
    def _onchange_champ_id(self):
        """Auto-populate subfield rows in the UI when a new row is added."""
        if self.champ_id and self.champ_id.modele_champ_id and not self.value_ids:
            vals = []
            for subfield in self.champ_id.modele_champ_id.subfield_ids:
                vals.append((0, 0, {
                    'subfield_id': subfield.id,
                    'type_champ': subfield.type_champ,
                }))
            self.value_ids = vals

    @api.model_create_multi
    def create(self, vals_list):
        rows = super().create(vals_list)
        value_env = self.env['pv.pv.champ.row.value']
        for row in rows:
            # Auto-populate subfield value records if not already populated (fallback)
            if row.champ_id and row.champ_id.modele_champ_id and row.champ_id.modele_champ_id.subfield_ids:
                if not row.value_ids:
                    for subfield in row.champ_id.modele_champ_id.subfield_ids:
                        value_env.create({
                            'row_id': row.id,
                            'subfield_id': subfield.id,
                            'type_champ': subfield.type_champ
                        })
        return rows

    def write(self, vals):
        res = super().write(vals)
        for rec in self:
            if rec.champ_id and rec.champ_id.pv_id:
                rec.champ_id.pv_id._recompute_state_if_needed()
        return res

    def action_back_to_manage(self):
        self.ensure_one()
        if not self.champ_id:
            return {'type': 'ir.actions.act_window_close'}
        return self.champ_id.action_open_complex()
