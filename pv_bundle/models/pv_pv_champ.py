from odoo import models, fields, api, _

from odoo.exceptions import ValidationError



TYPE_CHAMP_SELECTION = [

    ('char', 'Text'),

    ('date', 'Date'),

    ('integer', 'Integer'),

    ('float', 'Decimal'),

    ('percentage', 'Percentage'),

    ('boolean', 'Boolean'),

    ('selection', 'Selection'),

    ('complex', 'Complex'),

]



COND_OPERATOR_SELECTION = [

    ('=', 'Equal to'),

    ('!=', 'Different from'),

    ('>', 'Greater than'),

    ('<', 'Less than'),

]



class PvPvChamp(models.Model):

    _name = 'pv.pv.champ'

    _description = 'Field of a PV Instance'

    _order = 'sequence, id'



    pv_id = fields.Many2one('pv.pv', string='PV Instance', required=True, ondelete='cascade')

    modele_champ_id = fields.Many2one('pv.modele.champ', string='Template Field')

    name = fields.Char(string='Field Label')

    type_champ = fields.Selection(TYPE_CHAMP_SELECTION, string='Field Type')

    required = fields.Boolean(string='Required', default=False)

    carry_over = fields.Boolean(string="Carry over to next PV", default=False)
    carry_over_target_modele_champ_id = fields.Many2one(
        'pv.modele.champ',
        string='Carry over target',
        domain="[('modele_id', '=', modele_champ_id.modele_id), ('type_champ', '=', type_champ)]",
    )

    sequence = fields.Integer(string='Sequence', default=10)



    # Conditional visibility logic (snapshot via create)

    condition_field_id = fields.Many2one('pv.pv.champ', string='Depends on')

    condition_operator = fields.Selection(COND_OPERATOR_SELECTION, string='Operator')

    condition_value = fields.Char(string='Condition Value')

    

    is_visible = fields.Boolean(
        string='Is Visible',
        compute='_compute_is_visible',
        store=False,
        help="Evaluates conditional logic to determine if this field should be shown/validated."
    )



    # Value fields for non-complex types

    valeur_char = fields.Char(string='Char Value')

    valeur_date = fields.Date(string='Date Value')

    valeur_integer = fields.Integer(string='Integer Value')

    valeur_float = fields.Float(string='Float Value')

    valeur_percentage = fields.Float(string='Percentage Value')

    valeur_boolean = fields.Boolean(string='Boolean Value')

    valeur_selection = fields.Char(string='Selection Value')

    valeur_display = fields.Char(string='Value', compute='_compute_valeur_display', store=False)

    # Pour le type complexe
    row_ids = fields.One2many('pv.pv.champ.row', 'champ_id', string='Rows', copy=True, prefetch=True)

    @api.depends('valeur_char', 'valeur_date', 'valeur_integer', 'valeur_float', 'valeur_percentage', 'valeur_boolean', 'type_champ')
    def _compute_valeur_display(self):
        for rec in self:
            if rec.type_champ == 'char':
                rec.valeur_display = rec.valeur_char
            elif rec.type_champ == 'integer':
                rec.valeur_display = str(rec.valeur_integer) if rec.valeur_integer is not None else ''
            elif rec.type_champ == 'float':
                rec.valeur_display = str(rec.valeur_float) if rec.valeur_float is not None else ''
            elif rec.type_champ == 'percentage':
                p = rec.valeur_percentage or 0.0
                pct = max(0.0, min(100.0, p))
                rec.valeur_display = (
                    f"<div class=\"progress\" style=\"height:12px;\">"
                    f"<div class=\"progress-bar\" role=\"progressbar\" style=\"width: {pct}%;\"></div>"
                    f"</div><span style=\"margin-left:6px;\">{pct}%</span>"
                )
            elif rec.type_champ == 'boolean':
                rec.valeur_display = _('Yes') if rec.valeur_boolean else _('No')
            elif rec.type_champ == 'date':
                rec.valeur_display = str(rec.valeur_date) if rec.valeur_date else ''
            elif rec.type_champ == 'selection':
                rec.valeur_display = rec.valeur_selection or ''
            else:
                rec.valeur_display = ''

    @api.onchange('carry_over')
    def _onchange_carry_over(self):
        for rec in self:
            if not rec.carry_over:
                rec.carry_over_target_modele_champ_id = False
            elif not rec.carry_over_target_modele_champ_id and rec.modele_champ_id:
                rec.carry_over_target_modele_champ_id = rec.modele_champ_id

    def action_edit_value(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Edit Value'),
            'res_model': 'pv.edit.value.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'active_id': self.id},
        }

    @api.depends('condition_field_id.valeur_char', 'condition_field_id.valeur_integer',

                 'condition_field_id.valeur_float', 'condition_field_id.valeur_percentage', 

                 'condition_field_id.valeur_boolean', 'condition_field_id.is_visible')

    def _compute_is_visible(self):

        for rec in self:

            # Base case: no condition means visible

            if not rec.condition_field_id or not rec.condition_operator or rec.condition_value is None:

                rec.is_visible = True

                continue

            

            # If the field it depends on is itself hidden, this field hides.

            # This handles nested dependencies topologically.

            if not rec.condition_field_id.is_visible:

                rec.is_visible = False

                continue



            # Fetch the actual value based on the type of the target condition field

            target_field = rec.condition_field_id

            t_type = target_field.type_champ

            

            actual_val = None

            if t_type == 'char': actual_val = target_field.valeur_char

            elif t_type == 'integer': actual_val = target_field.valeur_integer

            elif t_type == 'float': actual_val = target_field.valeur_float

            elif t_type == 'percentage': actual_val = target_field.valeur_percentage

            elif t_type == 'boolean': actual_val = str(target_field.valeur_boolean)

            elif t_type == 'date': actual_val = target_field.valeur_date and str(target_field.valeur_date) or ''

            elif t_type == 'selection': actual_val = target_field.valeur_selection or ''
            

            

            # Normalize for comparison

            actual_val_str = str(actual_val) if actual_val is not None and str(actual_val) != 'False' else ''

            cond_val_str = str(rec.condition_value)



            # Evaluate

            is_vis = False

            try:

                if rec.condition_operator == '=':

                    is_vis = (actual_val_str == cond_val_str)

                elif rec.condition_operator == '!=':

                    is_vis = (actual_val_str != cond_val_str)

                elif rec.condition_operator == '>':

                    is_vis = (float(actual_val_str) > float(cond_val_str))

                elif rec.condition_operator == '<':

                    is_vis = (float(actual_val_str) < float(cond_val_str))

            except ValueError:

                # Type mismatch during float casting mostly. Safe fallback is False.

                is_vis = False

                

            rec.is_visible = is_vis
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('carry_over') and not vals.get('carry_over_target_modele_champ_id') and vals.get('modele_champ_id'):
                vals['carry_over_target_modele_champ_id'] = vals['modele_champ_id']
        records = super().create(vals_list)
        # Skip during pv.pv creation: mail.thread.create() hasn't subscribed the
        # creator yet, so workflow activation here would subscribe the validator
        # first and then mail.thread would hit the duplicate-follower constraint.
        # pv.pv.create() calls _recompute_state_if_needed() explicitly at the end.
        if not self.env.context.get('pv_pv_creating'):
            for rec in records:
                if rec.pv_id:
                    rec.pv_id._recompute_state_if_needed()
        return records

    def write(self, vals):
        res = super().write(vals)
        for rec in self:
            if rec.pv_id:
                rec.pv_id._recompute_state_if_needed()
        return res

    @api.constrains('carry_over', 'carry_over_target_modele_champ_id', 'type_champ', 'pv_id', 'modele_champ_id')
    def _check_carry_over_target_modele_champ(self):
        for rec in self:
            if not rec.carry_over:
                continue
            target = rec.carry_over_target_modele_champ_id or rec.modele_champ_id
            if not target:
                continue
            if rec.pv_id and target.modele_id != rec.pv_id.modele_id:
                raise ValidationError(_("The carry-over target must belong to the same template."))
            if target.type_champ != rec.type_champ:
                raise ValidationError(_("The carry-over target must have the same field type."))




    def action_open_complex(self):

        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Manage Rows: %s') % self.name,
            'view_mode': 'form',
            'res_model': 'pv.pv.champ',
            'res_id': self.id,
            'views': [(self.env.ref('pv_bundle.view_pv_champ_complex_form').id, 'form')],
            'target': 'new',
        }

    def action_create_row(self):
        self.ensure_one()
        row = self.env['pv.pv.champ.row'].create({
            'champ_id': self.id,
            'sequence': (max(self.row_ids.mapped('sequence')) + 10) if self.row_ids else 10,
        })
        return {
            'type': 'ir.actions.act_window',
            'name': _('Create Rows'),
            'view_mode': 'form',
            'res_model': 'pv.pv.champ.row',
            'res_id': row.id,
            'views': [(self.env.ref('pv_bundle.view_pv_champ_row_form').id, 'form')],
            'target': 'new',
        }

