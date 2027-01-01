from odoo import fields, models


class ProjectProject(models.Model):
    _inherit = 'project.project'

    drvo_code = fields.Char(string='Project code', index=True, copy=False)

    _drvo_code_company_uniq = models.Constraint(
        'unique (drvo_code, company_id)',
        'The project code must be unique per company.',
    )
