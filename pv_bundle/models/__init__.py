from . import pv_report_type             # standalone master, no pv deps
from . import pv_validation_workflow     # standalone, no pv deps
from . import pv_validation_step         # depends on pv_validation_workflow
from . import pv_modele                  # depends on pv_report_type, pv_validation_workflow
from . import pv_modele_champ            # depends on pv_modele
from . import pv_modele_selection_option # depends on pv_modele_champ
from . import pv_modele_subfield         # depends on pv_modele_champ
from . import pv_pv                      # depends on pv_modele, pv_validation_*
from . import pv_pv_validation_line      # depends on pv_pv, pv_validation_step
from . import pv_pv_champ                # depends on pv_pv, pv_modele_champ
from . import pv_pv_champ_row            # depends on pv_pv_champ
from . import pv_pv_champ_row_value      # depends on pv_pv_champ_row
from . import pv_assignment_recipient    # depends on res.users (no pv model dep)
from . import pv_assignment              # depends on pv_modele, project.project
from . import pv_pv_inherit              # _inherit of pv.pv and pv.pv.validation.line,
                                         # adds mail/project/distribution fields
from . import project_project            # _inherit of project.project — merged from
                                         # project_project_inherit.py (pv_project_pv)
                                         # and project_project.py (project_meeting + project_progress)
from . import project_meeting            # depends on project.project
from . import project_meeting_action     # depends on project.meeting
from . import project_progress_report    # depends on project.project, pv_report_type
