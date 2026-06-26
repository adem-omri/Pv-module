import logging
from datetime import timedelta

from odoo import api, fields, models


_logger = logging.getLogger(__name__)


class PvPv(models.Model):
    _name = 'pv.pv'
    _inherit = ['pv.pv', 'mail.thread', 'mail.activity.mixin']

    responsible_id = fields.Many2one('res.users', string='Responsible')
    project_id = fields.Many2one('project.project', string='Project')
    assignment_id = fields.Many2one('project.pv.assignment', string='PV Schedule')
    distribution_sent = fields.Boolean(string='Distribution sent', default=False, copy=False)

    def _notify_partner(self, partner, subject, body_html):
        self.ensure_one()
        if not partner:
            return
        self.message_post(
            subject=subject,
            body=body_html,
            partner_ids=[partner.id],
            message_type='notification',
            subtype_xmlid='mail.mt_note',
        )

    def _notify_user(self, user, subject, body_html):
        if not user or not user.partner_id:
            return
        self._notify_partner(user.partner_id, subject, body_html)

    def _get_filler_user(self):
        self.ensure_one()
        return self.responsible_id or self.create_uid

    def _notify_validation_result(self, approved, step_name=None):
        for rec in self:
            filler = rec._get_filler_user()
            if not filler:
                continue
            if approved:
                subject = f"PV validé - {rec.name}"
                body_html = (
                    f"<p>Votre PV <strong>{rec.name}</strong> a été validé.</p>"
                )
            else:
                subject = f"PV refusé - {rec.name}"
                step_info = f" (étape : {step_name})" if step_name else ""
                body_html = (
                    f"<p>Votre PV <strong>{rec.name}</strong> a été refusé{step_info} et annulé.</p>"
                )
            rec._notify_user(filler, subject, body_html)

    def _notify_validation_outcome(self, pre_states=None):
        pre_states = pre_states or {}
        for rec in self:
            if pre_states.get(rec.id) != 'validated' and rec.state == 'validated':
                rec._notify_validation_result(approved=True)

    def _send_distribution_on_validation(self, pre_states=None, allow_already_validated=False):
        pre_states = pre_states or {}
        for rec in self:
            if rec.distribution_sent or rec.state != 'validated':
                continue
            if not allow_already_validated and pre_states.get(rec.id) != 'draft':
                continue
            try:
                assignments = rec.assignment_id
                if not assignments and rec.project_id:
                    assignments = self.env['project.pv.assignment'].search([
                        ('project_id', '=', rec.project_id.id),
                        ('modele_id', '=', rec.modele_id.id),
                    ])
                if not assignments:
                    _logger.warning(
                        "No assignment found for validated PV %s (project_id=%s, modele_id=%s)",
                        rec.id,
                        rec.project_id.id,
                        rec.modele_id.id,
                    )
                    continue

                matched = False
                mailed = False
                for assignment in assignments.filtered('recipient_ids'):
                    matched = True
                    if assignment._send_validated_pv_report(rec):
                        mailed = True

                if not matched:
                    _logger.warning(
                        "No recipients found for validated PV %s (project_id=%s, modele_id=%s)",
                        rec.id,
                        rec.project_id.id,
                        rec.modele_id.id,
                    )
                    continue

                if mailed:
                    rec.sudo().with_context(skip_distribution_hook=True).write({'distribution_sent': True})
            except Exception as e:
                _logger.warning("Validated PV distribution failed for PV %s: %s", rec.id, e)

    def write(self, vals):
        if self.env.context.get('skip_distribution_hook'):
            return super().write(vals)

        pre_states = {rec.id: rec.state for rec in self}
        result = super().write(vals)
        for rec in self:
            if pre_states.get(rec.id) == 'draft' and rec.state == 'in_validation':
                _logger.debug("PV %s entered in_validation state.", rec.id)
        self._send_distribution_on_validation(pre_states, allow_already_validated=True)
        return result

    def _recompute_state_if_needed(self):
        pre_states = {rec.id: rec.state for rec in self}
        result = super()._recompute_state_if_needed()
        self._send_distribution_on_validation(pre_states)
        self._notify_validation_outcome(pre_states)
        return result

    def _advance_validation(self):
        self.ensure_one()
        pre_states = {rec.id: rec.state for rec in self}
        result = super()._advance_validation()
        self._notify_validation_outcome(pre_states)
        return result

    def _refuse_validation(self, line):
        self.ensure_one()
        step_name = line.name if line else None
        self._notify_validation_result(approved=False, step_name=step_name)
        # Terminal state: keep the record (audit trail, chatter, validation lines
        # are all preserved). Use raw SQL because pv_pv.write() pops 'state' to
        # protect against direct writes, and _recompute_state_if_needed already
        # short-circuits on 'canceled' so the value will stick.
        self.env.cr.execute("UPDATE pv_pv SET state='canceled' WHERE id=%s", (self.id,))
        self.invalidate_recordset(['state'])
        return True


class PvValidationLineInherit(models.Model):
    _inherit = 'pv.pv.validation.line'

    def write(self, vals):
        becoming_active = (
            vals.get('status') == 'active'
            and any(r.status != 'active' for r in self)
        )
        result = super().write(vals)
        if becoming_active:
            for line in self.filtered(lambda l: l.status == 'active' and not l.notification_sent):
                line._send_validation_notification()
        return result

    def _validation_activity_type(self):
        return self.env.ref('mail.mail_activity_data_todo', raise_if_not_found=False)

    def _format_pv_date(self):
        self.ensure_one()
        if self.pv_id.date:
            return fields.Date.to_date(self.pv_id.date).strftime('%d/%m/%Y')
        return '—'

    def _build_validation_summary(self):
        self.ensure_one()
        pv = self.pv_id
        return (
            '<table style="border-collapse: collapse;" border="1" cellpadding="6">'
            f"<tr><td><strong>Rapport</strong></td><td>{pv.name or '—'}</td></tr>"
            f"<tr><td><strong>Projet</strong></td><td>{pv.project_id.name or '—'}</td></tr>"
            f"<tr><td><strong>Responsable</strong></td><td>{pv.responsible_id.name or '—'}</td></tr>"
            f"<tr><td><strong>Date</strong></td><td>{self._format_pv_date()}</td></tr>"
            f"<tr><td><strong>Étape courante</strong></td><td>{self.name or '—'}</td></tr>"
            '</table>'
        )

    def _send_validation_notification(self):
        self.ensure_one()
        validator = self.validator_user_id
        if not validator:
            _logger.warning(
                "Skipping validation notification for line %s: no validator user resolved.",
                self.id,
            )
            return
        pv = self.pv_id
        subject = f"Validation requise – {pv.name} – Étape : {self.name}"
        body_html = (
            f"<p>Bonjour {validator.name},</p>"
            "<p>Vous êtes invité(e) à valider le PV suivant :</p>"
            f"{self._build_validation_summary()}"
            "<p>Merci de vous connecter à l'application pour approuver ou refuser.</p>"
        )
        pv._notify_user(validator, subject, body_html)
        self._schedule_validation_activity(validator)
        self.write({'notification_sent': True})

    def _schedule_validation_activity(self, validator):
        """Create a mail.activity on the PV for the assigned validator."""
        self.ensure_one()
        if self.activity_id:
            return
        activity_type = self._validation_activity_type()
        if not activity_type or not validator:
            return
        pv = self.pv_id
        summary = f"Valider le PV – Étape : {self.name}"
        note = (
            f"<p>Veuillez valider le PV <strong>{pv.name}</strong>.</p>"
            f"{self._build_validation_summary()}"
        )
        activity = self.env['mail.activity'].create({
            'res_model_id': self.env['ir.model']._get('pv.pv').id,
            'res_id': pv.id,
            'activity_type_id': activity_type.id,
            'summary': summary,
            'note': note,
            'user_id': validator.id,
            'date_deadline': fields.Date.today(),
        })
        self.activity_id = activity.id

    @api.model
    def cron_send_validation_reminders(self):
        today = fields.Date.today()
        yesterday = today - timedelta(days=1)
        stale_lines = self.search([
            ('status', '=', 'active'),
            ('activated_date', '<=', fields.Date.to_string(yesterday)),
            ('validator_user_id', '!=', False),
        ])
        for line in stale_lines:
            if line.last_reminder_date and line.last_reminder_date >= today:
                continue
            line._send_validation_reminder()

    def _send_validation_reminder(self):
        self.ensure_one()
        validator = self.validator_user_id
        if not validator:
            return
        try:
            activated = (
                fields.Date.to_date(self.activated_date).strftime('%d/%m/%Y')
                if self.activated_date else '—'
            )
            subject = f"Rappel – Validation en attente – {self.pv_id.name} – Étape : {self.name}"
            body_html = (
                f"<p>Bonjour {validator.name},</p>"
                f"<p>Le PV ci-dessous est en attente de votre validation depuis le {activated}.</p>"
                f"{self._build_validation_summary()}"
                "<p>Merci de vous connecter à l'application pour approuver ou refuser.</p>"
            )
            self.pv_id._notify_user(validator, subject, body_html)
            self.write({'last_reminder_date': fields.Date.today()})
        except Exception as e:
            _logger.error("Validation reminder failed for line %s: %s", self.id, e)


class ProjectProject(models.Model):
    _inherit = 'project.project'

    pv_assignment_ids = fields.One2many('project.pv.assignment', 'project_id', string='PV Schedules', copy=True)
    pv_assignment_count = fields.Integer(string='PV Schedules', compute='_compute_pv_assignment_count')

    def _compute_pv_assignment_count(self):
        for rec in self:
            rec.pv_assignment_count = len(rec.pv_assignment_ids)

    def action_open_pv_assignments(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'PV Schedules',
            'res_model': 'project.pv.assignment',
            'view_mode': 'tree,form',
            'domain': [('project_id', '=', self.id)],
            'context': {'default_project_id': self.id},
        }
