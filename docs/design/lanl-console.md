# LANL slice console design

These notes apply to the [earlier console](../../web/). For the current Atlas interface see [demo/atlas](../../demo/atlas/).

Selected from [awesome-design-md](https://github.com/VoltAgent/awesome-design-md): **Warp** ([getdesign.md/warp](https://getdesign.md/warp/design-md)).

Why Warp, not Sentry/Linear/Vercel marketing kits:
- This is an **analyst console**, not a landing page.
- Warp is warm dark, almost monochrome, **no glassmorphism, no purple, no neon cyber**.
- Depth via 1px borders and opacity, not shadows or gradients.

Adaptations for this project (do not copy Warp lifestyle photography or 80px heroes):
- Density like an ops tool: 12px UI, 11px tables, IBM Plex / Geist instead of proprietary Matter.
- **One** semantic accent: alert rust, used only on the reconstructed attack path and inject action.
- Path is a **left-to-right hop diagram**, never a force-directed hairball.

## 1. Atmosphere

Warm near-black canvas. Cream text, not pure white. Calm, technical, readable at viva distance. The attack path is the only loud object on the screen.

## 2. Color

| Token | Hex | Role |
| --- | --- | --- |
| canvas | `#161615` | Page |
| surface | `#1c1c1b` | Panels |
| parchment | `#faf9f6` | Primary text |
| ash | `#afaeac` | Secondary |
| stone | `#868584` | Labels |
| earth | `#353534` | Buttons, chips |
| line | `rgba(226,226,226,0.22)` | Borders |
| alert | `#c45c26` | Path, inject, high risk |
| ok | `#6f8f6a` | Benign / low risk |

No purple, cyan glow, gradients, or `#000`.

## 3. Type

- UI: `Geist` 400/500. Labels: 11px uppercase, letter-spacing 0.12em, stone.
- Data: `Geist Mono` 11–12px, tabular nums for time and risk.
- No display/hero type. No weight 700 on chrome.

## 4. Components

- Buttons: earth fill, ash text, 6px radius (not pills). Primary = 1px alert border, alert text, no fill glow.
- Tables: mono, hairline rows, high-risk row = 3px alert inset on the left.
- Path diagram: numbered host discs, arrows labeled with risk, foothold → target left to right. Neighbors (if shown) are small, stone, unlabeled except on hover.

## 5. Layout

Header 48px. Three columns: events (1fr) | path (1.4fr) | alert (0.9fr). 8px spacing scale. No card shadows.

## 6. Depth

Flat. Borders only. No blur, inset glow, or drop shadow.

## 7. Do / don't

Do: show at most ~8 hops; explain the path in one sentence; keep replay/pause/inject in the header.
Don't: Cytoscape cose of 200 nodes; emoji; “AI-powered”; KPI donuts; glass panels.

## 8. Graph rules (this product)

1. Default view = **attack path**, not the full communication graph.
2. Each hop is `src → dst` with time and risk.
3. If there is no alert, show a **short timeline** of the last events (max 12), not a network.
4. Never relayout a force-directed graph on every replay tick.
