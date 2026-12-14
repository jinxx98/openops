# 0006 — Vanilla Framework, Recharts and Lucide for the UI

- **Status:** Accepted
- **Date:** 2026-12-10

## Context and problem

The dashboard needs a consistent, accessible component base (layout, navigation,
tables, forms, modals, notifications), time-series charts and an icon set, with
light and dark themes and its own visual identity, without a heavy dependency
stack.

## Considered options

1. Vanilla Framework (open-source CSS framework) customised with Sass.
2. A custom design system written from scratch.
3. A full component library (for example MUI, Mantine or shadcn/ui).

## Decision

**Vanilla Framework** as the design-system base, customised with Sass tokens for
colour, typography, spacing and both themes. It covers application layout,
navigation, tables, forms, modals, notifications, status labels, empty states
and tooltips, and is used in production by infrastructure tools such as LXD UI
and MAAS. Only the Sass modules in use are imported.

`@canonical/react-components` may be adopted component by component, only after
checking compatibility and real benefit. No other full UI library is added.

Vanilla has no time-series charts and no metric meters, so:

- **Recharts** draws the charts.
- **Lucide** provides the icons.
- Meters and summary tiles are small custom components.

## Consequences

**Positive**

- Most UI building blocks exist already, with accessibility as a stated goal.
- Visual identity stays under our control through Sass tokens.

**Negative**

- Open checks before frontend work: Vanilla's own icons (used inside some
  components) against Lucide, Vanilla's global styles against Recharts' SVG,
  dark-theme coverage, chart performance and CSS weight.
- Accessibility of charts needs extra work: keyboard support and a data-table
  alternative.
