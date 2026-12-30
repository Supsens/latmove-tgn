"""Batch review of de-identified sign-ins with optional directed flow completions."""

import argparse
import json
import os
import sys
from pathlib import Path

from inference import (
    MASKS,
    MAX_INPUT,
    MODEL_HASH,
    Invalid,
    decision,
    load_model,
    parse,
    read_file,
    replay,
    require,
)
from linkage import queue

MASK_LABELS = {
    "noSource": "source history",
    "noDestination": "destination history",
    "noFlow": "flows",
}
TERM_LABELS = {
    "log_gap": "step timing",
    "log_relay_competition": "other relay traffic",
    "log_extensions": "possible extensions",
    "same_types": "matching sign-in types",
    "log_type_extensions": "same-type extensions",
}


def evidence(events, rows, model):
    hosts = {}
    for row in sorted(rows, key=lambda r: r["id"]):
        for k in ("source", "destination"):
            hosts.setdefault(row[k], f"H{len(hosts) + 1:04d}")
    unknown = {"auth": {}, "logon": {}}

    def category(e, key):
        name = e[key].strip().lower()
        if name in model[key]:
            return name
        aliases = unknown[key]
        return aliases.setdefault(name, f"unknown-{len(aliases) + 1:04d}")

    def context(side, e):
        return [dict(**msg, age=e["time"] - events[msg["id"]]["time"]) for msg in side]

    output = {}
    for i, e in events.items():
        masks = {
            mask: dict(score=e[mask], change=e[mask] - e["score"], alert=decision(model, e[mask]))
            for mask in MASKS[1:]
        }
        output[i] = dict(
            time=e["time"],
            source=hosts[e["source"]],
            destination=hosts[e["destination"]],
            auth=category(e, "auth"),
            logon=category(e, "logon"),
            success=e["success"],
            history={
                k: context(side, e)
                for k, side in zip(("source", "destination"), e["history"], strict=True)
            },
            flows={k: e[k] for k in ("count", "bytes", "tcp", "udp", "recentFlows")},
            score=e["score"],
            alert=e["alert"],
            masks=masks,
        )
    return output


def review(data, name="sampled", *, paths=20, reads=None, short=False):
    require(1 <= paths <= 80 and (reads is None or 1 <= reads <= 80), "Use a budget from 1 to 80.")
    rows = parse(data)
    model = load_model(name)
    events = replay(rows, model)
    q = queue(events, model, short, paths, reads)
    items = evidence(events, rows, model)
    order = sorted(events, key=lambda i: -events[i]["score"])
    return dict(
        schema=1,
        model=dict(
            name=name,
            operator=">=" if model["inclusive"] else ">",
            threshold=model["threshold"],
            checkpointSHA256=model["sha"],
            bundleSHA256=MODEL_HASH,
            continuousSHA256=model.get("continuousHash"),
        ),
        summary=dict(
            signIns=len(items),
            flows=len(rows) - len(items),
            alerts=sum(e["alert"] for e in items.values()),
            emptyHistory=sum(not any(e["history"]) for e in events.values()),
            unknownTypes=sum(
                any(e[k].startswith("unknown-") for k in ("auth", "logon")) for e in items.values()
            ),
        ),
        scoreOrder=order,
        events=items,
        queue=q,
    )


def mask_summary(e):
    changes = e["masks"]
    choice = max(changes, key=lambda m: abs(changes[m]["change"]))
    x = changes[choice]
    if x["change"] == 0:
        return "no change"
    status = " (decision flips)" if x["alert"] != e["alert"] else ""
    return f"{MASK_LABELS[choice]} {x['change']:+.3g}{status}"


def event_detail(i, e):
    def history(key):
        slots = e["history"][key]
        if not slots:
            return f"- No earlier sign-ins at the {key}."
        rows = ", ".join(f"{p['id']} ({p['age']} s earlier)" for p in slots)
        return f"- The {key} history contains {rows}."

    masks = ", ".join(
        f"{MASK_LABELS[k]} {m['score']:.6g} ({'alert' if m['alert'] else 'no alert'})"
        for k, m in e["masks"].items()
    )
    return [
        "",
        f"**Evidence for {i}**",
        "",
        f"- The {e['auth']} / {e['logon']} sign-in "
        f"{'succeeded' if e['success'] else 'failed'}. Matching directed flows account for "
        f"{e['flows']['bytes']:,} bytes.",
        history("source"),
        history("destination"),
        f"- Removing each input group separately gives {masks}.",
    ]


def report(result):
    model, s, q = result["model"], result["summary"], result["queue"]
    events = result["events"]

    def count(n, word):
        return f"{n} {word}" + ("" if n == 1 else "s")

    lines = [
        "# Local sign-in review",
        "",
        f"**{count(s['alerts'], 'alert')}** across {count(s['signIns'], 'sign-in')} "
        f"and {count(s['flows'], 'flow record')}. "
        f"{count(s['emptyHistory'], 'sign-in')} had no prior endpoint history. "
        f"{s['unknownTypes']} had an unrecognized authentication or logon type.",
        "",
        f"The {model['name']} model flags an event when its unrounded score "
        f"{model['operator']} {model['threshold']}. Scores are research signals. "
        "These signals cannot confirm or rule out an incident.",
        "",
        "## Highest-scoring sign-ins",
        "",
        "Record numbers count nonblank input rows including flows. H codes identify hosts "
        "within this file. Prior counts show earlier sign-ins retained for each endpoint. "
        "The last column shows the largest change when one input group is removed, "
        "relative to the full score.",
        "",
        "| Record | Second | Route | Outcome | Score | Alert | Prior (from / to) | "
        "Flows | Removed group and change |",
        "|---|---:|---|---|---:|---|---|---:|---|",
    ]
    for i in result["scoreOrder"][:10]:
        e = events[i]
        h = e["history"]
        lines.append(
            f"| {i} | {e['time']} | {e['source']} → {e['destination']} | "
            f"{'success' if e['success'] else 'failure'} | {e['score']:.6g} | "
            f"{'yes' if e['alert'] else 'no'} | {len(h['source'])} / {len(h['destination'])} | "
            f"{e['flows']['count']} | {mask_summary(e)} |"
        )
    top = result["scoreOrder"][0]
    lines += event_detail(top, events[top])
    lines += ["", "## Candidate paths", ""]
    if q["status"] != "complete":
        lines += [
            "**Path ranking unavailable.** This batch exceeds the exhaustive search limits. "
            "All events were scored. A shorter interval changes histories and candidates."
        ]
    else:
        scope = (
            "two or three successful sign-ins" if q["scope"] == "short" else "two to five attempts"
        )
        unit, limit = next(iter(q["budget"].items()))
        lines += [
            f"Selected {len(q['items'])} of {count(q['candidates'], 'candidate')} "
            f"with {scope}, using {count(q['reads'], 'step read')} under a budget of "
            f"{count(limit, unit[:-1])}. "
            "Each step follows the prior one within 1,800 seconds. The offline Linkage model uses "
            "timing, types and competing traffic across the batch. "
            "Event alerts do not affect its ranking."
        ]
        if q["items"]:
            lines += [
                "",
                "The largest term is a signed contribution to the ranking margin. "
                "A margin is not an incident probability.",
                "",
                "| Rank | Records in time order | Span (s) | Alerts | Margin | Largest term |",
                "|---:|---|---:|---:|---:|---|",
            ]
            for p in q["items"][:10]:
                terms = p["contributions"]
                key = max(terms, key=lambda k: abs(terms[k]))
                lines.append(
                    f"| {p['rank']} | {' → '.join(p['steps'])} | {p['seconds']} | "
                    f"{p['alerts']} | {p['margin']:+.4f} | {TERM_LABELS[key]} {terms[key]:+.4f} |"
                )
        elif q["candidates"]:
            lines += [
                "",
                "The first candidate exceeds the read budget. Lower ranks were not substituted.",
            ]
    lines += [
        "",
        "## Interpreting the review",
        "",
        "This file starts with empty history. Equal-second sign-ins never see each other. "
        "Only matching directed flows that ended in the preceding 1,800 seconds count. "
        "Removing inputs measures sensitivity and cannot establish cause.",
        "",
        "Check the original rows for expected activity before drawing conclusions. "
        "Tables show up to ten entries each. The file review.json includes every sign-in, "
        "prior record IDs, mask results and the full selected queue.",
    ]
    return "\n".join(lines) + "\n"


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid("Invalid arguments. Run review.py --help for usage.")


def local(value):
    name = str(value).replace("\\", "/")
    require(not name.startswith("//") and "://" not in name, "Use local filesystem paths.")
    path = Path(value)
    if os.name == "nt":
        reserved = (
            os.path.isreserved(path) if hasattr(os.path, "isreserved") else path.is_reserved()
        )
        require(
            not reserved and ":" not in name[len(path.drive) :],
            "Use local filesystem paths.",
        )
    return path


def main(argv=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("input", help="Local UTF-8 JSON Lines file")
    parser.add_argument("--out", required=True, help="New directory under an existing local parent")
    parser.add_argument("--model", choices=("sampled", "continuous"), default="sampled")
    parser.add_argument(
        "--short", action="store_true", help="Require two or three successful sign-ins per path"
    )
    budget = parser.add_mutually_exclusive_group()
    budget.add_argument("--paths", type=int, default=20, help="Top 1 to 80 candidates (default 20)")
    budget.add_argument("--reads", type=int, help="Longest ranked prefix using 1 to 80 step reads")
    try:
        args = parser.parse_args(argv)
        out = local(args.out)
        data = read_file(local(args.input), MAX_INPUT)
        result = review(data, args.model, paths=args.paths, reads=args.reads, short=args.short)
        files = {
            "review.md": report(result),
            "review.json": json.dumps(result, indent=2, allow_nan=False) + "\n",
        }
        out.mkdir(mode=0o700)
        for name, content in files.items():
            with (out / name).open("xb") as stream:
                stream.write(content.encode("utf-8"))
    except Invalid as error:
        print(f"Invalid input. {error}", file=sys.stderr)
        return 2
    except FileExistsError:
        print("Destination already exists. Choose a new output directory.", file=sys.stderr)
        return 2
    except (OSError, ValueError):
        print(
            "Cannot read or write files. Check local paths. Output may be incomplete.",
            file=sys.stderr,
        )
        return 2
    print("Wrote review.md and review.json.")
    if result["queue"]["status"] != "complete":
        print("Search limit exceeded. Event results only.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
