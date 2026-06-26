# PV Bundle — Odoo 16

A custom Odoo 16 module for managing **dynamic PV records** (procès-verbaux /
structured forms), project meetings, progress reports, and recurring PV
scheduling — built on top of the Project app.

## What it does

- **Dynamic PV templates** — define reusable form templates with custom fields
  (text, number, date, selection lists, and complex multi-row groups) and mark
  which fields are required.
- **PV instances** — create records from a template; the form adapts to the chosen
  template and validates that all required fields are filled before moving from
  **draft → validated**.
- **Validation workflows** — configurable multi-step validation with report types.
- **Project integration** — project meetings, meeting actions, and progress reports
  tied to projects.
- **Scheduling** — assign a template to a user with a cadence (daily / weekly /
  monthly); a nightly cron generates the next PV instance and an activity reminder.

## Module contents

| Folder | Purpose |
|--------|---------|
| `models/` | PV templates, instances, fields, validation workflow, project meeting & progress report models |
| `views/` | Form / list / kanban views for PVs, templates, workflows and project screens |
| `wizards/` | Inline edit wizards for complex (multi-row) field values |
| `reports/` | QWeb PDF report for PV records |
| `security/` | Access rights and record rules |
| `data/` | Scheduled action (cron) for PV generation |
| `i18n/` | French translations |
| `migrations/` | Version upgrade scripts |

## Installation

1. Copy the [`pv_bundle`](pv_bundle) folder into your Odoo `addons` directory.
2. Update the apps list and install **PV Bundle**
   (depends on `base`, `project`, `mail`, `hr`).
3. Open the app, define a PV template, then create PV instances or schedule them
   per project and user.

---

**Tech:** Odoo 16 · Python · QWeb · XML · SCSS
**Author:** Adem Omri
