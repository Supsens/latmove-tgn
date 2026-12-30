"""Independent checks for archived inputs, feature state, scores and beam output."""

import math
import struct
from collections import Counter, defaultdict
from itertools import groupby, pairwise
from statistics import fmean, pstdev

from protocol import BUDGET, FOLDS, check, id_hash, sha


def batches(rows):
    for _, group in groupby(rows, key=lambda r: r.time):
        yield tuple(group)


def references(rows):
    truth = defaultdict(list)
    for r in rows:
        check(bool(r.label) == bool(r.path), "Inconsistent truth label")
        if r.label:
            truth[r.path].append(r)
    for seq in truth.values():
        check(2 <= len(seq) <= 5, "Path length")
        check([r.step for r in seq] == list(range(1, len(seq) + 1)), "Path order")
        check(all(a.dst == b.src and a.time < b.time for a, b in pairwise(seq)), "Broken path")
        check(
            len({r.auth for r in seq}) == 1 and all(r.target(r.auth) for r in seq),
            "Reference crosses folds",
        )
    return truth


def fixture_check(parts):
    train, valid, test = parts
    families = {"Kerberos": {"DCOM", "WMI"}, "NTLM": {"PassTheHash"}, "Negotiate": {"SSH"}}
    truth = references(test)
    counts = Counter(seq[0].family for seq in truth.values())
    check(counts == {name: 30 for names in families.values() for name in names}, "Reference count")
    check(not set(counts).intersection(r.family for r in train + valid), "Family contamination")
    for fold in FOLDS:
        names = {r.family for r in test if r.label and r.target(fold)}
        check(names == families[fold], "Incorrect family mapping")
    check(all(r.auth in FOLDS for r in test if r.label), "Missing target")


def mask_check(full, withheld, volume, fold):
    check(full[2] == withheld[2] == volume[2], "Changed mixed test stream")
    for original, absent, thin in zip(full[:2], withheld[:2], volume[:2], strict=True):
        check(tuple(r for r in original if not r.target(fold)) == absent, "Withheld mask mismatch")
        check(any(r.target(fold) for r in thin), "Control lost target pair")
        check({r for r in original if r.logon != "Network"} <= set(thin), "Changed other logons")
        check(
            Counter((r.time // 3600, r.logon) for r in absent)
            == Counter((r.time // 3600, r.logon) for r in thin),
            "Unmatched hourly logon volumes",
        )


def feature_check(parts, metadata):
    """Rebuild eleven values per row using independent dicts and strictly earlier batches."""
    train = parts[0]
    auth = {a: i + 1 for i, a in enumerate(sorted({r.auth for r in train}))}
    logon = {a: i + 1 for i, a in enumerate(sorted({r.logon for r in train}))}
    check(
        metadata["vocabulary"] == {"authentication_types": auth, "logon_types": logon},
        "Vocabulary mismatch",
    )
    check([id_hash(r.i for r in part) for part in parts] == metadata["id_sha256"], "ID mismatch")
    outgoing, incoming = defaultdict(dict), defaultdict(dict)
    attempts, failures, pairs = Counter(), Counter(), Counter()
    src_last, dst_last = {}, {}
    mean, std = metadata["mean"], metadata["std"]
    for j, part in enumerate(parts):
        raw = []
        count = 0
        for block in batches(part):
            count += 1
            for r in block:
                src, dst, t = r.src, r.dst, r.time
                out, inc = outgoing[src], incoming[dst]
                raw.append(
                    (
                        pairs[src, dst],
                        t - src_last.get(src, t + 1),
                        t - dst_last.get(dst, t + 1),
                        sum(v >= t - 3600 for v in out.values()),
                        sum(v >= t - 3600 for v in inc.values()),
                        failures[src] / max(1, attempts[src]),
                        auth[r.auth],
                        logon[r.logon],
                        int(src == dst),
                        int(not r.success),
                        t - out.get(dst, t + 1),
                    )
                )
            for r in block:
                src, dst, t = r.src, r.dst, r.time
                outgoing[src][dst] = incoming[dst][src] = src_last[src] = dst_last[dst] = t
                pairs[src, dst] += 1
                attempts[src] += 1
                failures[src] += int(not r.success)
        check(count == metadata["batches"][j], "Timestamp count mismatch")
        if j == 0:
            for k, col in enumerate(zip(*raw, strict=True)):
                sd = pstdev(col)
                check(
                    math.isclose(fmean(col), mean[k], rel_tol=1e-11, abs_tol=1e-12),
                    "Training mean mismatch",
                )
                check(
                    math.isclose(sd if sd >= 1e-9 else 1, std[k], rel_tol=1e-11),
                    "Training scale mismatch",
                )
        binary = bytearray()
        for features in raw:
            binary.extend(
                struct.pack(
                    "<11d", *((x - m) / s for x, m, s in zip(features, mean, std, strict=True))
                )
            )
        check(sha(binary) == metadata["feature_sha256"][j], "Causal feature digest mismatch")


def calibrate(scores):
    check(scores and all(0 <= x <= 1 for x in scores), "Invalid validation scores")
    target = len(scores) * BUDGET // 1_000_000
    threshold = sorted(scores, reverse=True)[target - 1] if target else 1.0
    above = sum(x > threshold for x in scores)
    ties = scores.count(threshold)
    inclusive = bool(target and above + ties <= target)
    achieved = above + (ties if inclusive else 0)
    return {
        "configured_budget_per_million": BUDGET,
        "validation_event_count": len(scores),
        "target_alert_count": target,
        "achieved_alert_count": achieved,
        "achieved_validation_alerts_per_million": achieved * 1_000_000.0 / len(scores),
        "threshold": threshold,
        "threshold_semantics": "inclusive" if inclusive else "strict",
    }


def assemble(rows, scores, flagged):
    """Recover maximal alert paths from scores alone, including lexical ID tie-breaking."""
    alerts = {r.i: r for r in rows if r.i in flagged}
    successors = defaultdict(list)
    for r in alerts.values():
        successors[r.src].append(r)

    def rank(seq):
        logs = (math.log(max(scores[i], 1e-12)) for i in seq)
        return -math.exp(sum(logs) / len(seq)), tuple(map(str, seq))

    frontier = [(i,) for i in alerts]
    selected = set()
    for _ in range(4):
        pool = []
        for seq in frontier:
            last = alerts[seq[-1]]
            occupied = {alerts[seq[0]].src, *(alerts[i].dst for i in seq)}
            for r in successors[last.dst]:
                if 0 < r.time - last.time <= 1800 and r.dst not in occupied:
                    pool.append((*seq, r.i))
        frontier = sorted(pool, key=rank)[:20]
        selected.update(frontier)
    subs = {
        seq[a:b]
        for seq in selected
        for a in range(len(seq))
        for b in range(a + 2, len(seq) + 1)
        if b - a < len(seq)
    }
    return sorted(selected - subs, key=rank)


def average_precision(rows, scores):
    positives = sum(r.label for r in rows)
    if not positives:
        return None
    ranked = sorted(rows, key=lambda r: -scores[r.i])
    n = tp = 0
    ap = 0.0
    for _, group in groupby(ranked, key=lambda r: scores[r.i]):
        labels = [r.label for r in group]
        n += len(labels)
        gained = sum(labels)
        tp += gained
        ap += (tp / n) * (gained / positives)
    return ap


def decisions(record, parts, model):
    validation, test = parts[1:]
    check(len(record["validation"]) == len(validation), "Incomplete validation scores")
    rule = calibrate(record["validation"])
    check(rule == record["rule"], "Validation rule mismatch")
    scores = {r.i: s for r, s in zip(test, record["test"], strict=True)}
    check(all(0 <= s <= 1 for s in scores.values()), "Invalid test scores")
    check(len(record["losses"]) == (10 if model == "TGN" else 0), "Unexpected training epochs")
    check(all(math.isfinite(loss) and loss >= 0 for loss in record["losses"]), "Invalid loss")
    check(len(bytes.fromhex(record["weights_sha256"])) == 32, "Missing weight digest")
    check(
        math.isclose(average_precision(test, scores), record["ap"], abs_tol=1e-12, rel_tol=0),
        "Mixed test AP mismatch",
    )
    threshold = rule["threshold"]
    inclusive = rule["threshold_semantics"] == "inclusive"
    flagged = {i for i, s in scores.items() if s > threshold or (inclusive and s == threshold)}
    check(len(flagged) == record["alerts"], "Incorrect alert count")
    paths = assemble(test, scores, flagged)
    check([list(p) for p in paths] == record["paths"], "Predicted sequences differ")
    return scores, flagged, paths
