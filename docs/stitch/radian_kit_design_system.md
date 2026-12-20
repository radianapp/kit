---
name: "radian-kit — Dasa UI v3"
description: "Calm, tactile light-mode developer workspace inspired by Material 3 Expressive and Dasa UI v3 for assembling Django projects visually."
---

## Overview

radian-kit is a local-first desktop developer tool that turns project assembly into a calm, tactile, and immediately understandable visual experience. Designed for solo developers and small teams, it hides lockfiles, checksums, and dependency graphs behind clear human-friendly labels while keeping technical details one click away.

The aesthetic pairs **Soft Ice** (`#F8FAFE`) canvas surfaces with crisp pure white (`#FFFFFF`) elevated panels, subtle `1px` cool gray borders (`#E2E8F0`), and **Navy Ink** (`#00092C`) typography. **Dasa Blue** (`#086AD8`) anchors active states, selection rings, and links, while **Dasa Orange** (`#C94300`) is reserved exclusively for primary call-to-action buttons.

## Colors

- **Soft Ice & Pure White:** Create clear spatial separation between the assembly canvas, left navigation rail, catalog panel, and contextual inspector without heavy drop shadows.
- **Dasa Blue (`#086AD8`):** Signals active navigation, selected cards, focus rings, and interactive links.
- **Dasa Orange (`#C94300`):** Reserved strictly for primary CTA buttons (`Pratinjau & Terapkan`, `Terapkan Sekarang`, and top-level page actions).
- **Semantic Emerald (`#10B981`):** Indicates compatible ("Cocok") component status and 2-way `kit.yaml` sync health.

```yaml
colors:
  soft-ice: "#F8FAFE"
  pure-white: "#FFFFFF"
  cool-border: "#E2E8F0"
  navy-ink: "#00092C"
  muted-ink: "#414753"
  subtle-ink: "#595E6B"
  surface-subtle: "#EFF1F5"
  dasa-blue: "#086AD8"
  on-dasa-blue: "#FFFFFF"
  dasa-blue-container: "#EDF0FF"
  on-dasa-blue-container: "#001A40"
  dasa-orange: "#C94300"
  on-dasa-orange: "#FFFFFF"
  emerald: "#10B981"
  emerald-container: "#ECFDF5"
  on-emerald-container: "#065F46"
  amber-container: "#FEF3C7"
  on-amber-container: "#78350F"
  error: "#DC2626"
  on-error: "#FFFFFF"
  error-container: "#FEE2E2"
  on-error-container: "#7F1D1D"
  dark-canvas: "#05081C"
  dark-surface: "#0E1530"
  dark-surface-subtle: "#161F42"
  dark-border: "#1E293B"
  dark-ink: "#F1F5F9"
  dark-muted-ink: "#CBD5E1"
  dark-subtle-ink: "#94A3B8"
  dark-blue-container: "#10284E"
  on-dark-blue-container: "#93C5FD"
  dark-emerald-container: "#064E3B"
  on-dark-emerald-container: "#6EE7B7"
  dark-amber-container: "#451A03"
  on-dark-amber-container: "#FCD34D"
  dark-error-container: "#450A0A"
  on-dark-error: "#FCA5A5"
```

## Typography

Headings and section titles use **Plus Jakarta Sans** (Bold 700) for clean geometric authority. Body labels, descriptions, and form controls use **Inter** (Regular 400 / Medium 500) for effortless legibility. **JetBrains Mono** (SemiBold 600) is used strictly for small technical tags such as `kit.yaml` and `DESIGN.md`.

```yaml
typography:
  headline-lg:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 24px
    fontWeight: 700
    lineHeight: 32px
    letterSpacing: -0.3px
  headline-md:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 18px
    fontWeight: 700
    lineHeight: 26px
    letterSpacing: -0.2px
  title-md:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 15px
    fontWeight: 700
    lineHeight: 22px
    letterSpacing: -0.1px
  title-sm:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 13px
    fontWeight: 700
    lineHeight: 18px
    letterSpacing: 0px
  body-md:
    fontFamily: "Inter"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 20px
    letterSpacing: 0px
  body-sm:
    fontFamily: "Inter"
    fontSize: 12px
    fontWeight: 400
    lineHeight: 18px
    letterSpacing: 0.1px
  label-lg:
    fontFamily: "Inter"
    fontSize: 14px
    fontWeight: 500
    lineHeight: 20px
    letterSpacing: 0px
  label-md:
    fontFamily: "Inter"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 16px
    letterSpacing: 0.1px
  label-sm:
    fontFamily: "Inter"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 14px
    letterSpacing: 0.2px
  mono-sm:
    fontFamily: "JetBrains Mono"
    fontSize: 12px
    fontWeight: 600
    lineHeight: 16px
    letterSpacing: 0px
```

## Layout & Spacing

Designed for a **1440×900 desktop application window** using a 4-region workspace:
1. **Slim Left Navigation Rail** (`200px` fixed)
2. **Left Catalog Panel** (`280px` fixed)
3. **Center Assembly Canvas** (fluid width, centered content flow)
4. **Right Card Inspector** (`320px` fixed)
5. **Sticky Bottom Action Bar** (`64px` height, spanning the workspace)

All spacing follows a strict **8px rhythm** with `4px` half-steps for micro-adjustments and generous breathing room inside cards.

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 16px
  gutter-lg: 24px
  gutter-xl: 32px
  section: 24px
  page-margin: 24px
```

## Elevation & Depth

Panels and cards rely on **tonal surface separation** (`#F8FAFE` Soft Ice canvas vs `#FFFFFF` Pure White panels) and crisp `1px` cool gray borders (`#E2E8F0`) instead of heavy drop shadows. Active selection uses a `2px` Dasa Blue (`#086AD8`) ring with a soft tinted surface (`#EDF0FF`).

## Shapes

Tactile cards use a soft `16px` border radius (`rounded-lg`), drop zones and inner containers use `12px` (`rounded-md`), inputs and compact previews use `8px` (`rounded-sm`), and filter chips, status badges, and buttons use pill shapes (`9999px`, `rounded-full`).

```yaml
rounded:
  sm: 8px
  DEFAULT: 12px
  md: 12px
  lg: 16px
  full: 9999px
```

## Motion & Micro-interaction

Interactions are crisp and immediate. Hover and selection states resolve within `120ms`, while panel transitions decelerate smoothly over `200ms`.

```yaml
motion:
  state-change:
    duration: 120ms
    delay: 0ms
    timingFunction: ease-out
  surface-enter:
    duration: 200ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
  surface-exit:
    duration: 150ms
    delay: 0ms
    timingFunction: cubic-bezier(0.3, 0, 1, 1)
```

## Voice & Content Strategy

- **Language:** Strictly **Bahasa Indonesia** for all UI labels, headings, tabs, placeholders, badges, and buttons. Technical identifiers (`django-web`, `dasa-ui-base`, `kit.yaml`, `DESIGN.md`) remain as-is.
- **Tone:** Calm, clear, and human-friendly—explaining what a component does in plain language ("Pondasi antarmuka dan utilitas CSS") rather than exposing raw dependency jargon.
- **Action Labels:** Clear verb phrases ("Gunakan Preset", "Periksa Proyek", "Pratinjau & Terapkan").

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Chip** → `@components/chip.html` — `chip-action`, `chip-input`, `chip-with-icon`
- **Input Field** → `@components/input-field.html` — `input-field-text`, `input-field-icon`
- **Toggle** → `@components/toggle.html` — `toggle-standard`, `toggle-label`, `toggle-description`
