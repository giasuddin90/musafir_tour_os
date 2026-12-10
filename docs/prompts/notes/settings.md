# Settings pages: UI polish notes

Every module's settings tables share one shell. Read this before polishing a settings page in any module.
Pilot: Company branches list + company profile (Core/Audit/Company run). Earlier rules: `finance.md`.

## Shell (don't fork it)

- Lists: `SettingsListView` → `includes/settings_list.html`. Forms: `SettingsCreateView` /
  `SettingsUpdateView` (or a singleton view passing the same context) → `includes/settings_form.html`.
- Customise through view attributes and partials only; never copy or `{% extends %}` the shell.
  List: `intro`, `create_label` ("Add branch", not "Add"), `empty_text` (says what to add first),
  `empty_icon`, `search_label` + `search_fields`, `rows_template`. Form: `fields_template`,
  `help_template`, `submit_label`.
- Partials live in `templates/<app>/settings/_<thing>_rows.html` / `_fields.html` / `_help.html`.

## List rows (`rows_template`: thead + tbody, loops `rows`, object is `row.obj`, link is `row.url`)

- First cell `mf-settings-list__main`: `mf-settings-list__name` with an icon tile
  (`mf-settings-list__icon`, one Bootstrap icon for the concept) + the name as
  `mf-settings-list__link stretched-link` + a muted second line `mf-cell__sub` (address, kind, body
  preview; `truncatechars` with the full text in `title`).
- Codes and ids in `<span class="mono">`; missing values `mf-settings-list__none` "—"; a full-width
  cell on phones gets `mf-settings-list__wide`; status last via `includes/active_badge.html` in
  `mf-settings-list__status`. Every non-main cell has `data-label` (phone cards).

## Forms (`fields_template`)

- One card, no cards inside it. Split into titled sections: `<section class="mf-settings-sec"
  aria-labelledby>` + `<h2 class="mf-settings-sec__title">` (16px, 600). Most-used section first.
- Short fields side by side: `mf-settings-form__pair` (2 up, `--narrow-end` for a small number),
  `mf-settings-form__trio` (3 up from 576px). Phone: everything stacks.
- Fix model-derived labels in the form's `Meta.labels` ("IATA code", "VAT rate (%)"): name the unit.
- Uploads: never render `ClearableFileInput` (it links to MEDIA_URL). Draw the input by hand with the
  same names (`<field>`, `<field>-clear`) and preview through the file's view; see
  `company/settings/_profile_fields.html` (`mf-logo-field`, `mf-logo-preview`).
- Help panel (`help_template`): short `mf-settings-help` card, placeholders/codes in `<code>`.
- Create + update share one plain `_<Thing>Form` class (model, form_class, fields/help templates,
  list_url_name) mixed in first; each view adds only permission, title and `submit_label`.
- Multiple choice: `includes/check_group.html` (`mf-checks`, 44px rows; `layout="days"` for weekdays).
  The widget needs `attrs={"class": "form-check-input"}`.
- Model help texts are often untranslated: override them in the form's `Meta.help_texts`.
- Every settings list and form now has its own rows/fields/help partials (Dec 2026).

## Shared-template rule

- A change to `settings_list.html` / `settings_form.html` affects ~25 pages in 9 apps: keep every
  context variable and hook, then ask for `responsive-checker-full` on settings pages.
