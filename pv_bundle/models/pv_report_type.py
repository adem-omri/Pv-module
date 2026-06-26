from odoo import _, fields, models


class PvReportType(models.Model):
    _name = 'pv.report.type'
    _description = 'Report Type'
    _order = 'name'
    _sql_constraints = [
        ('pv_report_type_name_uniq', 'unique(name)', _("Report type must be unique.")),
    ]

    name = fields.Char(string='Name', required=True)
    color = fields.Integer(string='Color', default=0)

    def name_get(self):
        return [(record.id, ' '.join((record.name or '').split())) for record in self]
