# Spark UI audit

The public site and staff views keep their existing routes, wording, database, permissions and business rules. The core illustration, feedback demo, editor tracking, product gallery, motion preferences and white/black theme switch remain in place.

## Shared components

- `static/tokens.css:15` — Moved the palette, fonts, type scale, spacing, control size, corner radii, and focus colors into a common source. Bricolage Grotesque carries the headings and Atkinson the reading text.
- `static/controls.css:2` — Replaced conflicting button rules with a filled primary action, outlined secondary action, underlined tertiary action and a danger variant. Disabled, pressed, hover, active, focus and pending states share one sizing contract.
- `static/controls.css:68` — The pending indicator overlays the existing label so the button and its neighbors stay in place.
- `static/controls.css:88` — WebKit’s native select height could fall below 44px. Single-choice menus now have an explicit height and retain native keyboard behavior.
- `static/spark.css:81` — Constrained the account menu to the visible viewport. The last menu item remains accessible above the mobile navigation.
- `static/spark.css:167` — Enlarged the account-deletion confirmation label and kept it aligned with its checkbox.
- `static/studio.js:79` — Focus the first invalid input, retain named submit button values, block duplicate submissions while pending and warn before leaving edited drafts.
- `static/motion.js:66` — Kept the illustrated introductions, section reveals and editor tracking. Removed repeated motion from field labels, hints and destructive controls.

## Page findings

- `static/layout.css:45` — Replaced repeated boxes around content tabs with a shared baseline and an active indicator. Three-item mobile groups now share one row.
- `static/layout.css:53` — Standardized disclosure height, filter columns and action alignment. The collection picker remains distinct from the query controls.
- `static/layout.css:153` — Kept compact screens on stacked controls, intermediate screens on a three-column grid, and wide screens on a single filter row.
- `products/static/products/products.css:75` — Reduced visual emphasis on non-interactive status labels. Product requests, metadata and actions have separate alignment.
- `templates/products/detail.html:52` — Reserved cover and gallery space while images load. The enlarged view preserves the original aspect ratio.
- `templates/products/edit.html:59` — Added confirmation before permanently removing an uploaded image.
- `templates/validation/feedback_form.html:31` — Exposed descriptive rating endpoints to assistive technologies.
- `static/staff.css:17` — Corrected dark-mode title, history, delete and permission-picker contrast. Staff breadcrumbs are underlined.
- `static/staff.js:1` — Associated paired date and time captions with their inputs and put permission-filter names on the controls.

## Verification

The two Chrome passes covered 64 main states and 59 staff / shared states. Nine overlap. The combined set contains **114 distinct URLs and states**. These include signed-out and signed-in views, sample listings, validation steps, discussions, messaging, account settings, error templates, moderation and generated Django administration screens.

- Tested at 320, 375, 700, 701, 768, 1024, 1280, 1440 and 1920 CSS pixels. Chrome and WebKit passed the layout checks at all nine widths. The checks measure page overflow, clipped controls, header alignment, names for inputs and target sizes for application controls. Links inside running text retain normal line height.
- Ran axe-core 4.10.3 in Chrome on the rendered fixtures at 1280px in both themes. No violations remained in the automated WCAG 2.0/2.1 A and AA rules run.
- Keyboard checks covered the account menu, Escape, image viewer, filter disclosure, rating radios and validation focus. The suite also checks loading dimensions and duplicate submissions.
- Django passed 47 tests. Browser fixtures use a temporary database with sample users, content and placeholder media. The 403, 404 and 500 templates are rendered directly.
- Firefox failed to open its temporary profile and was not verified. Browser viewport simulation does not cover physical devices, all possible uploaded media, or a screen-reader review. Automated checks do not establish full accessibility conformance.

## Repeating the audit

In a development environment containing the project dependencies, Python Playwright and Chrome, run the following commands from the project root. No running server is required.

```sh
python manage.py test
python qa/browser_audit.py
SPARK_STAFF_QA=1 python qa/browser_audit.py
```

Use `SPARK_BROWSER=webkit` with a compatible Playwright WebKit installation. Set `AXE_PATH` to a local copy of axe.min.js to enable accessibility scans. Set `SPARK_SCREENSHOTS` to an output directory for desktop and phone screenshots. These tools are development-only dependencies.
