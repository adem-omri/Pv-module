from odoo import _, api, fields, models
from odoo.exceptions import AccessError


class PvPvValidationLine(models.Model):
    _name = 'pv.pv.validation.line'
    _description = 'PV Validation Step Instance'
    _order = 'pv_id, sequence, id'

    pv_id = fields.Many2one(
        'pv.pv',
        required=True,
        ondelete='cascade',
        string='PV',
    )
    step_id = fields.Many2one(
        'pv.validation.step',
        required=True,
        ondelete='restrict',
        string='Step',
    )
    sequence = fields.Integer(string='Sequence', default=10)
    name = fields.Char(string='Step title', related='step_id.name', store=True)
    validator_user_id = fields.Many2one(
        'res.users',
        string='Assigned validator',
        readonly=True,
        help='Resolved when the line is activated.',
    )
    status = fields.Selection(
        [
            ('pending', 'Pending'),
            ('active', 'Awaiting approval'),
            ('approved', 'Approved'),
            ('refused', 'Refused'),
            ('skipped', 'Skipped'),
        ],
        default='pending',
        required=True,
        string='Status',
    )
    activated_date = fields.Date(string='Activated on', readonly=True)
    approved_date = fields.Date(string='Approved on', readonly=True)
    approved_by = fields.Many2one('res.users', string='Approved by', readonly=True)
    notification_sent = fields.Boolean(default=False, string='Notification sent')
    last_reminder_date = fields.Date(string='Last reminder sent', readonly=True)
    activity_id = fields.Many2one(
        'mail.activity',
        string='Validation activity',
        readonly=True,
        ondelete='set null',
        copy=False,
    )

    @api.model_create_multi
    def create(self, vals_list):
        step_model = self.env['pv.validation.step']
        for vals in vals_list:
            if vals.get('step_id') and 'sequence' not in vals:
                step = step_model.browse(vals['step_id'])
                if step.exists():
                    vals['sequence'] = step.sequence
        return super().create(vals_list)

    def _check_validator_access(self):
        """Hard guard: only the assigned validator may act on the step.

        Applies to managers, employees, the PV creator, and any other user —
        approval is strictly bound to the resolved validator on the active line.
        Bypassed for sudo() calls (cron / system).
        """
        if self.env.su:
            return
        user = self.env.user
        for line in self:
            if line.validator_user_id and line.validator_user_id.id != user.id:
                raise AccessError(_(
                    "Only the assigned validator (%s) can approve or refuse this step."
                ) % line.validator_user_id.display_name)

    def action_approve(self):
        self._check_validator_access()
        today = fields.Date.today()
        for line in self:
            line._close_activity(feedback='Approuvé')
            line.write({
                'status': 'approved',
                'approved_date': today,
                'approved_by': self.env.user.id,
            })
            line.pv_id._advance_validation()
        return True

    def action_refuse(self):
        self._check_validator_access()
        for line in self:
            if line.status != 'active':
                continue
            line._close_activity(feedback='Refusé')
            line.write({'status': 'refused'})
            line.pv_id._refuse_validation(line)
        return True

    def _activate(self):
        """Mark the line as active and resolve its validator.

        When no validator can be resolved (deleted user, missing manager…),
        the line is marked 'skipped' and the next step is activated instead
        — so the workflow never deadlocks.
        """
        today = fields.Date.today()
        for line in self:
            validator = line.step_id._resolve_validator(line.pv_id)
            if not validator:
                line.write({
                    'status': 'skipped',
                    'activated_date': today,
                    'validator_user_id': False,
                })
                line.pv_id._advance_validation()
                continue
            line.write({
                'status': 'active',
                'activated_date': today,
                'notification_sent': False,
                'validator_user_id': validator.id,
            })
        return True

    def _close_activity(self, feedback=None):
        for line in self.filtered('activity_id'):
            try:
                if feedback:
                    line.activity_id.action_feedback(feedback=feedback)
                else:
                    line.activity_id.unlink()
            except Exception:
                # Activity may already be gone (manual cleanup, etc.)
                pass
            line.activity_id = False
