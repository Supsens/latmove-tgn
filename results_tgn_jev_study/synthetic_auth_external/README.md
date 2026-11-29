# Independent synthetic authentication benchmark

Preprocessing completed online on [private Kaggle notebook v1](https://www.kaggle.com/code/supsen/latmove-synthetic-auth-prep-20261124) at 2026-11-24 16:00:15 UTC. This is an independently authored **synthetic controlled benchmark**, not a second production telemetry dataset. The [public dataset](https://www.kaggle.com/datasets/codewithdaniel1/synthetic-enterprise-auth-logs), [publisher's schema and limitations](https://github.com/codewithdaniel1/lateral-movement-detection/blob/main/docs/DATASET.md), and [online receipt](receipt_v1/synthetic-auth/manifest.json) establish the input and scope.

The version-2 mount contains two CSVs; the converter takes only `synthetic_auth_events_180000.csv` at the pinned published size and MD5. It kept all 180,000 events. Dates refer to the publisher's synthetic clock.

| Split | Simulated May days | Rows | Synthetic positives |
| --- | --- | ---: | ---: |
| Fit, including benign warmup | 1–12 | 71,891 | 14,037 |
| Validation | 13–15 | 18,109 | 8,523 |
| Held test | 16–30 | 90,000 | 42,300 |

Of 16,391 labeled attack chains, 151 span fit and validation, and none connect held test with another split. Chains and technique columns are audit-only. This rules out overlap by published chain ID at the test boundary; it does not rule out reuse of simulation templates. Test positive prevalence is 47%, so absolute AP and alert counts should not be compared directly with the LANL result.

Attach the exact private preprocessing output to each scorer. Mount directory `synthetic-auth/` has `train.parquet`, `validation.parquet`, `test.parquet`, and `manifest.json`. The receipt pins source, feature configuration, per-split ordered IDs, Parquet bytes and script hash. The stable dataset hash is `3920cfe0063eb2eca9b98cf961fb4de72fb8acead0b83d74698b3a18934ca7c0`.

The eleven ordered causal features match the LANL pilot feature contract. A whole equal-second group is scored from prior authentic events before its observations update history. Stable host/user hashes support structural grouping without entering the numeric model state. Role, subnet, domain-controller indicator, chain, technique, source identity and target are not model inputs. Authentication and logon type checks use the archived LANL training vocabulary (not a separately sorted synthetic vocabulary), and unknown values would map to 0; none did.
