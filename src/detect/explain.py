"""Short factual explanations from hop features and scores."""

from __future__ import annotations


def explain_path(hops: list[dict], names_on_path: list[str]) -> str:
    if not hops:
        return "No high-risk temporal path met the alert threshold."
    chain = " → ".join(names_on_path)
    n = len(hops)
    peak = max(hops, key=lambda h: h["risk"])
    t0, t1 = hops[0]["t"], hops[-1]["t"]
    span = max(t1 - t0, 0)
    bits = [
        f"Path {chain} ({n} hop{'s' if n != 1 else ''}) over {span}s.",
        f"Peak risk {peak['risk']:.2f} on {peak['src']} → {peak['dst']} at t={peak['t']}.",
    ]
    if n >= 3:
        bits.append("Hop count ≥ 3 with rising scores is consistent with lateral movement rather than a single logon.")
    else:
        bits.append("Short chain; treat as a candidate pivot, not a full campaign.")
    return " ".join(bits)
