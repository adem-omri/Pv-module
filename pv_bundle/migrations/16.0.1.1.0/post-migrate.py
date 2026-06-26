def migrate(cr, version):
    cr.execute("UPDATE pv_modele_champ SET carry_over = FALSE WHERE carry_over IS NULL")
    cr.execute("UPDATE pv_pv_champ SET carry_over = FALSE WHERE carry_over IS NULL")
