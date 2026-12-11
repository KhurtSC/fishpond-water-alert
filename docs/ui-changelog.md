# UI changelog

What was done for each numbered item of the UI improvement request.
Screenshots: [before](screenshots/before) and [after](screenshots/after), at
1536×730 and 390 px wide.

## Second version: visual redesign
- **Look.** Own typeface (Figtree, stored in `static/fonts`), calmer pond colours, quieter tables, and icons on the actions.
- **Dashboard.** A map of all ponds by location, coloured by their worst open alert. Selecting a pond shows its trends.
- **Charts.** Drawn in the browser with the safe range shaded and exact values on hover. The Matplotlib images are still used when JavaScript is off.
- **Login and error pages.** A designed login page. Errors such as "Page not found" are now a normal page instead of plain text.
- **Footer.** "CS-09" and "made-up data only" were removed.

## Global
1. **Current page in the menu.** White text with an underline. It also marks the parent page, so *Edit pond* marks *Ponds*.
2. **Page width.** `scrollbar-gutter: stable` and one fixed content width. All eight pages now start at the same position.
3. **Labels.** Every filter label is centred beside its own input.
4. **Delete.** Red link, and a styled dialog that starts on *Cancel*. Without JavaScript the old confirm page still opens.
5. **Long tables.** Sticky header, zebra rows and 20 rows per page. Readings are sorted and paged by the server; Ponds and Users have search and sorting in the browser. The header is sticky on wide screens only, because narrow tables scroll sideways.
6. **pH.** Written as "pH" on every page, in new alerts, in the report CSV and in form errors. Alerts already saved as "Low ph" are corrected when shown on a page; the database and the API still return the old text for them.
7. **Logo and favicon.** A water drop with a fish, `static/img/logo.svg`.
8. **Phones.** The menu closes behind a button and each table row becomes a card. Tablets scroll wide tables sideways.

## Dashboard
9. **Key numbers.** Open alerts, ponds in alarm, ponds OK and last reading. A pond is "in alarm" while it has an open alert.
10. **Severity.** Oxygen is critical (red); the other measures are warnings (amber). Each has an icon, a word, the value, the limit and a bar.
11. **Weather.** One compact line with icons, the date and the place.
12. **Trends.** Choosing a pond updates the charts without reloading. Limits are labelled dashed lines, and values outside them are red diamonds.

## Alerts
13. **Tabs and groups.** Counts on both tabs. Alerts are grouped by pond, critical ponds first, with a coloured stripe.
14. **Resolve all and filters.** *Resolve all* appears when a pond has more than one open alert. It only resolves alerts the page was showing: newer ones stay open, and a measure filter is respected. Filters for pond and measure.

## Readings
15. **Marked values.** Red or amber with an icon; the limit is shown on hover or keyboard focus. Marks come from the saved alerts, so they agree with the alert count even after a limit changes.
16. **Numbers.** pH has two decimals, everything else one. The CSV keeps the exact values.
17. **Filters.** They apply on change. Added *From* and *To* dates.

## Ponds
18. **Status and latest reading** for each pond, and a second view with cards grouped by location.

## Limits
19. **Range bar** for each measure. "No limit" is a muted dash. The note is a callout with an icon.

## Users
20. **Role badge.** Add, Edit and Delete are only drawn for users who may manage users. Your own account has no Delete link. **Open question:** the app has only two roles, and operators are allowed to manage users by design (`models/user.py`). This was not changed; an admin role would need a change to the database and the API.

## Report
21. **One date format.** The field is typed as `YYYY-MM-DD`, with a button for the calendar. A native date field always follows the language of the computer.
22. **Empty state**, *Today* and *Yesterday* buttons, a secondary *Download CSV*, an icon for *Print*, and a light print version without the menu.

## Pipeline
23. **Stages** with status, records in and out, run time, rejected rows, the last ten runs, *Run now* and an empty state. It shows the six real stages of `run_pipeline()`. "Check limits" and "Create alerts" are one stage in the code, so they share a box.

## Changes outside the templates
- `display.py` (new): how values and alerts are written.
- `pages.py`: filters, sorting, paging, `POST /ponds/<id>/resolve-alerts` and `POST /pipeline/run`.
- `pipeline/run.py`: saves the run time of each stage. Older runs show "not timed".
- `pipeline/process.py`: new alerts say "pH".
- `GET /charts/<pond>.json` (new): the numbers for the trend charts.
- `errors.py`: errors are shown as a page. The API still answers with JSON.
- `charts.py`: dark and light colours. `services/weather.py`: returns the date and place.
- `static/style.css` moved to `static/css/style.css`.
