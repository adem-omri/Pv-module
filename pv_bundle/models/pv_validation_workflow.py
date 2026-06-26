from odoo import fields, models


class PvValidationWorkflow(models.Model):
    _name = 'pv.validation.workflow'
    _description = 'PV Validation Workflow'
    _order = 'name'

    name = fields.Char(string='Workflow name', required=True)
    step_ids = fields.One2many(
        'pv.validation.step',
        'workflow_id',
        string='Validation steps',
        copy=True,
    )
    step_count = fields.Integer(compute='_compute_step_count', string='Steps', store=False)
    active = fields.Boolean(default=True)

    def _compute_step_count(self):
        for wf in self:
            wf.step_count = len(wf.step_ids)

    def _get_first_step(self):
        self.ensure_one()
        steps = self.step_ids.sorted(key=lambda step: (step.sequence, step.id))
        return steps[:1] or False

    def _get_next_step(self, current_step):
        self.ensure_one()
        if not current_step:
            return False
        next_steps = self.step_ids.filtered(
            lambda step: step.sequence > current_step.sequence
        ).sorted(key=lambda step: (step.sequence, step.id))
        return next_steps[:1] or False
