import re

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class PvAssignmentRecipient(models.Model):
    _name = 'pv.assignment.recipient'
    _description = 'PV Assignment Distribution List Recipient'
    _order = 'recipient_type, id'

    assignment_id = fields.Many2one(
        'project.pv.assignment',
        string='Assignment',
        required=True,
        ondelete='cascade',
    )
    recipient_type = fields.Selection(
        [('internal', 'Internal'), ('external', 'External')],
        string='Type',
        required=True,
        default='internal',
    )
    user_id = fields.Many2one(
        'res.users',
        string='User',
        domain=[('share', '=', False)],
        help='Select an internal Odoo user.',
    )
    email = fields.Char(
        string='Email address',
        help='External email address for recipients not in Odoo.',
    )
    display_name_recipient = fields.Char(
        string='Recipient',
        compute='_compute_display_name_recipient',
        store=False,
    )

    _sql_constraints = [
        ('unique_internal', 'UNIQUE(assignment_id, user_id)', 'This user is already in the distribution list.'),
        ('unique_external', 'UNIQUE(assignment_id, email)', 'This email is already in the distribution list.'),
    ]

    @api.depends('recipient_type', 'user_id', 'user_id.name', 'email')
    def _compute_display_name_recipient(self):
        for rec in self:
            if rec.recipient_type == 'internal':
                rec.display_name_recipient = rec.user_id.name or ''
            else:
                rec.display_name_recipient = rec.email or ''

    @api.constrains('recipient_type', 'user_id', 'email')
    def _check_recipient(self):
        email_regex = r'^[^@\s]+@[^@\s]+\.[^@\s]+$'
        for rec in self:
            if rec.recipient_type == 'internal' and not rec.user_id:
                raise ValidationError(_("Please select a user for internal recipients."))
            if rec.recipient_type == 'external' and not rec.email:
                raise ValidationError(_("Please provide an email address for external recipients."))
            if rec.recipient_type == 'external' and rec.email and not re.match(email_regex, rec.email):
                raise ValidationError(_("The email address is not valid."))
