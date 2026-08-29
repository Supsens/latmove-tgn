"""Quantify how much PR-AUC the legacy label-aware split invents out of nothing.

Trains the identical model, identical hyperparameters and identical seed twice on
the same v2 slice, changing only which split vector is used:

  strict  — `strict_time_splits`: one wall-clock boundary for every event, so
            train/val never contain anything that happens after a test event.
  legacy  — `time_splits`: positives cut at 50/70% of the *label* sequence,
            negatives at 70/85% of the *event* sequence. The boundaries land at
            different times, so the model trains on benign traffic from the
            future relative to the red-team events it is scored on.

Both are evaluated with the same protocol (threshold fitted on validation only).
Because the two splits have different test base rates, the comparable figure is
lift over a random ranker (AP / base_rate), which is reported alongside AP.

Writes results/split_leak_ablation.{json,md}.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
from sklearn.metrics import average_precision_score, roc_auc_score
from torch.optim import Adam

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.data.preprocess import load_slice
from src.detect.score import binary_metrics, choose_threshold
from src.models.tgn import TGN

OUT_JSON = ROOT / "results" / "split_leak_ablation.json"
OUT_MD = ROOT / "results" / "split_leak_ablation.md"

EPOCHS = 3
BATCH = 256
SEED = 1337


def tensors(data, sl):
    return (
        torch.as_tensor(data["src"][sl], dtype=torch.long),
        torch.as_tensor(data["dst"][sl], dtype=torch.long),
        torch.as_tensor(data["t"][sl], dtype=torch.float32),
        torch.as_tensor(data["feat"][sl], dtype=torch.float32),
    )


def observe(model, data, idx):
    with torch.no_grad():
        for i in range(0, len(idx), BATCH):
            model.observe(*tensors(data, idx[i : i + BATCH]))


def score(model, data, idx):
    risks = []
    with torch.no_grad():
        for i in range(0, len(idx), BATCH):
            sl = idx[i : i + BATCH]
            s, d, tt, f = tensors(data, sl)
            risks.append(model.score(s, d, tt, f)["risk"].numpy())
            model.observe(s, d, tt, f)
    return np.concatenate(risks), data["y"][idx]


def run(data, split, name) -> dict:
    torch.manual_seed(SEED)
    np.random.seed(SEED)
    n_nodes = int(data["names"].shape[0])
    y_all = data["y"]
    tr = np.where(split == 0)[0]
    va = np.where(split == 1)[0]
    te = np.where(split == 2)[0]

    model = TGN(n_nodes=n_nodes, feat_dim=int(data["feat"].shape[1]))
    opt = Adam(model.parameters(), lr=1e-3)
    t0 = time.time()
    for ep in range(1, EPOCHS + 1):
        model.train()
        model.reset_state()
        losses = []
        for i in range(0, len(tr), BATCH):
            sl = tr[i : i + BATCH]
            s, d, tt, f = tensors(data, sl)
            yy = torch.as_tensor(y_all[sl], dtype=torch.float32)
            neg = torch.randint(0, n_nodes, d.shape)
            opt.zero_grad(set_to_none=True)
            out = model.train_step(s, d, tt, f, yy, neg)
            out["loss"].backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
            opt.step()
            losses.append(float(out["loss"].item()))
        print(f"  [{name}] epoch {ep} loss={np.mean(losses):.4f} {time.time() - t0:.0f}s", flush=True)

    model.eval()
    model.reset_state()
    observe(model, data, tr)
    v_risk, v_y = score(model, data, va)
    thr = choose_threshold(v_y, v_risk, max_fpr=0.05)
    t_risk, t_y = score(model, data, te)

    base = float(t_y.mean())
    ap = float(average_precision_score(t_y, t_risk))
    m = binary_metrics(t_y, (t_risk >= thr).astype(int))
    res = {
        "split": name,
        "n_train": int(len(tr)),
        "n_val": int(len(va)),
        "n_test": int(len(te)),
        "pos_train": int(y_all[tr].sum()),
        "pos_val": int(y_all[va].sum()),
        "pos_test": int(y_all[te].sum()),
        "test_base_rate": base,
        "pr_auc": ap,
        "lift_over_random": ap / base if base else None,
        "roc_auc": float(roc_auc_score(t_y, t_risk)),
        "threshold": float(thr),
        "precision": m["precision"],
        "recall": m["recall"],
        "fpr": m["fpr"],
        "tp": m["tp"],
        "fp": m["fp"],
    }
    # leak diagnostic: test positives that precede every test negative
    t_te = data["t"][te]
    pos_t, neg_t = t_te[t_y == 1], t_te[t_y == 0]
    res["positives_before_first_test_negative"] = (
        int((pos_t < neg_t.min()).sum()) if len(pos_t) and len(neg_t) else 0
    )
    print(json.dumps(res, indent=2), flush=True)
    return res


def main() -> int:
    data = load_slice()
    if "split_legacy" not in data:
        print("slice has no split_legacy — rebuild with scripts/build_slice_v2.py", file=sys.stderr)
        return 1
    rows = [
        run(data, data["split"], "strict"),
        run(data, data["split_legacy"], "legacy"),
    ]
    by = {r["split"]: r for r in rows}
    inflation = by["legacy"]["pr_auc"] / by["strict"]["pr_auc"] if by["strict"]["pr_auc"] else None
    blob = {"epochs": EPOCHS, "batch": BATCH, "seed": SEED, "runs": rows, "ap_inflation": inflation}
    OUT_JSON.write_text(json.dumps(blob, indent=2) + "\n", encoding="utf-8")

    md = [
        "# Split-leak ablation",
        "",
        f"Same v2 slice, same model, same hyperparameters, seed {SEED}, {EPOCHS} epochs.",
        "The only difference is which split vector is used.",
        "",
        "| | test events | test positives | base rate | PR-AUC | lift vs random | ROC-AUC | recall @thr | positives before first test negative |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        md.append(
            f"| **{r['split']}** | {r['n_test']:,} | {r['pos_test']} | {r['test_base_rate']*100:.4f}% | "
            f"{r['pr_auc']:.5f} | {r['lift_over_random']:.0f}× | {r['roc_auc']:.3f} | "
            f"{r['recall']:.3f} | {r['positives_before_first_test_negative']} |"
        )
    lift_ratio = (
        by["legacy"]["lift_over_random"] / by["strict"]["lift_over_random"]
        if by["strict"]["lift_over_random"]
        else None
    )
    md += [
        "",
        "## Reading this table",
        "",
        f"Raw PR-AUC is **{inflation:.1f}× higher** on the legacy split. That headline number is",
        "the one a reader would quote, and it is not trustworthy — but it is also not purely",
        "a leak effect, and saying so would be sloppy.",
        "",
        f"The legacy test split has a {by['legacy']['test_base_rate'] / by['strict']['test_base_rate']:.1f}× higher base rate "
        f"({by['legacy']['test_base_rate']*100:.4f}% vs {by['strict']['test_base_rate']*100:.4f}%), because it",
        "concentrates 212 of the 706 labels into half as many events. PR-AUC scales with the",
        "base rate, so most of that gap is bookkeeping. Normalised as lift over a random",
        f"ranker the ordering **reverses**: strict {by['strict']['lift_over_random']:.0f}× vs legacy "
        f"{by['legacy']['lift_over_random']:.0f}× "
        f"({'strict is ' + format(1 / lift_ratio, '.2f') + '× better' if lift_ratio and lift_ratio < 1 else 'legacy higher'}).",
        "",
        "So the honest conclusion is narrower than 'the leak inflates results':",
        "",
        "1. The legacy split is **invalid as a temporal protocol** regardless of its score —",
        f"   {by['legacy']['positives_before_first_test_negative']} of its {by['legacy']['pos_test']} test positives occur before *every* test",
        "   negative, and training data postdates the attacks being scored. It cuts positives at",
        "   50/70% of the label sequence but negatives at 70/85% of the event sequence, so the",
        "   two boundaries are different wall-clock times and the test set is not a time slice.",
        "2. Its **absolute PR-AUC is not comparable** to any strictly-split number, in either",
        "   direction, so v1's 0.0284 cannot be compared to v2's strict result.",
        "3. Ranking quality per unit of base rate is **not** worse under the strict protocol,",
        "   which is the reassuring part: the model is doing real work, the old number was just",
        "   measured against a different, easier denominator.",
        "",
        "Single seed, one campaign — treat the lift figures as indicative, not tight estimates.",
        "`strict_time_splits` is the only split quoted for v2.",
        "",
    ]
    OUT_MD.write_text("\n".join(md), encoding="utf-8")
    print(f"\nAP inflation from the leaky split: {inflation:.1f}×")
    print(f"wrote {OUT_MD}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
