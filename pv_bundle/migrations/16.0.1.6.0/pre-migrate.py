def migrate(cr, version):
    # Change the FK on project_pv_assignment.modele_id from RESTRICT/SET NULL
    # to CASCADE so that deleting a pv.modele also deletes its assignments.
    cr.execute("""
        ALTER TABLE project_pv_assignment
        DROP CONSTRAINT IF EXISTS project_pv_assignment_modele_id_fkey;
    """)
    cr.execute("""
        ALTER TABLE project_pv_assignment
        ADD CONSTRAINT project_pv_assignment_modele_id_fkey
        FOREIGN KEY (modele_id)
        REFERENCES pv_modele(id)
        ON DELETE CASCADE;
    """)

    # Change the FK on project_progress_report.report_type_id from RESTRICT/SET NULL
    # to CASCADE so that deleting a pv.report.type also deletes its progress reports.
    cr.execute("""
        ALTER TABLE project_progress_report
        DROP CONSTRAINT IF EXISTS project_progress_report_report_type_id_fkey;
    """)
    cr.execute("""
        ALTER TABLE project_progress_report
        ADD CONSTRAINT project_progress_report_report_type_id_fkey
        FOREIGN KEY (report_type_id)
        REFERENCES pv_report_type(id)
        ON DELETE CASCADE;
    """)
