"""Build follow-up tables directly from the portable CSV and JSON evidence."""

import argparse
import csv
import json
from pathlib import Path
from statistics import mean

BASE = Path(__file__).resolve().parent
IN = BASE / "evidence"
OUT = BASE / "generated"
V = ("v1", "v2")
SEEDS = ("42", "43", "44")


def data(name):
    return json.loads((IN / (name + ".json")).read_bytes())


def rows(name):
    with (IN / (name + ".csv")).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def check(value, why):
    if not value:
        raise ValueError(why)


def group(records, **kw):
    return [r for r in records if all(r[k] == v for k, v in kw.items())]


def one(records, **kw):
    z = group(records, **kw)
    check(len(z) == 1, str(kw))
    return z[0]


def tex(key, values):
    body = "\n".join(r if isinstance(r, str) else " & ".join(map(str, r)) + r" \\" for r in values)
    return "\\newcommand{\\" + key + "}{%\n" + body + "%\n}\n"


def combine(records, field, must=False):
    numbers = [r[field] for r in records]
    return ", ".join(numbers) if len(set(numbers)) > 1 or must else numbers[0]


def itemise():
    content = []
    deleted = data("retention_summary")
    cases = rows("retention_runs")
    removal = []
    for arm, name in [
        ("full", "Original"),
        ("tagged", "All tags"),
        ("pretest", "Pretest tags"),
        ("test_only", "Test tags"),
        ("uniform", "Random"),
        ("matched", "Class and shift"),
    ]:
        if arm == "uniform":
            removal.append(r"\midrule")
        x = one(deleted, arm=arm, seed="mean")
        actual = group(cases, arm=arm)
        check(len(actual) == x["runs"], "Schedule count")
        check(abs(mean(float(r["ap"]) for r in actual) - x["ap"]) < 1e-12, arm)
        out = [name, x["runs"] // 3]
        for s in SEEDS:
            out.append(f"{one(deleted, arm=arm, seed=int(s))['ap']:.4f}")
        removal.append([*out, f"{x['hits']:.2f}", f"{x['unmatched']:.2f}"])
    content.append(tex("HistoryDeletionRows", removal))

    ages = rows("ages_summary")
    examples = rows("ages_contrasts")
    substitutions = []
    for scope in ("source", "destination", "both"):
        subset = group(ages, scope=scope)
        check(len(subset) == 3, "Missing age fit")
        rec = [scope.title()]
        for variant in ("full", "age_only", "other_only", "omit"):
            rec.append(combine(subset, "hits_" + variant, True))
        for kind in ("score", "logit"):
            delta, age, other = (
                mean(float(r[kind + "_" + field]) for r in subset)
                for field in ("delta", "age", "other")
            )
            check(abs(delta - age - other) < 1e-12, "Nonadditive allocation")
            rec.append(f"{100 * age / delta:.1f}")
        substitutions.append(rec)
        for s in SEEDS:
            test = group(examples, seed=s, scope=scope)
            check(len(test) == 50, "Incomplete contrasts")
            for p in ("score", "logit"):
                for variant in ("full", "age_only", "other_only", "omit"):
                    key = p + "_" + variant
                    check(
                        abs(
                            mean(float(r[key]) for r in test)
                            - float(one(ages, seed=s, scope=scope)[key])
                        )
                        < 1e-11,
                        key,
                    )
    content.append(tex("AgeRows", substitutions))

    alt = []
    for site in data("external_history_summary")["sites"]:
        name = {"synthetic": "Enterprise", "unraveled": "Unraveled", "rba": "RBA"}[site["site"]]
        arms = data("unraveled_retention") if site["site"] == "unraveled" else site["arms"]
        original = one(arms, arm="full")
        for rate in (1, 10):
            tag = one(arms, arm="tagged", rate=rate)
            matched = one(arms, arm="matched", rate=rate)
            check(
                abs(tag["ap"] - matched["ap"] - tag["deltaMatched"]) < 1e-12, "History difference"
            )
            alt.append(
                [
                    name if rate == 1 else "",
                    rate,
                    f"{original['ap']:.6f}",
                    f"{tag['ap']:.6f}",
                    f"{matched['ap']:.6f}",
                    f"{tag['deltaMatched']:+.6f}",
                    tag["aboveMatched"],
                ]
            )
    content.append(tex("ExternalWriteRows", alt))

    static = []
    for v in V:
        if static:
            static.append(r"\midrule")
        for arm in ("first_directed", "first_symmetric", "uniform_directed", "uniform_symmetric"):
            r = one(rows("static_models"), fixture=v, arm=arm)
            selection, mask = arm.split("_")
            check(int(r["references"]) == 360, "GraphSAGE replay count")
            check(int(r["tp"]) + int(r["fp"]) == int(r["alerts"]), "GraphSAGE confusion")
            static.append(
                [
                    v if arm == "first_directed" else "",
                    selection.title(),
                    mask.title(),
                    f"{float(r['f1']):.4f}",
                    f"{100 * float(r['fpr']):.2f}",
                    r["detected"],
                    r["touched"],
                    r["exact"],
                ]
            )
    content.append(tex("StaticRows", static))

    novel = rows("novelty_summary")
    all_rows = []
    pair_rows = []
    for v in V:
        if all_rows:
            all_rows.append(r"\midrule")
        for model in ("TGN", "XGBoost"):
            for arm in ("full", "volume", "withheld"):
                r = one(novel, fixture=v, scope="pooled", model=model, arm=arm)
                check(int(r["any_hit"]) == int(r["delay_n"]), "Delay denominator")
                check(
                    int(r["references"]) == 360 and int(r["distinct_references"]) == 120,
                    "Novelty denominator",
                )
                check(
                    abs(float(r["f1"]) - 2 * int(r["tp"]) / (int(r["positive"]) + int(r["alerts"])))
                    < 1e-10,
                    "Novelty F1",
                )
                all_rows.append(
                    [
                        v if arm == "full" and model == "TGN" else "",
                        model if arm == "full" else "",
                        {"full": "Full", "volume": "Volume", "withheld": "Omitted"}[arm],
                        f"{float(r['mean_ap']):.3f}",
                        f"{float(r['f1']):.3f}",
                        f"{100 * float(r['fpr']):.2f}",
                        r["any_hit"],
                        f"{float(r['median_delay_s']):g}",
                        r["adjacent"],
                        r["exact"],
                    ]
                )
        for fold in ("Kerberos", "NTLM", "Negotiate"):
            cond = dict(fixture=v, scope="target", model="TGN", fold=fold)
            o = one(novel, arm="withheld", **cond)
            b = one(novel, arm="volume", **cond)
            d = one(rows("novelty_paired"), arm="withheld", versus="volume", **cond)
            t = one(rows("novelty_support"), fixture=v, arm="withheld", fold=fold)
            check(t["train_pair"] == t["validation_pair"] == "0", "Joint holdout leakage")
            check(
                abs(float(o["f1"]) - float(b["f1"]) - float(d["delta_f1"])) < 1e-10, "Fold contrast"
            )
            pair_rows.append(
                [
                    v if fold == "Kerberos" else "",
                    fold,
                    f"{t['test_pair_pos']}/{t['test_pair']}",
                    t["prior_to_first_pos"],
                    f"{float(b['f1']):.3f}",
                    f"{float(o['f1']):.3f}",
                    f"{float(d['delta_f1']):+.3f}",
                    f"{b['any_hit']} / {o['any_hit']}",
                ]
            )
    content.extend([tex("HoldoutRows", all_rows), tex("PairRows", pair_rows)])

    mixed = []
    for method, name in (
        ("gap", "Shortest mean gap"),
        ("peak", "Peak TGN risk"),
        ("geometric", "Geometric TGN risk"),
        ("closed_types_gap", "Type boundary, then gap"),
        ("structural", "Timing and boundaries"),
        ("linkage", "Linkage"),
        ("linkage_tgn", "Linkage + TGN"),
        ("account", "Linkage + accounts"),
        ("account_tgn", "Linkage + accounts + TGN"),
    ):
        r = [name]
        for v in V:
            cell = one(rows("decoder_summary"), fixture=v, scope="all", method=method)
            qs = group(rows("decoder_queues"), fixture=v, scope="all", method=method)
            check([a["exact"] for a in qs] == [cell["seed" + s] for s in SEEDS], "Case queue")
            r.extend(
                [combine(qs, "exact"), f"{int(cell['positions']) / 3:.1f}", combine(qs, "exact80")]
            )
        mixed.append(r)
    content.append(tex("MixedRows", mixed))

    # Pair within future after averaging the three seeds.
    fits = rows("replication_fits")
    check(len(fits) == 600, "Replication fits")
    replication = []
    for v in V:
        for density in ("full", "sparse"):
            key = dict(fixture=v, density=density)
            runs = group(fits, **key)
            coverage = one(rows("replication_coverage"), **key)
            check(
                len(runs) == 150 and all(a["generated"] == a["references"] for a in runs),
                "Replication references",
            )
            check(
                int(coverage["no_complete"]) == sum(a["complete"] == "0" for a in runs),
                "Alert ceiling",
            )
            for cost in ("20", "80"):
                out = [
                    v if density == "full" and cost == "20" else "",
                    int(float(coverage["references"])) if cost == "20" else "",
                    cost,
                ]
                for method in ("gap", "peak", "closed_types_gap", "linkage", "linkage_tgn"):
                    item = one(rows("replication_means"), **key, method=method, budget=cost)
                    observed = mean(int(a[method + "_hits" + cost]) for a in runs)
                    check(abs(observed - float(item["mean"])) < 1e-12, "Mean paths")
                    out.append(f"{observed:.2f}")
                pair = one(
                    rows("replication_paired"),
                    **key,
                    left="linkage_tgn",
                    right="linkage",
                    budget=cost,
                )
                check(
                    sum(int(pair[k]) for k in ("wins", "ties", "losses")) == 50, "Paired schedules"
                )
                out.append(f"${float(pair['delta']):+.2f}$")
                replication.append(out)
    content.append(tex("ReplicationRows", replication))

    exchange = []
    for v in V:
        for method in ("linkage", "linkage_tgn"):
            key = dict(fixture=v, method=method, budget="20")
            a = one(rows("exchange_assignment"), **key)
            b = group(rows("exchange_stages"), **key)
            values = [float(one(b, stage=x)["mean"])
                      for x in ("full", "credit", "filter", "refresh", "sparse")]
            expect, p0 = float(a["expected"]), float(a["p0"])
            check(abs(expect*30-values[0]) < 1e-12 and
                  abs(float(a["recall"])*4-expect) < 1e-12, "Uniform membership")
            for i,density in [(0,"full"),(-1,"sparse")]:
                orig = one(rows("replication_means"),**key,density=density)
                check(abs(float(orig["mean"])-values[i]) < 1e-12,"Assignment endpoints")
            exchange.append([v,"Linkage" if method=="linkage" else "+ TGN",
                f"{expect:.3f}",f"{100*p0:.1f}",*[f"{x:.3f}" for x in values[1:]]])
    content.append(tex("ExchangeRows", exchange))
    return "\n".join(content)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    payload = itemise().encode()
    dest = OUT / "follow.tex"
    if not args.check:
        dest.write_bytes(payload)
    check(dest.read_bytes() == payload, "Stale follow-up tables")
    print("Verified age, retention, static, generalization, mixed and replication tables.")


if __name__ == "__main__":
    main()
