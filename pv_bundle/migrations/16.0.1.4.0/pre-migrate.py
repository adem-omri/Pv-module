"""Migrate validator_type from internal/external to creator/manager/other.

Existing values:
- 'other'    (label was "Internal", required a validator_user_id)  -> keep as 'other'
- 'external' (validator_email based)                               -> map to 'other'
                                                                      and try to
                                                                      resolve the
                                                                      user by
                                                                      email login.

The `validator_email` column on both the step and the line is dropped — the
new model resolves the user from the PV (creator / manager) or from the
explicit `validator_user_id`.
"""


def migrate(cr, version):
    # 1. Map old 'external' rows to 'other'. Try to resolve a user by login or
    #    work email so existing workflows stay functional.
    cr.execute("""
        UPDATE pv_validation_step s
           SET validator_user_id = u.id
          FROM res_users u
         WHERE s.validator_type = 'external'
           AND s.validator_user_id IS NULL
           AND s.validator_email IS NOT NULL
           AND lower(u.login) = lower(s.validator_email)
    """)
    cr.execute("UPDATE pv_validation_step SET validator_type='other' WHERE validator_type='external'")

    # 2. Drop the now-unused validator_email columns.
    cr.execute("ALTER TABLE pv_validation_step DROP COLUMN IF EXISTS validator_email")
    cr.execute("ALTER TABLE pv_pv_validation_line DROP COLUMN IF EXISTS validator_email")
