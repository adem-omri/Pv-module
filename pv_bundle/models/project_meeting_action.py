from odoo import api, fields, models


class ProjectMeetingAction(models.Model):
    _name = 'project.meeting.action'
    _description = 'Meeting Action'
    _order = 'deadline, id'

    name = fields.Char(string='Name', required=True)
    meeting_id = fields.Many2one('project.meeting', string='Meeting', required=True, ondelete='cascade')
    project_id = fields.Many2one('project.project', string='Project', related='meeting_id.project_id', store=True, readonly=True)
    assigned_user_id = fields.Many2one('res.users', string='Assigned to')
    deadline = fields.Date(string='Deadline')
    status = fields.Selection([
        ('draft', 'Draft'),
        ('in_progress', 'In Progress'),
        ('done', 'Done'),
    ], string='Status', default='draft', required=True)

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        if self.env.context.get('skip_action_notify'):
            return records
        by_meeting = {}
        for rec in records:
            if rec.meeting_id and rec.assigned_user_id:
                by_meeting.setdefault(rec.meeting_id, set()).add(rec.id)
        for meeting, action_ids in by_meeting.items():
            meeting._notify_meeting_assignees(new_action_ids=action_ids)
        return records

    def write(self, vals):
        prev = {rec.id: rec.assigned_user_id.id for rec in self}
        result = super().write(vals)
        by_meeting = {}
        for rec in self:
            if rec.assigned_user_id and rec.assigned_user_id.id != prev.get(rec.id) and rec.meeting_id:
                by_meeting.setdefault(rec.meeting_id, set()).add(rec.id)
        for meeting, action_ids in by_meeting.items():
            meeting._notify_meeting_assignees(new_action_ids=action_ids)
        return result
