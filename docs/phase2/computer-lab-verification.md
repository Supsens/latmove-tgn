# 16-computer lab verification

Checked on Windows on 24 November 2026 with the production launch command
`Start-Computer-Lab.cmd --no-browser`. The flag suppresses opening the default
browser during verification. The regular launcher opens the dashboard.

- Location: `http://127.0.0.1:8024/`, served by one local Python process.
- Frozen model: `tgn`, bundle SHA-256
  `60fe71c2e3c3e1410f52fe4ebe9acdd396f17b707fc1752a43f42ff88a5f6a82`.
- Scored: 16 simulated computers, 1,160 total records, 160 post-warm-up records.
- Post-warm-up alerts: 0 at the bundle's inclusive threshold.
- Post-warm-up scoring latency: 4.38 ms p95 in this replay. The API exposes the
  timestamp-group scoring latency per event, so it is event-weighted.
- The local integration test checked all event identifiers, finite scores,
  host coverage, the warm-up boundary, and threshold equivalence.
- In the in-app browser, selecting PC-10 filtered the visible event list and
  drew only matching edges. Restart reset the replay to zero. Pause stopped
  progression. The desktop screenshot showed all 16 selectable computers.
- The final in-app desktop check confirmed the light color scheme, 16 host
  buttons, PC-10 filtering after the styling update, no horizontal page
  overflow at 1280 pixels, and zero browser console warnings or errors.
- Automated replay assertions also passed for 24 simulated computers.

All inputs are simulated routine authentication records. These results measure
local execution behavior and display, with independent detection efficacy
outside the scope of this replay.
