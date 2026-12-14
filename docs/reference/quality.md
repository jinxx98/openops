# Quality: accessibility and performance

The dashboard targets **WCAG 2.2 level AA**. This page says how each part of that
target is checked, which checks are automated, which were done by hand and when, and
what has not been tested yet.

Three kinds of evidence appear below:

- **Automated**: runs on every change in CI (`make check`, and the Playwright tests
  in the `demo-smoke` job against the real demo).
- **Manual**: done by hand once, on the date given; it is repeated before a release,
  not on every change.
- **Not yet run**: described here so anyone can run it; no result is claimed.

## Automated checks

| What | How | Where |
|---|---|---|
| No serious or critical axe violations (WCAG 2.0, 2.1 and 2.2 A/AA rules, plus best practices) on every screen: sign-in (also with an error), overview, server list, server detail (each tab, chart data tables), alerts (open, resolved, rule dialog, rule form with errors), event log with filters, and an offline server with its unverified alerts | axe-core in Chromium, in light and dark theme, at 1440 × 900 and 360 × 740 px. Unlike a simulated DOM, the browser computes text colour contrast (1.4.3) | `frontend/e2e/a11y.spec.ts` |
| Target size of at least 24 × 24 px (2.5.8) | axe's WCAG 2.2 rule, same runs | `frontend/e2e/a11y.spec.ts` |
| Non-text contrast of form fields (1.4.11): input and select borders reach 3:1 against their surface, in both themes | Playwright reads the computed colours (axe has no rule for non-text contrast) | `frontend/e2e/a11y.spec.ts` |
| Reflow (1.4.10): no page scrolls sideways at 320 px wide, the width of 1280 px at 400 % zoom | Playwright measures each page | `frontend/e2e/a11y.spec.ts` |
| Keyboard (2.1.1, 2.4.3, 2.4.7): sign-in, the skip link, opening a server, tabs with arrow keys and Home/End, time range, chart data tables, alert tabs and filters, the rule dialog (create, edit, delete; Tab never reaches the page behind it; Escape closes it and focus returns to the button that opened it), event filters, theme and sign-out, with a visible focus indicator on each control the journey uses | Keyboard only after each page loads | `frontend/e2e/keyboard.spec.ts` |
| Names, roles, states, live regions and empty, loading and error states of each view | Testing Library queries by role and name, plus axe in a simulated DOM | `frontend/src/**/*.test.tsx` |
| Screen reader announcements happen on real changes of state only (a new alert once; a server going offline once; never on the 15-second refresh) | Tests that refresh the data several times and count announcements | `frontend/src/features/alerts/notices.test.tsx`, `views.test.tsx`; `frontend/e2e/dashboard.spec.ts` with a real outage |

## Manual checks (2026-12-13)

Done in Chromium against the demo, with screenshots of every screen.

| Criterion | Result |
|---|---|
| 1.4.12 Text spacing (line height 1.5, letter spacing 0.12 em, word spacing 0.16 em, paragraph spacing 2 em) | No text clipped or overlapping on any screen or in the rule dialog. |
| 1.4.4 Resize text, 1.4.10 Reflow | Checked at 320 px (also automated): navigation, tables and charts stay within the page; wide tables scroll inside their own region, which is reachable by keyboard. |
| 1.4.11 Non-text contrast | Measured in the browser in both themes: focus ring 6.3:1 (light) and 6.9:1 (dark) against dialogs and panels; chart lines 4.3–6.3:1; meter bars 4.1–4.9:1 against their track; the selected tab's underline 6.3–6.9:1; checked checkboxes about 4.1:1. Form field borders measured 1.3:1 and were darkened to pass 3:1 (now automated). Panel borders are decorative and not required to meet 3:1. |
| 2.4.11 Focus not obscured | Nothing in the dashboard is fixed or sticky, so nothing can cover a focused control. |
| High-contrast (forced colours) mode, light and dark | Focus indicators, buttons, badges with their icons and text, selected tabs (bold) and the current page in the navigation remain distinguishable. Meters lost their bars and were fixed to use system colours. |
| 1.4.1 Use of colour | Status, severity and alert state always carry an icon and a word; links inside sentences are underlined. |

## Screen reader test with VoiceOver: not yet run

No screen reader test has been run yet. The checks above cover roles, names and live
regions, but not how a screen reader actually reads the dashboard. This list takes about
15 minutes in Safari on macOS (VoiceOver on and off: Cmd + F5; VO = Control + Option).

1. Open the sign-in page. VO + U, Headings: one level-1 heading. Submit a wrong password:
   the error is read once.
2. Sign in. VO + U, Landmarks: navigation and main are listed. Tab once: "Skip to
   content" is read; press it, and reading continues at the page title.
3. On the overview, move through the tiles: each is read with its label and value.
4. Open the server list and a server. In the tab list, VO + Right Arrow moves between
   tabs; each is read as "tab, selected" or "tab".
5. On a chart, press "Show as table": the button is read as pressed and the table is read
   with its column headers.
6. Open Alerts and "New rule": the dialog title is read; Tab stays inside the dialog;
   submit an empty name: the error summary is read once; Escape closes the dialog and
   focus is back on "New rule".
7. Leave the overview open and run `make scenario-service-down SERVER=web-01`: within a
   minute one announcement is read for the new alert, and nothing more on later
   refreshes. Run `make scenario-service-up SERVER=web-01` afterwards.
8. Open db-01 and run `make scenario-offline SERVER=db-01`: "db-01 stopped reporting" is
   read once, and not again while the page refreshes. Run `make scenario-online
   SERVER=db-01` afterwards.

When this test has been run, this section will give the date, the VoiceOver and Safari
versions and what was found.

## Beyond AA

- **Reduced motion:** when the operating system asks for less motion, transitions and
  animations are turned off (`frontend/e2e/a11y.spec.ts`). This is WCAG 2.3.3, level AAA,
  so it is an improvement beyond the target, not part of it.
- **High-contrast modes:** see the manual check above.

## Performance

### Bundle budget (automated)

Checked after every build by `npm run bundle:check` (part of `make check` and CI). Sizes
are gzip; fonts are excluded because they are cached and shown with `font-display: swap`.

| Part | Budget | Size on 2026-12-13 |
|---|---|---|
| Entry script (loaded on every page) | 125 kB | 107.9 kB |
| Largest lazy chunk (charts, loaded on the server detail) | 130 kB | 114.5 kB |
| All CSS | 15 kB | 10.7 kB |

### Measurements (manual)

Run with `npm run perf` against the demo. These numbers are not a CI gate, because
shared CI machines vary too much. Measured on 2026-12-13 on an Apple M1 with 8 GB of
memory, in Chromium, with the demo running locally and the browser cache warm.

| Measure | Target | Result |
|---|---|---|
| Overview Largest Contentful Paint | under 2.5 s | 80 ms |
| Overview Cumulative Layout Shift | under 0.1 | 0.001 |
| Server detail: switching to the 7-day range until the new CPU line is drawn (3 series, up to 300 points each) | under 500 ms | median 85 ms |
| Longest main-thread task during a 15 s refresh of the overview | under 200 ms | 65 ms |
| 7-day metrics API response with a full week of data (backend benchmark) | under 2 s | about 100 ms |

## Known limits

- The VoiceOver test above has not been run yet.
- The dashboard refreshes by polling every 15 seconds. An alert that opens and closes
  between two refreshes is not announced.
- An unknown address inside the dashboard shows an empty page rather than a "not found"
  message.
