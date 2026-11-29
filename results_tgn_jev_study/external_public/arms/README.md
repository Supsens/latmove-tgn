# Hosted external benchmark stages

These jobs fit the project's original model implementations on the publisher's [synthetic enterprise authentication benchmark](https://www.kaggle.com/datasets/codewithdaniel1/synthetic-enterprise-auth-logs). They mount the same normalized [preparer output, version 1](https://www.kaggle.com/code/supsen/latmove-synthetic-auth-prep-20261124/versions/1), verifying its dataset identity and each split's Parquet SHA-256. They do not train on local data and do not establish performance on production enterprise traffic.

| Private CPU notebook | Models |
| --- | --- |
| [Classical, v1](https://www.kaggle.com/code/supsen/latmove-synthetic-auth-classical-20261124/versions/1) | In-domain logistic, supervised XGBoost, pair rarity, Isolation Forest, plus separately labeled frozen LANL logistic transfer |
| [Graph, v1](https://www.kaggle.com/code/supsen/latmove-synthetic-auth-graph-20261124/versions/1) | Real static PyG GraphSAGE, base temporal graph network |
| [Attention/hybrid, v1](https://www.kaggle.com/code/supsen/latmove-synthetic-auth-attention-20261124/versions/1) | GRU, attention TGN, same-expert mean, learned STAR-TGN head, no-risk/no-path/no-sequence variants |
| [Base-TGN ablations, v1](https://www.kaggle.com/code/supsen/latmove-synthetic-auth-ablation-20261124/versions/1) | No time encoding, no memory, no edge features |

Each completed stage directory has the untouched Kaggle download under `kaggle_<stage>_download_v1/`. Its run receipt binds the original research source, applied arm adapter and prepared manifest. `arms/<model>/` contains the validation and test predictions on canonical event IDs, SHA-256 hashes and a completion marker. The separate frozen logistic transfer uses its own manifest format and has no in-domain training. The arm adapter records score artifacts and training configurations; it does not export binary model weights.

See [the locked protocol](../PROTOCOL.md), [fixed recipes](PLAN.md), and [`run_external_arms.py`](run_external_arms.py). The XGBoost + base TGN 50:50 validation-percentile fusion is computed downstream from the two completed constituent score files.
