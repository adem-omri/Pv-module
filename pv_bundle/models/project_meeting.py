import logging

from odoo import _, api, fields, models


_logger = logging.getLogger(__name__)


class ProjectMeeting(models.Model):
    _name = 'project.meeting'
    _description = 'Project Meeting'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'meeting_date desc, id desc'

    name = fields.Char(string='Name', required=True, tracking=True)
    project_id = fields.Many2one('project.project', string='Project', required=True, ondelete='cascade', tracking=True)
    meeting_date = fields.Date(string='Meeting Date', required=True, tracking=True)
    description = fields.Text(string='Description')
    action_ids = fields.One2many('project.meeting.action', 'meeting_id', string='Actions')

    def _build_meeting_email_body(self, user, user_actions, all_actions):
        date_str = fields.Date.to_date(self.meeting_date).strftime('%d/%m/%Y') if self.meeting_date else '—'
        project_name = self.project_id.name or '—'
        description_html = (self.description or '').replace('\n', '<br/>') or '—'

        def _fmt_action(a):
            assignee = a.assigned_user_id.name if a.assigned_user_id else '—'
            deadline = fields.Date.to_date(a.deadline).strftime('%d/%m/%Y') if a.deadline else '—'
            status_label = dict(a._fields['status'].selection).get(a.status, a.status or '—')
            return (
                f"<tr>"
                f"<td style='border:1px solid #ddd; padding:6px;'>{a.name or '—'}</td>"
                f"<td style='border:1px solid #ddd; padding:6px;'>{assignee}</td>"
                f"<td style='border:1px solid #ddd; padding:6px;'>{deadline}</td>"
                f"<td style='border:1px solid #ddd; padding:6px;'>{status_label}</td>"
                f"</tr>"
            )

        your_actions_html = ''.join(_fmt_action(a) for a in user_actions) or (
            "<tr><td colspan='4' style='border:1px solid #ddd; padding:6px; text-align:center;'><em>No actions assigned to you.</em></td></tr>"
        )
        all_actions_html = ''.join(_fmt_action(a) for a in all_actions) or (
            "<tr><td colspan='4' style='border:1px solid #ddd; padding:6px; text-align:center;'><em>No actions defined.</em></td></tr>"
        )

        return (
            f"<div style='font-family: Arial, sans-serif; font-size: 14px;'>"
            f"<p>Hello {user.name},</p>"
            f"<p>You have been assigned one or more actions in the following meeting:</p>"
            f"<table style='border-collapse: collapse;' border='1' cellpadding='6'>"
            f"<tr><td><strong>Meeting</strong></td><td>{self.name or '—'}</td></tr>"
            f"<tr><td><strong>Project</strong></td><td>{project_name}</td></tr>"
            f"<tr><td><strong>Date</strong></td><td>{date_str}</td></tr>"
            f"<tr><td><strong>Description</strong></td><td>{description_html}</td></tr>"
            f"</table>"
            f"<h4 style='margin-top:16px;'>Your actions</h4>"
            f"<table style='border-collapse: collapse; width:100%;' border='1' cellpadding='6'>"
            f"<tr style='background:#f5f5f5;'>"
            f"<th style='border:1px solid #ddd; padding:6px; text-align:left;'>Name</th>"
            f"<th style='border:1px solid #ddd; padding:6px; text-align:left;'>Assigned to</th>"
            f"<th style='border:1px solid #ddd; padding:6px; text-align:left;'>Deadline</th>"
            f"<th style='border:1px solid #ddd; padding:6px; text-align:left;'>Status</th>"
            f"</tr>"
            f"{your_actions_html}"
            f"</table>"
            f"<h4 style='margin-top:16px;'>All actions</h4>"
            f"<table style='border-collapse: collapse; width:100%;' border='1' cellpadding='6'>"
            f"<tr style='background:#f5f5f5;'>"
            f"<th style='border:1px solid #ddd; padding:6px; text-align:left;'>Name</th>"
            f"<th style='border:1px solid #ddd; padding:6px; text-align:left;'>Assigned to</th>"
            f"<th style='border:1px solid #ddd; padding:6px; text-align:left;'>Deadline</th>"
            f"<th style='border:1px solid #ddd; padding:6px; text-align:left;'>Status</th>"
            f"</tr>"
            f"{all_actions_html}"
            f"</table>"
            f"<p style='margin-top:16px;'>Best regards,<br/>{self.env.company.name}</p>"
            f"</div>"
        )

    def _notify_meeting_assignees(self, new_action_ids=None):
        """Notify each assignee (Odoo inbox + email) about the meeting and their actions.

        If new_action_ids is provided, only assignees of those actions are notified.
        Otherwise, all assignees of all actions are notified.
        """
        for meeting in self:
            actions_pool = meeting.action_ids
            if new_action_ids is not None:
                trigger_actions = actions_pool.filtered(lambda a: a.id in new_action_ids)
            else:
                trigger_actions = actions_pool

            assignees = trigger_actions.mapped('assigned_user_id')
            for user in assignees:
                if not user or not user.partner_id:
                    continue
                user_actions = actions_pool.filtered(lambda a: a.assigned_user_id.id == user.id)
                subject = _("Meeting assignment - %s") % (meeting.name or '')
                body_html = meeting._build_meeting_email_body(user, user_actions, actions_pool)

                try:
                    meeting.message_post(
                        subject=subject,
                        body=body_html,
                        partner_ids=[user.partner_id.id],
                        message_type='notification',
                        subtype_xmlid='mail.mt_comment',
                    )
                except Exception as e:
                    _logger.warning("Inbox notification failed for meeting %s, user %s: %s", meeting.id, user.id, e)

                email_to = (user.partner_id.email or '').strip()
                if not email_to:
                    continue
                try:
                    mail = self.env['mail.mail'].create({
                        'subject': subject,
                        'body_html': body_html,
                        'email_to': email_to,
                        'email_from': self.env.company.email or 'noreply@example.com',
                        'auto_delete': True,
                    })
                    mail.send()
                except Exception as e:
                    _logger.warning("Email notification failed for meeting %s, user %s: %s", meeting.id, user.id, e)

    @api.model_create_multi
    def create(self, vals_list):
        meetings = super(ProjectMeeting, self.with_context(skip_action_notify=True)).create(vals_list)
        for meeting in meetings:
            if meeting.action_ids.filtered('assigned_user_id'):
                meeting._notify_meeting_assignees()
        return meetings

    def write(self, vals):
        prev_assignees_by_meeting = {
            m.id: {(a.id, a.assigned_user_id.id) for a in m.action_ids if a.assigned_user_id}
            for m in self
        }
        result = super().write(vals)
        for meeting in self:
            current = {(a.id, a.assigned_user_id.id) for a in meeting.action_ids if a.assigned_user_id}
            new_pairs = current - prev_assignees_by_meeting.get(meeting.id, set())
            new_action_ids = {action_id for action_id, _user_id in new_pairs}
            if new_action_ids:
                meeting._notify_meeting_assignees(new_action_ids=new_action_ids)
        return result
