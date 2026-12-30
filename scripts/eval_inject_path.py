"""Path success on injected 5-hop chains (demo slice + local TGN). Not Kaggle F1."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.attack_sim.lateral import inject_lateral
from src.data.preprocess import load_slice
from src.detect.paths import reconstruct_path
from src.models.tgn import TGN

OUT = ROOT / "artifacts" / "lanl-slice"
CKPT = ROOT / "checkpoints" / "tgn.pt"
N_TRIALS = 20
HOPS = 5
WARM = 4000
DECOY = 40


def _tensors(data, sl):
    return (
        torch.as_tensor(data["src"][sl], dtype=torch.long),
        torch.as_tensor(data["dst"][sl], dtype=torch.long),
        torch.as_tensor(data["t"][sl], dtype=torch.float32),
        torch.as_tensor(data["feat"][sl], dtype=torch.float32),
    )


def score_one(model, sid, did, t, feat):
    s = torch.tensor([sid], dtype=torch.long)
    d = torch.tensor([did], dtype=torch.long)
    tt = torch.tensor([float(t)], dtype=torch.float32)
    f = torch.tensor([feat], dtype=torch.float32)
    with torch.no_grad():
        risk = float(model.score(s, d, tt, f)["risk"][0])
        model.observe(s, d, tt, f)
    return risk


def chain_nodes(events):
    nodes = [events[0]["src"]]
    for e in events:
        nodes.append(e["dst"])
    return nodes


def subsequence(hay, needle):
    if not needle:
        return True
    i = 0
    for x in hay:
        if x == needle[i]:
            i += 1
            if i == len(needle):
                return True
    return False


def main() -> int:
    data = load_slice()
    names = np.asarray(data["names"], dtype=object)
    name_to_id = {str(n): i for i, n in enumerate(names)}
    blob = torch.load(CKPT, map_location="cpu", weights_only=False)
    model = TGN(n_nodes=blob["n_nodes"], feat_dim=blob["feat_dim"])
    model.load_state_dict(blob["state"])
    model.eval()
    model.reset_state()

    test = np.where(data["split"] == 2)[0]
    warm_idx = test[: min(WARM, len(test))]
    batch = 64
    for i in range(0, len(warm_idx), batch):
        sl = warm_idx[i : i + batch]
        s, d, t, f = _tensors(data, sl)
        with torch.no_grad():
            model.score(s, d, t, f)
            model.observe(s, d, t, f)

    t_now = int(data["t"][warm_idx[-1]])
    rng = np.random.default_rng(21)
    decoy_pool = test[WARM : min(WARM + 8000, len(test))]
    rows = []
    for k in range(N_TRIALS):
        injected = inject_lateral(names, t_now + k * 500, hops=HOPS, seed=100 + k)
        gold = chain_nodes(injected)
        gold_edges = {(e["src"], e["dst"]) for e in injected}

        src, dst, ts, risk, flags = [], [], [], [], []
        inj_risks = []
        for e in injected:
            r = score_one(model, name_to_id[e["src"]], name_to_id[e["dst"]], e["t"], e["feat"])
            inj_risks.append(r)
            src.append(name_to_id[e["src"]])
            dst.append(name_to_id[e["dst"]])
            ts.append(e["t"])
            risk.append(r)
            flags.append(1)

        decoy_risks = []
        if len(decoy_pool):
            pick = rng.choice(decoy_pool, size=min(DECOY, len(decoy_pool)), replace=False)
            for i in pick:
                r = score_one(
                    model,
                    int(data["src"][i]),
                    int(data["dst"][i]),
                    int(data["t"][i]) + t_now + k * 500,
                    data["feat"][i].tolist(),
                )
                decoy_risks.append(r)
                src.append(int(data["src"][i]))
                dst.append(int(data["dst"][i]))
                ts.append(int(data["t"][i]) + t_now + k * 500)
                risk.append(r)
                flags.append(0)

        src_a = np.asarray(src, dtype=np.int32)
        dst_a = np.asarray(dst, dtype=np.int32)
        t_a = np.asarray(ts, dtype=np.int64)
        risk_a = np.asarray(risk, dtype=np.float32)
        seed = int(np.argmax(risk_a[:HOPS]))
        thr = max(0.25, float(np.quantile(risk_a, 0.55)))
        path = reconstruct_path(src_a, dst_a, t_a, risk_a, names, thr, seed_event=seed, window=10_000)
        rec_edges = {(h["src"], h["dst"]) for h in path["hops"]}
        hop_recall = len(gold_edges & rec_edges) / max(len(gold_edges), 1)
        complete = subsequence(path["nodes"], gold)
        rows.append(
            {
                "trial": k,
                "mean_injected_risk": float(np.mean(inj_risks)),
                "mean_decoy_risk": float(np.mean(decoy_risks)) if decoy_risks else None,
                "hop_recall": hop_recall,
                "chain_recovered": complete,
                "path_len": len(path["nodes"]),
                "n_hops_out": len(path["hops"]),
                "gold": gold,
                "recovered": path["nodes"],
            }
        )

    hop = float(np.mean([r["hop_recall"] for r in rows]))
    recov = float(np.mean([r["chain_recovered"] for r in rows]))
    inj_r = float(np.mean([r["mean_injected_risk"] for r in rows]))
    dec_r = float(np.mean([r["mean_decoy_risk"] for r in rows if r["mean_decoy_risk"] is not None]))
    summary = {
        "slice": "local demo (9954 nodes). Do not mix with Kaggle table.",
        "n_trials": N_TRIALS,
        "hops": HOPS,
        "mean_hop_recall": hop,
        "fraction_full_chain_recovered": recov,
        "mean_injected_risk": inj_r,
        "mean_decoy_risk": dec_r,
        "trials": rows,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "inject_path_success.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    md = [
        "# Injected-chain path success (local demo slice)",
        "",
        "LANL `redteam.txt` labels are mostly isolated auths (C17693). This experiment injects 5-hop PTH-style chains, mixes them with decoy edges, scores with the **local** TGN, then runs `reconstruct_path`.",
        "",
        f"- Trials: {N_TRIALS} × {HOPS} hops",
        f"- Mean hop recall (injected edges in reconstructed path): **{hop:.3f}**",
        f"- Full ordered chain recovered: **{recov:.3f}**",
        f"- Mean TGN risk on injected hops: **{inj_r:.3f}** vs decoys **{dec_r:.3f}**",
        "",
        "Use in the paper as a **second experiment** (analyst path), not as LANL red-team F1.",
        "",
    ]
    (OUT / "inject_path_success.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
