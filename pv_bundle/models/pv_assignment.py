import logging
from datetime import date, timedelta
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


_logger = logging.getLogger(__name__)


WEEKDAY_SELECTION = [
    ('0', 'Monday'),
    ('1', 'Tuesday'),
    ('2', 'Wednesday'),
    ('3', 'Thursday'),
    ('4', 'Friday'),
    ('5', 'Saturday'),
    ('6', 'Sunday'),
]


def _first_weekday_on_or_after(ref_date, weekday_int):
    """Return ref_date if it already falls on weekday_int, else the next such date."""
    days_ahead = (weekday_int - ref_date.weekday()) % 7
    return ref_date + timedelta(days=days_ahead)


def _calc_initial_next_run(frequency, weekday_str, today, once_date=None):
    """Compute the initial next_run date from today for the given frequency/weekday."""
    if frequency == 'once':
        return once_date or today
    if frequency == 'daily':
        return today
    target = int(weekday_str or 0)
    if frequency == 'weekly':
        return _first_weekday_on_or_after(today, target)
    if frequency == 'monthly':
        first_in_month = _first_weekday_on_or_after(date(today.year, today.month, 1), target)
        if first_in_month >= today:
            return first_in_month
        next_month = today.month % 12 + 1
        next_year = today.year + (1 if today.month == 12 else 0)
        return _first_weekday_on_or_after(date(next_year, next_month, 1), target)
    return today


class ProjectPvAssignment(models.Model):
    _name = 'project.pv.assignment'
    _description = 'PV Template Assignment for Users within Projects'
    _order = 'project_id, modele_id, id'

    project_id = fields.Many2one('project.project', string='Project', required=True, ondelete='cascade')
    user_id = fields.Many2one('res.users', string='User')
    modele_id = fields.Many2one('pv.modele', string='PV Template', required=True, ondelete='cascade')

    frequency = fields.Selection([
        ('weekly', 'Weekly'),
        ('daily', 'Daily'),
        ('monthly', 'Monthly'),
        ('once', 'Once'),
    ], string='Frequency', required=True, default='weekly')
    weekday = fields.Selection(WEEKDAY_SELECTION, string='Weekday', default='3',
                               help='The day on which reminders are sent (used for Weekly and Monthly frequencies)')
    interval = fields.Integer(string='Interval', default=1,
                              help='Number of periods between reminders (e.g., every 2 weeks)')
    once_date = fields.Date(string='Send On', help='The exact date on which the notification will be sent (used for Once frequency)')
    until_date = fields.Date(
        string='Active until',
        help='If set, no new PV will be generated on or after this date. The assignment will be deactivated automatically.',
    )
    recipient_ids = fields.One2many(
        'pv.assignment.recipient',
        'assignment_id',
        string="Distribution list",
        help="Recipients who will receive the validated PV report by email."
    )
    recipient_count = fields.Integer(string='Recipients', compute='_compute_recipient_count', store=False)
    next_run = fields.Date(string='Next Reminder On', readonly=True)
    active = fields.Boolean(default=True)

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if 'project_id' not in res and self.env.context.get('active_model') == 'project.project':
            res['project_id'] = self.env.context.get('active_id')
        return res

    def _get_recipient_emails(self):
        self.ensure_one()
        emails = []
        seen = set()
        for r in self.recipient_ids:
            if r.recipient_type == 'internal' and r.user_id and r.user_id.email:
                email = (r.user_id.email or '').strip()
                key = email.lower()
                if email and key not in seen:
                    seen.add(key)
                    emails.append(email)
            elif r.recipient_type == 'external' and r.email:
                email = (r.email or '').strip()
                key = email.lower()
                if email and key not in seen:
                    seen.add(key)
                    emails.append(email)
        return emails

    def _compute_recipient_count(self):
        for rec in self:
            rec.recipient_count = len(rec.recipient_ids)

    def _get_assignment_user(self):
        self.ensure_one()
        internal_recipient = self.recipient_ids.filtered(
            lambda r: r.recipient_type == 'internal' and r.user_id
        )[:1]
        if internal_recipient:
            return internal_recipient.user_id
        return False

    @api.constrains('recipient_ids')
    def _check_recipient_ids_required(self):
        for rec in self:
            if not rec.recipient_ids:
                raise ValidationError(_("Please add at least one recipient in the distribution list."))

    def _send_validated_pv_report(self, pv):
        self.ensure_one()
        recipient_emails = self._get_recipient_emails()
        if not recipient_emails:
            return False

        subject = _("Validated PV - %s") % (pv.name or '')
        company_name = self.env.company.name or ''
        pv_date = pv.date.strftime('%d/%m/%Y') if pv.date else '—'
        project_name = pv.project_id.name if pv.project_id else '—'
        responsible_name = pv.responsible_id.name if pv.responsible_id else '—'

        field_lines = []
        for champ in pv.champ_ids.filtered(lambda c: c.is_visible):
            if not champ.valeur_display:
                continue
            field_lines.append(f"{champ.name} : {champ.valeur_display}")

        fields_html = "<br/>".join(field_lines)
        body_html = (
            '<div style="font-family: Arial, sans-serif; font-size: 14px;">'
            f'<p>{_("Hello,")}</p>'
            f'<p>{_("The following PV has been validated and is available for review:")}</p>'
            '<table style="border-collapse:collapse">'
            f'<tr><td style="padding:4px 12px"><strong>{_("Name")}</strong></td><td style="padding:4px 12px">{pv.name or "—"}</td></tr>'
            f'<tr><td style="padding:4px 12px"><strong>{_("Project")}</strong></td><td style="padding:4px 12px">{project_name}</td></tr>'
            f'<tr><td style="padding:4px 12px"><strong>{_("Responsible")}</strong></td><td style="padding:4px 12px">{responsible_name}</td></tr>'
            f'<tr><td style="padding:4px 12px"><strong>{_("Date")}</strong></td><td style="padding:4px 12px">{pv_date}</td></tr>'
            '</table>'
            f'<p><strong>{_("Visible fields:")}</strong></p>'
            f'<p>{fields_html}</p>'
            f'<p>{_("Kind regards,")}<br/>{company_name}</p>'
            '</div>'
        )

        author_partner = self.env.user.partner_id
        sender_email = self.env.company.email or 'noreply@example.com'
        mail_model = self.env['mail.mail'].sudo()
        mail_created = False
        for email_address in recipient_emails:
            try:
                mail = mail_model.create({
                    'model': 'pv.pv',
                    'res_id': pv.id,
                    'subject': subject,
                    'body_html': body_html,
                    'email_to': email_address,
                    'email_from': sender_email,
                    'author_id': author_partner.id if author_partner else False,
                    'auto_delete': False,
                })
                mail_created = True
                mail.send()
            except Exception as e:
                _logger.error(
                    "PV distribution send failed for assignment %s to %s: %s",
                    self.id,
                    email_address,
                    e,
                )
        return mail_created

    @api.model_create_multi
    def create(self, vals_list):
        today = fields.Date.context_today(self)
        for vals in vals_list:
            if not vals.get('next_run'):
                computed_next_run = _calc_initial_next_run(
                    vals.get('frequency', 'weekly'),
                    vals.get('weekday', '3'),
                    today,
                    once_date=vals.get('once_date'),
                )
                until_date = fields.Date.to_date(vals.get('until_date')) if vals.get('until_date') else False
                if until_date and computed_next_run >= until_date:
                    vals['next_run'] = False
                    vals['active'] = False
                else:
                    vals['next_run'] = computed_next_run
        records = super().create(vals_list)
        for rec in records:
            rec._notify_if_due()
        return records

    def _notify_if_due(self):
        """Create a PV and schedule an activity for each assignment that is due today."""
        self.ensure_one()
        today = fields.Date.today()
        if self.until_date and today >= self.until_date:
            self.write({'active': False, 'next_run': False})
            return
        if not (self.active and self.next_run and self.next_run <= today):
            return

        # Resolve the responsible user BEFORE creating the PV.  If the
        # template has no required fields (or only optional boolean fields),
        # _recompute_state_if_needed() fires at the end of create() and
        # immediately activates the workflow.  The validator for a 'creator'
        # step would then be pv.create_uid — the cron/OdooBot user — unless
        # project_id, assignment_id and responsible_id are already present on
        # the record at that moment.
        assignment_user = self._get_assignment_user()
        create_vals = {
            'name': False,
            'modele_id': self.modele_id.id,
            'date': today,
            'project_id': self.project_id.id,
            'assignment_id': self.id,
        }
        if assignment_user:
            create_vals['responsible_id'] = assignment_user.id
        pv = self.env['pv.pv'].create(create_vals)

        previous_pv = self.env['pv.pv'].search([
            ('project_id', '=', self.project_id.id),
            ('modele_id', '=', self.modele_id.id),
            ('id', '!=', pv.id),
        ], order='date desc, id desc', limit=1)
        if previous_pv:
            pv._apply_carry_over(previous_pv)
            # pv.pv.champ.write() (used in carry-over) does not call
            # _recompute_state_if_needed; re-run it explicitly so that
            # carried-over values can advance the workflow state.
            pv.with_context(skip_required_fields_check=True)._recompute_state_if_needed()

        self._dispatch_pv_generated_notifications(pv, today)
        self.action_plan_next()

    def _dispatch_pv_generated_notifications(self, pv, today):
        """Send the generation-time notification to every recipient.

        Policy:
          - internal recipient -> Odoo notification (TODO activity + chatter/inbox).
            Per-user notification preference still applies for the email side-effect
            of message_post, by design.
          - external recipient -> forced email via mail.mail.

        Loops over the full distribution list so multiple internals and multiple
        externals are all served. Failure for one recipient does not block the rest.
        """
        self.ensure_one()
        activity_type = self.env.ref('mail.mail_activity_data_todo', raise_if_not_found=False)
        for recipient in self.recipient_ids:
            if recipient.recipient_type == 'internal' and recipient.user_id:
                self._post_internal_notification(pv, recipient.user_id, activity_type, today)
            elif recipient.recipient_type == 'external' and recipient.email:
                self._send_external_notification(pv, recipient.email)

    def _build_pv_generated_notification(self, pv, recipient_name=''):
        """Return (subject, body_html) for the generation-time notification."""
        self.ensure_one()
        template_name = self.modele_id.name or ''
        project_name = self.project_id.name or ''
        subject = _("New PV to fill: %s") % (pv.name or template_name)
        greeting = _("Hello %s,") % recipient_name if recipient_name else _("Hello,")
        body_html = (
            '<div style="font-family: Arial, sans-serif; font-size: 14px;">'
            f'<p>{greeting}</p>'
            f'<p>{_("A new PV has been generated and assigned to you. Please fill it in.")}</p>'
            '<table style="border-collapse:collapse">'
            f'<tr><td style="padding:4px 12px"><strong>{_("PV")}</strong></td>'
            f'<td style="padding:4px 12px">{pv.name or "—"}</td></tr>'
            f'<tr><td style="padding:4px 12px"><strong>{_("Template")}</strong></td>'
            f'<td style="padding:4px 12px">{template_name}</td></tr>'
            f'<tr><td style="padding:4px 12px"><strong>{_("Project")}</strong></td>'
            f'<td style="padding:4px 12px">{project_name}</td></tr>'
            '</table>'
            f'<p>{_("Kind regards.")}</p>'
            '</div>'
        )
        return subject, body_html

    def _post_internal_notification(self, pv, user, activity_type, today):
        """Schedule a TODO activity and post a chatter/inbox notification for an internal user."""
        self.ensure_one()
        if not user or not user.partner_id:
            return
        if activity_type:
            try:
                pv.activity_schedule(
                    activity_type_id=activity_type.id,
                    user_id=user.id,
                    note=_("Please fill PV '%(pv)s' for template '%(template)s'.") % {
                        'pv': pv.name,
                        'template': self.modele_id.name,
                    },
                    date_deadline=today,
                )
            except Exception as e:
                _logger.warning(
                    "PV activity scheduling failed for assignment %s, user %s: %s",
                    self.id, user.id, e,
                )
        subject, body_html = self._build_pv_generated_notification(pv, user.name or '')
        try:
            # mail_notify_author=True overrides Odoo's "do not notify the author
            # of their own messages" filter (mail_thread._notify_get_recipients).
            # Required when the assignment user is the same person who triggered
            # the schedule (self-assignment), otherwise the inbox bubble is dropped.
            pv.with_context(mail_notify_author=True)._notify_user(user, subject, body_html)
        except Exception as e:
            _logger.warning(
                "PV internal notification failed for assignment %s, user %s: %s",
                self.id, user.id, e,
            )

    def _send_external_notification(self, pv, email_address):
        """Send a direct email (mail.mail) to an external recipient when the PV is generated."""
        self.ensure_one()
        if not email_address:
            return
        subject, body_html = self._build_pv_generated_notification(pv)
        author_partner = self.env.user.partner_id
        sender_email = self.env.company.email or 'noreply@example.com'
        try:
            mail = self.env['mail.mail'].sudo().create({
                'model': 'pv.pv',
                'res_id': pv.id,
                'subject': subject,
                'body_html': body_html,
                'email_to': email_address,
                'email_from': sender_email,
                'author_id': author_partner.id if author_partner else False,
                'auto_delete': False,
            })
            mail.send()
        except Exception as e:
            _logger.error(
                "PV external notification email failed for assignment %s to %s: %s",
                self.id, email_address, e,
            )

    def write(self, vals):
        res = super().write(vals)
        if 'frequency' in vals or 'weekday' in vals or 'interval' in vals or 'once_date' in vals or 'until_date' in vals:
            today = fields.Date.context_today(self)
            for rec in self:
                computed_next_run = _calc_initial_next_run(
                    rec.frequency, rec.weekday, today, once_date=rec.once_date)
                if rec.until_date and computed_next_run >= rec.until_date:
                    rec.write({'active': False, 'next_run': False})
                else:
                    rec.next_run = computed_next_run
        return res

    def _compute_next_run_from(self, start):
        """Advance next_run after a run has fired (start = the date that just fired)."""
        self.ensure_one()
        iv = max(1, self.interval or 1)
        if self.frequency == 'daily':
            return start + timedelta(days=iv)
        if self.frequency == 'weekly':
            return start + timedelta(days=7 * iv)
        if self.frequency == 'monthly':
            target = int(self.weekday or 0)
            m = start.month + iv
            y = start.year + (m - 1) // 12
            m = ((m - 1) % 12) + 1
            return _first_weekday_on_or_after(date(y, m, 1), target)
        return start

    def action_plan_next(self):
        self.ensure_one()
        if self.frequency == 'once':
            self.active = False
            self.next_run = False
            return
        base = self.next_run or fields.Date.context_today(self)
        new_next_run = self._compute_next_run_from(base)
        if self.until_date and new_next_run >= self.until_date:
            self.write({'active': False, 'next_run': False})
            return
        self.next_run = new_next_run

    @api.constrains('until_date', 'next_run')
    def _check_until_date(self):
        today = fields.Date.today()
        for rec in self:
            if not rec.active:
                continue
            if rec.until_date and rec.until_date < today:
                raise ValidationError(_("The 'Active until' date must be today or in the future."))

    @api.model
    def cron_notify_assignments(self):
        today = fields.Date.context_today(self)
        assignments = self.search([('active', '=', True), ('next_run', '<=', today)])
        for ass in assignments:
            ass._notify_if_due()
