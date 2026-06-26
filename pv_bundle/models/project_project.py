from odoo import api, fields, models


class ProjectProject(models.Model):
    _inherit = 'project.project'

    pv_assignment_ids = fields.One2many(
        'project.pv.assignment',
        'project_id',
        string='PV Schedules',
        copy=True,
    )
    pv_assignment_count = fields.Integer(
        string='PV Schedules',
        compute='_compute_pv_assignment_count',
    )

    meeting_ids = fields.One2many('project.meeting', 'project_id', string='Meetings')
    meeting_count = fields.Integer(compute='_compute_meeting_count', string='Meeting count')
    meeting_action_count = fields.Integer(compute='_compute_meeting_action_count', string='Action count')

    progress_report_ids = fields.One2many('project.progress.report', 'project_id', string='Progress Reports')
    progress_report_count = fields.Integer(compute='_compute_progress_report_count', string='Report count')

    @api.depends('pv_assignment_ids')
    def _compute_pv_assignment_count(self):
        for project in self:
            project.pv_assignment_count = len(project.pv_assignment_ids)

    @api.depends('meeting_ids')
    def _compute_meeting_count(self):
        for project in self:
            project.meeting_count = len(project.meeting_ids)

    def _compute_meeting_action_count(self):
        action_model = self.env['project.meeting.action']
        for project in self:
            project.meeting_action_count = action_model.search_count([
                ('meeting_id.project_id', '=', project.id),
            ])

    @api.depends('progress_report_ids')
    def _compute_progress_report_count(self):
        for project in self:
            project.progress_report_count = len(project.progress_report_ids)

    def _get_pv_schedules_action(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'PV Schedules',
            'res_model': 'project.pv.assignment',
            'view_mode': 'tree,form',
            'domain': [('project_id', '=', self.id)],
            'context': {'default_project_id': self.id},
        }

    def action_view_pv_assignments(self):
        return self._get_pv_schedules_action()

    def action_open_pv_assignments(self):
        return self._get_pv_schedules_action()

    def action_view_pv_schedules(self):
        return self._get_pv_schedules_action()

    def action_view_meetings(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Meetings',
            'res_model': 'project.meeting',
            'view_mode': 'tree,kanban,form',
            'domain': [('project_id', '=', self.id)],
            'context': {'default_project_id': self.id},
        }

    def action_view_meeting_actions(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Meeting Actions',
            'res_model': 'project.meeting.action',
            'view_mode': 'tree,kanban,form',
            'domain': [('meeting_id.project_id', '=', self.id)],
        }

    def action_view_progress_reports(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Progress Reports',
            'res_model': 'project.progress.report',
            'view_mode': 'tree,kanban,form',
            'domain': [('project_id', '=', self.id)],
            'context': {'default_project_id': self.id},
        }
