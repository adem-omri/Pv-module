from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError

class PvPv(models.Model):
    _name = 'pv.pv'
    _description = 'PV Instances'

    name = fields.Char(string='Name')
    modele_id = fields.Many2one('pv.modele', string='Template', required=True, ondelete='cascade')
    report_type_id = fields.Many2one(
        'pv.report.type',
        compute='_compute_report_type_id',
        string='Report type',
        store=True,
        readonly=True,
    )
    champ_ids = fields.One2many('pv.pv.champ', 'pv_id', string='Fields', copy=True, prefetch=True)
    validation_line_ids = fields.One2many(
        'pv.pv.validation.line',
        'pv_id',
        string='Validation steps',
    )
    current_validation_line_id = fields.Many2one(
        'pv.pv.validation.line',
        string='Current step',
        compute='_compute_current_validation_line',
        store=False,
    )
    can_approve = fields.Boolean(
        compute='_compute_can_approve',
        store=False,
        string='Can approve',
    )
    date = fields.Date(string='Date', default=fields.Date.context_today)
    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('in_validation', 'In validation'),
            ('validated', 'Validated'),
            ('canceled', 'Canceled'),
        ],
        string='State',
        default='draft',
        required=True,
        copy=False,
    )

    @api.depends('modele_id', 'modele_id.report_type_id')
    def _compute_report_type_id(self):
        for pv in self:
            pv.report_type_id = pv.modele_id.report_type_id

    @api.depends('validation_line_ids.status')
    def _compute_current_validation_line(self):
        for pv in self:
            active_line = pv.validation_line_ids.filtered(lambda l: l.status == 'active')
            pv.current_validation_line_id = active_line[:1] if active_line else False

    @api.depends('state', 'current_validation_line_id', 'current_validation_line_id.validator_user_id')
    def _compute_can_approve(self):
        for pv in self:
            line = pv.current_validation_line_id
            if pv.state != 'in_validation' or not line:
                pv.can_approve = False
                continue
            pv.can_approve = line.validator_user_id == self.env.user

    @api.onchange('modele_id')
    def _onchange_modele_id(self):
        if self.modele_id:
            champ_commands = [(5, 0, 0)]
            for champ in self.modele_id.champ_ids:
                champ_commands.append((0, 0, {
                    'modele_champ_id': champ.id,
                    'name': champ.name,
                    'type_champ': champ.type_champ,
                    'required': champ.required,
                    'carry_over': champ.carry_over,
                    'carry_over_target_modele_champ_id': champ.id if champ.carry_over else False,
                    'sequence': champ.sequence,
                    'condition_operator': champ.condition_operator,
                    'condition_value': champ.condition_value,
                }))
            self.champ_ids = champ_commands

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            vals['state'] = 'draft'
            if not vals.get('name') and vals.get('modele_id'):
                template = self.env['pv.modele'].browse(vals['modele_id'])
                date_str = fields.Date.today().strftime('%Y-%m-%d')
                vals['name'] = _("PV - %(template)s - %(date)s") % {
                    'template': template.name,
                    'date': date_str,
                }

        # Use pv_pv_creating context so pv.pv.champ.create() defers
        # _recompute_state_if_needed() until after mail.thread.create() has
        # subscribed the creator as a follower (check_existing=False).  Without
        # this deferral, workflow activation during champ creation subscribes the
        # validator first, then mail.thread tries to subscribe the same partner
        # again → duplicate mail.followers constraint violation.
        pvs = super(PvPv, self.with_context(pv_pv_creating=True)).create(vals_list)

        for pv in pvs:
            if not pv.champ_ids and pv.modele_id:
                for champ in pv.modele_id.champ_ids:
                    self.env['pv.pv.champ'].create({
                        'pv_id': pv.id,
                        'modele_champ_id': champ.id,
                        'name': champ.name,
                        'type_champ': champ.type_champ,
                        'required': champ.required,
                        'carry_over': champ.carry_over,
                        'carry_over_target_modele_champ_id': champ.id if champ.carry_over else False,
                        'sequence': champ.sequence,
                        'condition_operator': champ.condition_operator,
                        'condition_value': champ.condition_value,
                    })

            template_to_pv_map = {champ.modele_champ_id.id: champ.id for champ in pv.champ_ids}
            for champ in pv.champ_ids:
                if champ.modele_champ_id.condition_field_id:
                    target_id = template_to_pv_map.get(champ.modele_champ_id.condition_field_id.id)
                    if target_id and not champ.condition_field_id:
                        champ.condition_field_id = target_id
            pv._recompute_state_if_needed()

        return pvs

    def write(self, vals):
        vals.pop('state', None)
        res = super().write(vals)
        for rec in self:
            rec._recompute_state_if_needed()
        # Block save when required visible fields are missing.
        # Skipped on programmatic writes (use context key skip_required_fields_check=True).
        # The initial create() that generates champ_ids is NOT affected — it goes through
        # create(), not write().
        if not self.env.context.get('skip_required_fields_check'):
            for rec in self:
                if rec.champ_ids:
                    rec._check_required_fields_on_save()
        return res

    def _get_carry_over_value_field(self, champ_type):
        return {
            'char': 'valeur_char',
            'selection': 'valeur_selection',
            'integer': 'valeur_integer',
            'float': 'valeur_float',
            'percentage': 'valeur_percentage',
            'date': 'valeur_date',
            'boolean': 'valeur_boolean',
        }.get(champ_type)

    def _is_carry_over_type_compatible(self, source_type, target_type):
        text_types = {'char', 'selection'}
        numeric_types = {'integer', 'float', 'percentage'}

        if source_type in text_types and target_type in text_types:
            return True
        if source_type in numeric_types and target_type in numeric_types:
            return True
        if source_type == target_type and source_type in {'date', 'boolean', 'complex'}:
            return True
        return False

    def _convert_carry_over_value(self, value, source_type, target_type):
        text_types = {'char', 'selection'}
        numeric_types = {'integer', 'float', 'percentage'}

        if source_type in text_types and target_type in text_types:
            return value
        if source_type in numeric_types and target_type in numeric_types:
            if target_type == 'integer':
                return int(round(float(value)))
            return float(value)
        return value

    def _apply_carry_over(self, source_pv):
        self.ensure_one()
        source_pv = source_pv[:1]
        if not source_pv:
            return

        destination_by_modele_champ = {}
        destination_by_name = {}
        for dst_champ in self.champ_ids:
            if dst_champ.modele_champ_id and dst_champ.modele_champ_id.id not in destination_by_modele_champ:
                destination_by_modele_champ[dst_champ.modele_champ_id.id] = dst_champ
            if dst_champ.name and dst_champ.name not in destination_by_name:
                destination_by_name[dst_champ.name] = dst_champ

        for src_champ in source_pv.champ_ids.filtered(lambda champ: champ.carry_over):
            target_modele_champ = src_champ.carry_over_target_modele_champ_id or src_champ.modele_champ_id
            dst_champ = target_modele_champ and destination_by_modele_champ.get(target_modele_champ.id)
            if not dst_champ:
                dst_champ = destination_by_name.get(src_champ.name)
            if not dst_champ:
                continue
            if not self._is_carry_over_type_compatible(src_champ.type_champ, dst_champ.type_champ):
                continue

            if dst_champ.type_champ == 'complex':
                self._carry_over_complex_rows(src_champ, dst_champ)
                continue

            source_field = self._get_carry_over_value_field(src_champ.type_champ)
            target_field = self._get_carry_over_value_field(dst_champ.type_champ)
            if not source_field or not target_field:
                continue

            source_value = src_champ[source_field]
            target_value = self._convert_carry_over_value(source_value, src_champ.type_champ, dst_champ.type_champ)
            dst_champ.write({target_field: target_value})

    def _carry_over_complex_rows(self, src_champ, dst_champ):
        row_model = self.env['pv.pv.champ.row']

        schema_row = dst_champ.row_ids[:1]
        if not schema_row:
            schema_row = row_model.create({'champ_id': dst_champ.id})

        dst_subfields = {
            (value.subfield_id.name, value.type_champ)
            for value in schema_row.value_ids
            if value.subfield_id and value.subfield_id.name
        }

        if dst_champ.row_ids:
            dst_champ.row_ids.unlink()

        for src_row in src_champ.row_ids:
            new_row = row_model.create({'champ_id': dst_champ.id})
            for dst_value in new_row.value_ids:
                if not dst_value.subfield_id or not dst_value.subfield_id.name:
                    continue

                dst_key = (dst_value.subfield_id.name, dst_value.type_champ)
                if dst_key not in dst_subfields:
                    continue

                src_value = src_row.value_ids.filtered(lambda value:
                    value.subfield_id
                    and value.subfield_id.name == dst_value.subfield_id.name
                    and self._is_carry_over_type_compatible(value.type_champ, dst_value.type_champ)
                )[:1]
                if not src_value:
                    continue

                source_field = self._get_carry_over_value_field(src_value.type_champ)
                target_field = self._get_carry_over_value_field(dst_value.type_champ)
                if not source_field or not target_field:
                    continue

                source_value = src_value[source_field]
                target_value = self._convert_carry_over_value(source_value, src_value.type_champ, dst_value.type_champ)
                dst_value.write({target_field: target_value})

    @api.constrains('champ_ids', 'state')
    def _validate_required_fields(self):
        for pv in self:
            if pv.state != 'validated':
                continue
            for champ in pv.champ_ids:
                if not (champ.is_visible and champ.required):
                    continue
                if champ.type_champ == 'complex':
                    required_subs = champ.modele_champ_id and champ.modele_champ_id.subfield_ids.filtered(lambda s: s.required) or self.env['pv.modele.subfield']
                    if required_subs:
                        if not champ.row_ids:
                            raise ValidationError(_("The field '%s' is required and cannot be empty.") % champ.name)
                        for row in champ.row_ids:
                            for sub in required_subs:
                                v = row.value_ids.filtered(lambda rv: rv.subfield_id.id == sub.id)[:1]
                                if not v:
                                    raise ValidationError(_("The field '%s' is required and cannot be empty.") % champ.name)
                                if v.type_champ == 'boolean':
                                    continue
                                if v.type_champ in ('integer', 'float', 'percentage'):
                                    continue  # 0 is valid
                                val = getattr(v, {
                                    'char': 'valeur_char', 'date': 'valeur_date',
                                    'selection': 'valeur_selection',
                                }.get(v.type_champ, ''), None)
                                if not val:
                                    raise ValidationError(_("The field '%s' is required and cannot be empty.") % champ.name)
                    continue
                if champ.type_champ == 'boolean':
                    continue
                if champ.type_champ in ('integer', 'float', 'percentage'):
                    continue  # 0 is valid; Odoo never stores None for numeric fields
                val = getattr(champ, {
                    'char': 'valeur_char', 'date': 'valeur_date',
                    'selection': 'valeur_selection',
                }.get(champ.type_champ, ''), None)
                if not val:
                    raise ValidationError(_("The field '%s' is required and cannot be empty.") % champ.name)

    def _has_all_required_values(self):
        self.ensure_one()
        any_value_present = False
        for champ in self.champ_ids:
            if not (champ.is_visible and champ.required):
                # Track if any non-required value is present so an entirely empty PV does not validate
                if champ.type_champ == 'complex':
                    if champ.row_ids:
                        any_value_present = True
                elif champ.type_champ == 'boolean':
                    any_value_present = True  # False is a valid boolean value
                elif champ.type_champ in ('integer', 'float', 'percentage'):
                    any_value_present = True  # 0 is valid
                else:
                    val = getattr(champ, {
                        'char': 'valeur_char', 'date': 'valeur_date',
                        'selection': 'valeur_selection',
                    }.get(champ.type_champ, ''), None)
                    if val:
                        any_value_present = True
                continue
            if champ.type_champ == 'complex':
                required_subs = champ.modele_champ_id and champ.modele_champ_id.subfield_ids.filtered(lambda s: s.required) or self.env['pv.modele.subfield']
                if required_subs:
                    if not champ.row_ids:
                        return False
                    for row in champ.row_ids:
                        for sub in required_subs:
                            v = row.value_ids.filtered(lambda rv: rv.subfield_id.id == sub.id)[:1]
                            if not v:
                                return False
                            if v.type_champ in ('boolean', 'integer', 'float', 'percentage'):
                                continue  # always considered filled
                            val = getattr(v, {
                                'char': 'valeur_char', 'date': 'valeur_date',
                                'selection': 'valeur_selection',
                            }.get(v.type_champ, ''), None)
                            if not val:
                                return False
                continue
            if champ.type_champ == 'boolean':
                any_value_present = True
                continue
            if champ.type_champ in ('integer', 'float', 'percentage'):
                any_value_present = True  # 0 is valid; Odoo never stores None for numeric fields
                continue
            val = getattr(champ, {
                'char': 'valeur_char', 'date': 'valeur_date',
                'selection': 'valeur_selection',
            }.get(champ.type_champ, ''), None)
            if not val:
                return False
            any_value_present = True
        # If there are no required fields at all, do not validate an entirely empty PV
        if not any(self.champ_ids.filtered(lambda c: c.required)) and not any_value_present:
            return False
        return True

    def _check_required_fields_on_save(self):
        """Raise ValidationError if any visible required field has no value.

        Called from write() AFTER super() so all child values are already committed.
        The initial create() — which generates the champ_ids for the first time — goes
        through create(), not write(), so it is never blocked by this check.

        Rules:
        - boolean fields: never blocked (False is a valid value)
        - integer/float/percentage: 0 is valid; only None means missing
        - complex fields: blocked only when there are no rows at all
        - all others (char, selection, date): blocked when empty/falsy
        """
        self.ensure_one()
        missing = []
        for champ in self.champ_ids:
            if not (champ.is_visible and champ.required):
                continue
            if champ.type_champ == 'boolean':
                continue  # False is a valid filled value
            if champ.type_champ == 'complex':
                if not champ.row_ids:
                    missing.append(champ.name or '?')
                continue
            val = None
            if champ.type_champ == 'char':
                val = champ.valeur_char
            elif champ.type_champ == 'integer':
                val = champ.valeur_integer
            elif champ.type_champ == 'float':
                val = champ.valeur_float
            elif champ.type_champ == 'percentage':
                val = champ.valeur_percentage
            elif champ.type_champ == 'selection':
                val = champ.valeur_selection
            elif champ.type_champ == 'date':
                val = champ.valeur_date
            # For numeric types 0 is a valid answer — only None means "never set"
            if champ.type_champ in ('integer', 'float', 'percentage'):
                if val is None:
                    missing.append(champ.name or '?')
            else:
                if not val:
                    missing.append(champ.name or '?')
        if missing:
            raise ValidationError(
                _("Please fill in all required fields before saving:\n- %s")
                % "\n- ".join(missing)
            )

    def _ensure_validation_lines(self):
        self.ensure_one()
        if self.modele_id.validation_workflow_id and not self.validation_line_ids:
            self._initialize_validation_workflow()

    def _is_validation_complete(self):
        self.ensure_one()
        workflow = self.modele_id.validation_workflow_id
        if not workflow:
            return True
        if not self.validation_line_ids:
            return False
        if self.validation_line_ids.filtered(
            lambda line: line.status in ('pending', 'active', 'refused')
        ):
            return False
        final_step = workflow.step_ids.filtered('is_final_step')[:1]
        if final_step:
            final_line = self.validation_line_ids.filtered(lambda line: line.step_id.id == final_step.id)[:1]
            if not final_line or final_line.status != 'approved':
                return False
        return True

    def _recompute_state_if_needed(self):
        for rec in self:
            # 'canceled' is a terminal state: never recompute it back to draft/in_validation/validated.
            if rec.state == 'canceled':
                continue
            if not rec._has_all_required_values():
                new_state = 'draft'
            elif rec.modele_id.validation_workflow_id:
                rec._ensure_validation_lines()
                if rec._is_validation_complete():
                    new_state = 'validated'
                else:
                    new_state = 'in_validation'
            else:
                new_state = 'validated'

            if rec.state != new_state:
                rec.env.cr.execute("UPDATE pv_pv SET state=%s WHERE id=%s", (new_state, rec.id))
                rec.invalidate_recordset(['state'])

    def _initialize_validation_workflow(self):
        self.ensure_one()
        workflow = self.modele_id.validation_workflow_id
        if not workflow:
            return

        for step in workflow.step_ids.sorted(key=lambda s: (s.sequence, s.id)):
            self.env['pv.pv.validation.line'].create(
                {
                    'pv_id': self.id,
                    'step_id': step.id,
                    'sequence': step.sequence,
                    'status': 'pending',
                }
            )

        first_line = self.validation_line_ids.sorted('sequence')[:1]
        if first_line:
            first_line._activate()

    def _advance_validation(self):
        self.ensure_one()
        self._ensure_validation_lines()
        if self._is_validation_complete():
            self.env.cr.execute("UPDATE pv_pv SET state='validated' WHERE id=%s", (self.id,))
            self.invalidate_recordset(['state'])
            return

        next_line = self.validation_line_ids.filtered(
            lambda line: line.status == 'pending'
        ).sorted('sequence')[:1]
        if next_line:
            next_line._activate()
        else:
            self.env.cr.execute("UPDATE pv_pv SET state='in_validation' WHERE id=%s", (self.id,))
            self.invalidate_recordset(['state'])

    def action_approve_current_step(self):
        self.ensure_one()
        if not self.can_approve:
            raise UserError('You cannot approve the current step.')
        self.current_validation_line_id.action_approve()
        return True

    def action_refuse_current_step(self):
        self.ensure_one()
        if not self.can_approve:
            raise UserError('You cannot refuse the current step.')
        next_action = self.env.ref('pv_bundle.action_pv_pv').read()[0]
        next_action['target'] = 'current'
        self.current_validation_line_id.action_refuse()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('PV refused'),
                'message': _('The PV has been refused and moved to Canceled.'),
                'type': 'warning',
                'sticky': False,
                'next': next_action,
            },
        }
