# Tracepoint synthetic prefix replication

This small bundle refits the two XGBoost **path heads** used in the Phase 3
synthetic prefix experiment and recomputes their candidate average precision,
top-five review hits and family counts. It works outside the project without
Git, raw AuthChain events, LANL, PyTorch, prepaid cloud resources, or any live
system. It does **not** refit or rescore the upstream event models, regenerate
the candidate graph, replicate the public exact-path assessment, or run the
analyst app. The supplied candidate matrices include the archived frozen
history XGBoost and TGNN score channels computed on synthetic observations.
No upstream weights or raw telemetry ship.

## Run

Extract the complete ZIP into a fresh folder. On Windows from that folder
with Python 3.11 available:

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -I -B replicate.py --out verified-run
```

The package-install step needs the pinned libraries (for offline setup, supply
their wheels from an approved local cache). The replication itself does not
use the network. Verification was performed on Windows x64, Python 3.11.15;
the runner pins libraries exactly and requires the fitted-head, prediction and
review-queue hashes to match. Another platform that changes numerical bytes
will fail exact verification rather than silently accepting drift. Choose a
new output directory for each attempt.

## Inputs and audit

- `development.npz`: ordered synthetic development features and binary labels;
  used only to fit the heads. `holdout.npz`: ordered synthetic evaluation
  features, two opaque event keys per proposal, candidate hash, route hash and
  retrospective cut time. The IDs never enter either model's features.
- Seven float32 columns: log1p hop gap, prior directed-pair rarity for each
  hop, frozen history XGBoost score for each hop, frozen TGNN score for each
  hop. The first arm sees only the first five; the second sees all seven.
- `holdout_refs.csv`: separate two-event references and original fixture
  technique tags, read only after both score streams and queues are sealed.
  Tags are not model inputs. An exact hit requires both event keys in order.
- `config.json` and `manifest.json`: original tree settings, dependency and
  file digests, generator/source provenance and the fixed time cutoff.
  `expected/` contains expected **outputs**, never used to fit the heads.
- Sorting uses highest score, then lowest candidate SHA-256. Keep the best
  evidence version per directed route per relative eight-hour shift and review
  at most five. Compute candidate AP before route deduplication. The single
  test shift and end-of-shift ranking are retrospective.

Expected comparison: 2,946 candidates and five reviews per arm, with AP
0.28312691 versus 0.41471393 and 0/101 versus 4/101 exact two-hop prefixes.
These are seeds from one synthetic generator, with disjoint technique tags
for the path-head fits only. The prefix target covers wholly successful
synthetic paths; other candidate sequences are task-specific nonmatches, not
verified benign events. Four correct prefixes are not four full routes,
deployment detections, or evidence of generalization to a new real site.
