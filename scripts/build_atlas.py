"""Build a network-independent, CSP-constrained Tracepoint Atlas document."""

import base64
import csv
import gzip
import hashlib
import io
import json
import re
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "demo/atlas"
OUT = ROOT / "delivery/atlas"
STUDY = ROOT / "research/tracepoint_atlas/results"
REP = ROOT / "research/atlas_replication"
SOURCES = {
    "STATIC": ROOT / "research/atlas_static/results/ledger.json.gz",
    "STATIC_MODELS": ROOT / "research/atlas_static/results/models.csv",
    "EXPOSURE": ROOT / "research/atlas_static/results/exposure.csv",
    "WITHHELD": ROOT / "research/atlas_novelty/results/ledger.json.gz",
    "TYPES": ROOT / "research/atlas_novelty/results/summary.csv",
    "SUPPORT": ROOT / "research/atlas_novelty/results/support.csv",
    "FUTURES": REP / "results/ledger.json.gz",
    "GENERATE": REP / "generation.py",
    "REPEATS": REP / "results/fits.csv",
    "MEANS": REP / "results/means.csv",
    "PAIRED": REP / "results/paired.csv",
    "COVER": REP / "results/coverage.csv",
    "ATLAS": STUDY / "atlas.json",
    "DECODE": ROOT / "research/atlas_decoder/results/view.json",
    "LINKS": ROOT / "research/atlas_decoder/results/ledger.json.gz",
    "LOGS": UI / "log1p.json",
    "AGES": ROOT / "research/atlas_retention/mechanism/browser.json",
    "WRITE": ROOT / "research/atlas_retention/results/summary.json",
    "STREAM": ROOT / "research/atlas_stream/summary.json",
    "ROUTE": ROOT / "research/atlas_route/summary.json",
    "COVERAGE": ROOT / "research/atlas_joint/exposure/coverage.json",
    "JOINT": ROOT / "research/atlas_joint/joint.json",
    "FAMILIES": ROOT / "research/atlas_families/results/families.json",
    "CONTEXT": ROOT / "research/atlas_families/results/context.json",
    "AUDIT": ROOT / "research/atlas_lanl/audit.json",
    "EXPORTED": ROOT / "research/atlas_unraveled/results/summary.json",
    "INTAKE": ROOT / "research/atlas_unraveled/results/cohorts.csv",
    "DISPOSITION": ROOT / "research/atlas_unraveled/results/files.csv",
    "PUBLIC": ROOT / "research/atlas_public/transfer.json",
    "LOCAL": STUDY / "local-model.json",
    "FULL": ROOT / "artifacts/observed-edition/path-model.json",
    "LANL": ROOT / "research/atlas_events/budget.json",
    "EXTERNAL": STUDY / "transfer.csv",
}


def b64(data):
    return base64.b64encode(data).decode("ascii")


def read(path):
    return path.read_text(encoding="utf-8")


def future_examples(data):
    """Re-create the same passive timelines the verifier regenerates offline."""
    pin = "423ba19c7004aef297f0958bfcee2860ce54d8c0f1c9244b0ad022421d72224f"
    if hashlib.sha256(SOURCES["GENERATE"].read_bytes().replace(b"\r\n", b"\n")).hexdigest() != pin:
        raise ValueError("Portable simulation generator drift")
    module = runpy.run_path(str(SOURCES["GENERATE"]))
    examples = {}
    for fixture, draws in data["draws"].items():
        frozen = data["definition"]["histories"][fixture]
        forecasts = []
        for draw in draws:
            meta, full, sparse = module["reproduce"](fixture, draw["draw"], frozen["offset"])
            if not all(draw[k] == v for k, v in meta.items()):
                raise ValueError("Simulation digest mismatch")
            rows = []
            truth = {}
            for i, e in full.items():
                rows.append(
                    [
                        e.timestamp,
                        e.source_host,
                        e.destination_host,
                        e.authentication_type,
                        e.logon_type,
                        e.success,
                    ]
                )
                if e.is_malicious:
                    truth.setdefault(e.path_id, []).append(i)
            scores = {}
            for density, stream in (("full", full), ("sparse", sparse)):
                record = draw[density]
                ids = json.dumps(list(stream), separators=(",", ":")).encode()
                if record["ids"] != hashlib.sha256(ids).hexdigest() or record["duplicates"]:
                    raise ValueError("Changed order or passive tie")
                scores[density] = {s: d["scores"] for s, d in record["seeds"].items()}
            forecasts.append(
                dict(
                    rows=rows,
                    truth=truth,
                    keep=list(meta["keep"].values()),
                    scores=scores,
                    sha256=meta["csv_sha256"],
                )
            )
        params = {}
        for seed, fit in frozen["fits"].items():
            rule = fit["rule"]
            params[seed] = dict(
                models=fit["models"],
                threshold=rule["threshold"],
                inclusive=rule["threshold_semantics"] == "inclusive",
            )
        examples[fixture] = dict(offset=frozen["offset"], draws=forecasts, params=params)
    return examples


def controls(archive, static):
    """Retain event-level evidence for published test paths, without account fields."""
    result = {}
    for fixture in ("v1", "v2"):
        source = archive[fixture]["csv"] if static else archive["csv"][fixture]
        test = {
            str(i): row
            for i, row in enumerate(csv.DictReader(io.StringIO(source)))
            if int(row["timestamp"]) >= 147600
        }
        output = result[fixture] = {}

        def collect(key, rule, ids, scores, paths, test=test, output=output):
            tagged = {}
            for i, score in zip(ids, scores, strict=True):
                e = test[i]
                if e["is_malicious"] == "1":
                    tagged[e["event_id"]] = score
            output[key] = dict(
                threshold=rule["threshold"],
                inclusive=rule["threshold_semantics"] == "inclusive",
                scores=tagged,
                paths=[[test[str(i)]["event_id"] for i in p] for p in paths],
            )

        if static:
            for arm, seeds in archive[fixture]["fits"].items():
                for seed, fit in seeds.items():
                    for family, cell in fit["families"].items():
                        ids = [
                            i
                            for i, e in test.items()
                            if e["is_malicious"] == "0" or e["technique"] == family
                        ]
                        collect(
                            f"{arm}/{seed}/{family}",
                            fit["rule"],
                            ids,
                            cell["scores"],
                            cell["paths"],
                        )
        else:
            for fit in archive["fits"]:
                name, arm, pair, seed = fit["key"]
                if name != fixture:
                    continue
                for model in ("TGN", "XGBoost"):
                    cell = fit[model]
                    collect(
                        f"{model}/{arm}/{pair}/{seed}",
                        cell["rule"],
                        test,
                        cell["test"],
                        cell["paths"],
                    )
    return result


def extended_transfer(tables):
    previous = next(site for site in tables["PUBLIC"]["sites"] if site["id"] == "unraveled")
    tables["PUBLIC"]["previousTen"] = previous.copy()
    all_files = next(item for item in tables["EXPORTED"] if item["scope"] == "all")
    n, p = all_files["events"], all_files["tags"]
    if (n, p) != (3448, 27):
        raise ValueError("Expanded scope changed")
    models = []
    for old in previous["models"]:
        runs = []
        for r in old["runs"]:
            name = old["id"] + "-" + str(r["seed"])
            case = next(f for f in all_files["fits"] if f["fit"] == name)
            k, t = case["alerts"], case["hits"]
            runs.append(
                dict(
                    seed=r["seed"],
                    threshold=r["threshold"],
                    operator=r["operator"],
                    ap=case["ap"],
                    recall=t / p,
                    f1=(2 * t) / (k + p),
                    fpr=(k - t) / (n - p),
                    alerts=k,
                    tp=t,
                    fp=k - t,
                    fn=p - t,
                    tn=n - p - k + t,
                )
            )
        item = dict(id=old["id"], runs=runs)
        for key in ("ap", "f1", "recall", "fpr", "alerts", "tp", "fp", "fn", "tn"):
            values = [r[key] for r in runs]
            item[key] = sum(values) / len(values)
            item[key + "Min"], item[key + "Max"] = min(values), max(values)
        models.append(item)
    previous.update(
        url="https://gitlab.com/asu22/unraveled/-/tree/d2ea90055d82fa448ab20588a13e3ec8bfd74816",
        scope="Semi-synthetic. All 14 authentication exports, 12 host-local timelines.",
        events=n,
        positives=p,
        streams=12,
        models=models,
    )


def parse_number(v):
    if re.fullmatch(r"-?\d+", v):
        return int(v)
    try:
        return float(v)
    except ValueError:
        return v


def build(output=OUT / "Tracepoint-Atlas.html"):
    tables, fingerprints = {}, {}
    for name, path in SOURCES.items():
        raw = path.read_bytes()
        fingerprints[path.relative_to(ROOT).as_posix()] = hashlib.sha256(raw).hexdigest()
        if name == "GENERATE":
            continue
        if name in ("STATIC", "WITHHELD"):
            tables[name] = controls(json.loads(gzip.decompress(raw)), name == "STATIC")
        elif name == "FUTURES":
            tables[name] = future_examples(json.loads(gzip.decompress(raw)))
        elif name == "LINKS":
            # Embed only the learned parameters. Raw ledgers and reference
            # labels are never consulted during candidate construction.
            content = json.loads(gzip.decompress(raw))
            for fixture, data in content.items():
                for seed, fit in data["fits"].items():
                    tables["DECODE"]["fixtures"][fixture]["runs"][seed]["models"] = fit["models"]
        elif path.suffix == ".csv":
            rows = csv.DictReader(raw.decode("utf-8").splitlines())
            tables[name] = [{k: parse_number(v) for k, v in r.items()} for r in rows]
        else:
            tables[name] = json.loads(raw)
    extended_transfer(tables)
    tables["EXTERNAL"].sort(key=lambda row: row["shard"])
    tables["DIGESTS"] = fingerprints
    payload = b64(
        gzip.compress(json.dumps(tables, separators=(",", ":"), allow_nan=False).encode(), mtime=0)
    )
    sources = [ROOT / "demo/ops-console/icons.mjs"]
    sources.extend(
        UI / f"{s}.mjs"
        for s in (
            "scoring",
            "temporal",
            "linkage",
            "futures",
            "queue",
            "recurrence",
            "ui",
            "explorer",
            "events",
            "transfer",
            "inspection",
            "comparison",
            "investigation",
            "localpaths",
            "coverage",
            "restoration",
            "lab",
            "main",
        )
    )
    # All modules expose named declarations only. Keep one audited inline module for file://.
    script = "\n".join(re.sub(r"^export ", "", read(p), flags=re.M) for p in sources)
    if "</script" in script.lower():
        raise ValueError("Unsafe script delimiter")
    digest = b64(hashlib.sha256(script.encode()).digest())
    css = "/* " + read(UI / "OFL.txt") + " */\n"
    for family, font in (("AtlasSans", "geist-latin"), ("AtlasMono", "geist-mono-latin")):
        data = b64((UI / f"{font}.woff2").read_bytes())
        css += (
            f"@font-face{{font-family:{family};font-weight:100 900;font-display:swap;"
            f"src:url(data:font/woff2;base64,{data}) format('woff2')}}\n"
        )
    css += (
        read(UI / "atlas.css")
        + "\n"
        + read(UI / "responsive.css")
        + "\n"
        + read(UI / "investigation.css")
        + "\n"
        + read(UI / "evidence.css")
        + "\n"
        + read(UI / "queue.css")
        + "\n"
        + read(UI / "futures.css")
        + "\n"
        + read(UI / "comparison.css")
        + "\n"
        + read(UI / "recurrence.css")
    )
    favicon = b64((ROOT / "demo/ops-console/mark.svg").read_bytes())
    policy = (
        f"default-src 'none'; script-src 'sha256-{digest}'; style-src 'unsafe-inline'; "
        "img-src data:; font-src data:; base-uri 'none'; form-action 'none'"
    )
    fallback = "Enable JavaScript to use the offline workstation."
    toast = '<div id="toast" hidden role="status"></div>'
    html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{policy}">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Tracepoint Atlas</title>
<link rel="icon" href="data:image/svg+xml;base64,{favicon}"><style>{css}</style></head>
<body><header><div id="top"></div></header>
<aside id="guide" aria-live="polite" hidden></aside>
<main id="main">Opening the local evidence…<noscript>{fallback}</noscript></main>
<footer>Tracepoint Atlas · Team 05 · Offline research prototype</footer>
<dialog id="modal" aria-labelledby="modal-title"></dialog>{toast}
<script type="application/octet-stream" id="payload">{payload}</script>
<script type="module">{script}</script></body></html>
"""
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf-8", newline="\n")
    print(f"Built {output.name} ({output.stat().st_size:,} bytes)")


if __name__ == "__main__":
    build()
