# Broadcast Operations Console: Design System (`ass-desktop` & `ass-www`)

This document is the centralized visual and layout specification for **ASS (Advanced Streaming Software)** across both the native **desktop application** (`ass-desktop`) and the **project website** (`ass-www`). Keeping tokens, typography, and accessibility rules in one place prevents drift between the software and its showcase.

## Brand & Visual Direction

The **Broadcast Operations Console** design system targets mission-critical video streaming, hardware encoding, and live production. The interface prioritizes relentless utility, surgical precision, and low cognitive load under prolonged dark studio monitoring conditions.

- **Utilitarian minimalism**: high data density, crisp 1px structural borders, and zero decorative drop shadows.
- **Matte slate hierarchy**: deep, low-luminance slate surfaces preserve contrast for video previews and prevent eye fatigue.
- **Standardized signal hues**: indicator colors map directly to broadcast conventions (tally lights, audio peaks, pipeline health, network throughput warnings).

## Shared Color Tokens

Tokens match the canonical implementation in `ass-desktop/src/ui/theme.h`:

- **Canvas Base (`#12151A`)**: foundational backdrop, recessed wells, meter channels, and outer frame edges.
- **Docked Panel Surface (`#191D24`)**: primary level for panels (Scenes, Sources, Audio Mixer, Stream Preview frame) and website content cards.
- **Widget & Input Surface (`#222832`)**: interactive controls, buttons, sliders, embedded data tables, and nested containers.
- **Subtle Surface Highlight (`#2C3441`)**: hover states, active tab titles, and highlighted rows.
- **Structural Border (`#2E3643`)**: 1px delineator for panels, splitters, tab rows, cards, and meter wells.
- **Active Focus & Tool Selection (`#38BDF8`)**: broadcast cyan for active tool toggles, focused inputs, scrub heads, selected scene markers, and primary web CTAs.
- **Tally & Broadcast Alerts (`#EF4444`)**: broadcast red reserved for destructive actions, active output (LIVE / REC tally), dropped frames, 0 dBFS clip latch, and critical bottlenecks.
- **Audio & Pipeline Health (`#22C55E`)**: emerald green for nominal telemetry, healthy bitrate stability, and safe audio operating bands (`-inf` to `-12 dB`).
- **System Caution (`#F59E0B`)**: amber for audio headroom warnings (`-12` to `-3 dB`), work-in-progress callouts, and recoverable network degradation.
- **Text & Telemetry**: primary labels in `#F1F5F9`, muted secondary labels in `#94A3B8`, and disabled telemetry in `#475569`.

## Typography & Iconography

Typography is tuned for instant readability at high operational density across both desktop and web:

- **Plus Jakarta Sans** (`Regular`, `SemiBold`): governs primary UI and web copy, panel headers, action buttons, context menus, and modal text. Panel headers and section labels may use uppercase tracking (`letter-spacing: 0.05em`).
- **JetBrains Mono**: governs all technical readouts, timecodes (`HH:MM:SS:FF`), bitrates (`kbps`/`Mbps`), decibel markers (`-inf` to `0 dB`), hardware telemetry, and code/log streams, with tabular numerals enabled globally to prevent layout jitter.
- **Lucide Icons**: vector/icon-font glyphs used consistently for compact toolbars, status indicators, and visibility/lock toggles.

## Accessibility & Color-Blindness Support

Never rely on green/amber/red hue alone to communicate operational state:

- **Redundant status cues**: traffic-light health indicators (`REQ-FUNC-039`), stream/record states, and critical alerts must pair color with distinct shape, text label, or Lucide icon.
- **Optional icon overlay toggle**: provide a user-facing accessibility preference (toggleable in Setup) that systematically doubles green/amber/red status badges and telemetry chips with explicit Lucide status icons (for example checkmark, warning triangle, alert octagon).
- **Readable contrast**: preserve high foreground-to-surface contrast on `#F1F5F9` labels and never convey 0 dBFS audio clipping solely through subtle hue shifts (use persistent clip latches and explicit dB/icon cues).

## Shapes, Elevation & Spacing

- **Zero drop shadows**: visual hierarchy comes strictly from surface value tiers (`#12151A` -> `#191D24` -> `#222832` -> `#2C3441`) and crisp 1px `#2E3643` borders.
- **4px industrial radius**: buttons, inputs, popups, and web cards use a `4px` (`0.25rem`) corner radius; fader thumbs and meter bars use `2px` or squared corners for exact tick alignment; flush docked panels drop outer corner rounding along shared splitter edges.
- **4px baseline grid**: internal spacing uses tight `4px` increments (`4px` / `6px` / `8px` / `10px`) to maximize visible layers, mixer strips, and telemetry without scrolling.

## Desktop Application (`ass-desktop`) Layout & Components

### Mode-Aware Layout Flexibility

Desktop layout rules adapt to the active workspace mode (`REQ-FUNC-008`) rather than enforcing a single rigid rule:

- **Setup mode**: fixed, structured, non-customizable layout so onboarding, hardware selection, and stream/profile configuration stay predictable and uncluttered.
- **Live mode**: customizable docked workspace using edge-to-edge split panes, draggable splitters, optional side-dock collapse (`F10`), and borrowable mode docks (right-click a mode button) optimized for zero-obstruction monitoring.
- **Sources & Scenes modes**: flexible hybrid workspace combining docked panels with targeted floating windows, configuration modals (`Source Configuration`, `Transform Properties`, `Profile & Streams`), and mod-contributed UI panels/extension slots (`ADR-010`) so third-party mods can enrich editing workflows cleanly.

### Core Desktop Components

- **Buttons & Quick Triggers**: standard action (`#222832` fill, `1px` `#2E3643` border, `#2C3441` hover), primary active (`#38BDF8` outline + translucent fill), broadcast critical (`#38BDF8` fill with `#12151A` text), and dual-state LIVE/REC toggles (`#EF4444` active fill).
- **Input Fields & Value Draggers**: compact recessed `#12151A` wells with `1px` `#2E3643` border, `JetBrains Mono` readouts, and inline axis/unit labels (`X:`, `Y:`, `KBPS:`) in `#94A3B8`.
- **Audio VU Meters**: vertical and horizontal `#12151A` inset channels with multi-segment LED ladders (`#22C55E` up to `-12 dB`, `#F59E0B` up to `-3 dB`, `#EF4444` up to `0 dB`), white peak-hold ticks, and clickable 0 dBFS clip latches.
- **Source & Layer Trees**: dense rows with `2px` cyan left-edge selection indicator and inline visibility/lock icon buttons.
- **Hardware Telemetry Chips**: `JetBrains Mono` pills (`#191D24` surface, `#2E3643` border) that tint borders to `#F59E0B` or `#EF4444` on warnings/drops (doubled with icons when accessibility mode is enabled).

## Website (`ass-www`) Adaptation

The `ass-www` showcase and documentation portal shares the exact color tokens, `Plus Jakarta Sans` + `JetBrains Mono` typography, `4px` radius, and zero-shadow crispness of `ass-desktop`, adapted for web ergonomics:

- **Generous editorial spacing**: while reusing the `4px` unit grid, web sections use larger breathing room, readable line lengths (`60ch-75ch`), and responsive grids instead of cramped desktop splitter density.
- **Feature & `@clip` showcases**: media containers mimic `#191D24` panel frames with `1px` `#2E3643` borders to embed reproducible release clips (`REQ-FUNC-035`) and annotated UI screenshots seamlessly.
- **Mod & Asset-Pack catalog**: cards use `#191D24` / `#222832` surfaces with `#38BDF8` interactive tags, clear permission/compatibility badges, and direct download actions for drag-and-drop installation.
- **Sizing & alignment**: refine web typography scale and component alignment beyond the early Google Stitch prototype so headings, badges, and video frames align cleanly across desktop and mobile viewports.
