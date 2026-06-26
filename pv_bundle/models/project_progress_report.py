from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from markupsafe import escape
from odoo.tools.misc import format_date


class ProjectProgressReport(models.Model):
    _name = 'project.progress.report'
    _description = 'Progress Report'
    _order = 'report_date desc, id desc'

    name = fields.Char(string='Name', required=True)
    name_cell_html = fields.Html(string='Name Colored', compute='_compute_colored_cell_html', sanitize=False)
    project_id = fields.Many2one('project.project', string='Project', required=True, ondelete='cascade')
    project_cell_html = fields.Html(string='Project Colored', compute='_compute_colored_cell_html', sanitize=False)
    report_type_id = fields.Many2one('pv.report.type', string='Report type', required=True, ondelete='cascade')
    report_type_cell_html = fields.Html(
        string='Type Colored',
        compute='_compute_colored_cell_html',
        sanitize=False,
    )
    available_report_type_ids = fields.Many2many(
        'pv.report.type',
        compute='_compute_available_report_type_ids',
        string='Available Report Types',
    )
    author_id = fields.Many2one('res.users', string='Author', default=lambda self: self.env.user)
    author_cell_html = fields.Html(string='Author Colored', compute='_compute_colored_cell_html', sanitize=False)
    report_date = fields.Date(string='Report Date', required=True, default=fields.Date.context_today)
    report_date_cell_html = fields.Html(string='Date Colored', compute='_compute_colored_cell_html', sanitize=False)
    progress_percent = fields.Float(string='Progress (%)')
    blockers = fields.Text(string='Blockers')
    next_steps = fields.Text(string='Next Steps')

    @api.depends('project_id')
    def _compute_available_report_type_ids(self):
        all_types = self.env['pv.report.type'].search([])
        for report in self:
            project_types = self.env['pv.report.type']
            if report.project_id and 'pv_assignment_ids' in report.project_id._fields:
                project_types = report.project_id.pv_assignment_ids.mapped('modele_id.report_type_id')
            report.available_report_type_ids = project_types or all_types

    @api.depends(
        'name',
        'project_id',
        'project_id.display_name',
        'report_type_id',
        'report_type_id.name',
        'report_type_id.color',
        'author_id',
        'author_id.name',
        'report_date',
    )
    def _compute_colored_cell_html(self):
        for report in self:
            color_index = int(report.report_type_id.color or 0)

            def _cell(value):
                return (
                    '<span class="o_tag o_tag_color_%(color)s" '
                    'style="display:block; width:100%%; text-align:left; padding:4px 8px; border-radius:4px;">'
                    '%(value)s'
                    '</span>'
                ) % {
                    'color': color_index,
                    'value': escape(value or ''),
                }

            report.name_cell_html = _cell(report.name)
            report.project_cell_html = _cell(report.project_id.display_name)
            report.report_type_cell_html = _cell(report.report_type_id.name)
            report.author_cell_html = _cell(report.author_id.name)
            report.report_date_cell_html = _cell(format_date(self.env, report.report_date) if report.report_date else '')

    @api.onchange('project_id')
    def _onchange_project_id(self):
        if self.report_type_id and self.report_type_id not in self.available_report_type_ids:
            self.report_type_id = False

    @api.constrains('report_type_id')
    def _check_report_type_id_required(self):
        for report in self:
            if not report.report_type_id:
                raise ValidationError(_('Please select a report type before saving.'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('report_type_id'):
                raise ValidationError(_('Please select a report type before saving.'))
        return super().create(vals_list)

    def write(self, vals):
        if 'report_type_id' in vals and not vals.get('report_type_id'):
            raise ValidationError(_('Please select a report type before saving.'))
        res = super().write(vals)
        for report in self:
            if not report.report_type_id:
                raise ValidationError(_('Please select a report type before saving.'))
        return res
