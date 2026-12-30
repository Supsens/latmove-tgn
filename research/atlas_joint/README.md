# Paired temporal graph experiment

Each authentication is a directed host edge. The supervised model encodes the current authentication type, logon type, failure flag, self-loop flag and four optional fields from completed network flows. For each endpoint it encodes up to four strictly earlier incident sign-ins, augmented with the endpoint role and log age. A shared two-layer message network produces a 32-component representation per neighbor. The model sums each endpoint's messages and divides by four, with empty slots contributing zero. A 32-unit hidden layer operates on both pools and the current event. The output is a ranking score. Weighted loss and enriched sampling preclude reading it as an incident probability.

The paired fits at seeds 42, 43 and 44 share width, initialization, order, eight epochs, AdamW and a validation target of 1,000 alerts per million. In the authentication arm the four flow fields stay zero throughout fitting and scoring. In the joint arm the input represents log-scaled count and bytes and TCP and UDP shares for the same directed pair in the 1,800 seconds before each sign-in. A same-time flow completion is excluded. The archived chronological partitions contain 100,598 training, 100,052 validation and 250,050 test events. They retain an enriched set of red-team tags. The test set had already been examined.

## What changed

Mean average precision was 0.652910 for authentication and 0.653741 for joint fits. The differences vary in sign. Of 250,050 test rows, 1,477 had a direct match and a further 7,237 had a match in earlier messages. None of the 50 test tags had either kind. In a distinct experiment, removing all flow inputs from the frozen joint fits changed 1, 3 and 1 alert decisions at their respective unchanged cutoffs. All were untagged. The test therefore tells us little about the usefulness of directly observed traffic on tagged events. Counts refer to available prepared matches. They cannot identify a sensor outage.

[Daily coverage and fixed-model intervention](exposure/coverage.json) · [Paired fits](results/metrics.csv) · [Training and score digests](results/receipt.json) · [Raw-history sensitivity](../atlas_stream/README.md)

## Verification

In this directory, with Python 3.11 or later, the following checks use the standard library.

```powershell
python -B verify.py
python -B verify_exposure.py
```

The first verifies six serialized networks and saved score files against hashes, checks summary arithmetic and re-evaluates the 266 displayed examples in four input modes. The second checks the exposed score pairs, grouped tag ranks and coverage totals. Neither is a re-extraction from original enterprise logs.

In the full project, use the versioned Python environment and prepared inputs listed in `train.py`. Run from the root and choose new output directories. The exposure study loads the supplied weights and validates all test scores before masking.

```powershell
.venv\Scripts\python.exe -B research/atlas_joint/train.py --out .build/atlas-paired-recheck
.venv\Scripts\python.exe -B research/atlas_joint/exposure.py --out .build/atlas-coverage-recheck
node demo/atlas/check-temporal.mjs
```

`export.py` regenerates `joint.json` in place using the released weights and partitions. The browser loads that restricted event selection. The browser also accepts unlabeled records with empty initial history, so a local log need not reproduce scores from a longer trace. [LANL data and collection scope](https://csr.lanl.gov/data/cyber1/).

