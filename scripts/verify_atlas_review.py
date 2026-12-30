"""Verify an extracted Tracepoint Atlas review kit offline with Python 3.11+."""

import argparse
import base64
import csv
import gzip
import hashlib
import json
import os
import re
import runpy
import shutil
import stat
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath
from zipfile import BadZipFile, ZipFile

ROOT = Path(__file__).resolve().parents[1]
APP = "delivery/atlas/"
HTML = APP + "Tracepoint-Atlas.html"
PAPER = APP + "Tracepoint-LaTeX.zip"
FINAL = {PAPER, APP + "Tracepoint.pdf", APP + "README.md", APP + "QA.md"}
MANIFEST = "SHA256SUMS.txt"
PYTHON = [sys.executable, "-B", "-E", "-S", "-X", "utf8"]

# Name the evidence explicitly. Never collect an entire checkout, training run or data folder.
DIRECTORIES = {
    "scripts": "build_atlas.py package_atlas_review.py verify_atlas_review.py",
    "demo/ops-console": "icons.mjs mark.svg",
    "artifacts/observed-edition": "path-model.json",
    "demo/atlas": """
        log1p.json linkage.mjs queue.mjs queue.css check-linkage.mjs
        futures.mjs futures.css check-futures.mjs
        comparison.mjs comparison.css check-comparison.mjs transfer.mjs
        recurrence.mjs recurrence.css check-recurrence.mjs
        atlas.css evidence.css investigation.css responsive.css geist-latin.woff2
        geist-mono-latin.woff2 OFL.txt check-local.mjs check-scoring.mjs check-temporal.mjs
        coverage.mjs events.mjs explorer.mjs inspection.mjs investigation.mjs lab.mjs
        localpaths.mjs main.mjs restoration.mjs scoring.mjs temporal.mjs ui.mjs
    """,
    "research/atlas_novelty/results": "SHA256SUMS",
    "research/atlas_replication": "PROTOCOL.sha256",
    "research/atlas_events": """
        README.md analyze.py test_analyze.py verify.py budget.csv budget.json common_ranks.csv
        current_only.csv overlap.csv prefix_workload.csv receipt.json source_control.csv
        source_hosts.csv tagged_ranks.csv
    """,
    "research/atlas_families": "README.md context.py replay.py report.py test_audit.py",
    "research/atlas_families/results": """
        cells.csv checksums.json context_cells.csv context_models.csv context.json families.csv
        families.json identity_diagnostic.csv models.csv principals.json references.csv seeds.csv
        v1.json.gz v2.json.gz
    """,
    "research/atlas_joint": """
        README.md export.py exposure.py joint.json train.py verify.py verify_exposure.py
        exposure/coverage.json exposure/exposed.json.gz
    """,
    "research/atlas_joint/results": """
        auth-42.npz auth-43.npz auth-44.npz joint-42.npz joint-43.npz joint-44.npz
        metrics.csv receipt.json test.parquet validation.parquet
    """,
    "research/atlas_lanl": """
        README.md audit.json audit.py coverage.csv historical_means.csv historical.csv
        models.csv receipt.json test_lanl.py verify.py
    """,
    "research/atlas_public": """
        README.md group_coverage.csv ranks.json.gz receipt.json runs.csv score.py
        test_transfer.py transfer.json verify.py
    """,
    "research/atlas_review": "datasets.md literature.md validity.md",
    "research/atlas_route": "README.md build.py ledger.csv summary.json verify.py",
    "research/atlas_stream": """
        README.md context.csv counts.csv inputs.json queues.csv receipt.json replay.py
        summary.json test_stream.py verify.py
    """,
    "research/atlas_stress": """
        README.md study.py verify.py results/draws.csv.gz results/families.csv
        results/paired.csv results/summary.csv
    """,
    "research/tracepoint_atlas": """
        README.md build.py evidence.py models.py test_atlas.py ties.py transfer.py verify.py
    """,
    "research/tracepoint_atlas/results": """
        atlas.json blocks.csv curves.csv cycles.csv local-model.json paired.csv summary.json
        ties.csv timing.csv transfer_blocks.csv transfer.csv
    """,
}
REQUIRED = {f"{d}/{f}" for d, files in DIRECTORIES.items() for f in files.split()} | {HTML}
FOLLOW_UPS = (
    "research/atlas_continuous/",
    "research/atlas_factorial/",
    "research/atlas_unraveled/",
    "research/atlas_competition/",
    "research/atlas_writes/",
    "research/atlas_decoder/",
    "research/atlas_retention/",
    "research/atlas_replication/",
    "research/atlas_external_history/",
    "research/atlas_static/",
    "research/atlas_novelty/",
)
TABLES = (".csv", ".json", ".csv.gz", ".json.gz")
OPTIONAL = {
    APP: (".md",),
    APP + "examples/": (".json", ".jsonl", ".ndjson", ".csv", ".txt", ".md"),
    APP + "screenshots/": (".png", ".jpg", ".jpeg", ".webp"),
    "demo/atlas/": (".mjs", ".css"),
    **{study: (".py", ".md", *TABLES) for study in FOLLOW_UPS},
    "research/atlas_factorial/results/": TABLES,
    "research/atlas_unraveled/results/": TABLES,
    "research/atlas_unraveled/retention/": (".py", ".md", *TABLES),
    "research/atlas_unraveled/retention/results/": TABLES,
    "research/atlas_competition/results/": TABLES,
    "research/atlas_writes/results/": TABLES,
    "research/atlas_continuous/results/": (*TABLES, ".npz"),
    "research/atlas_external_history/results/": TABLES,
    "research/atlas_static/results/": TABLES,
    "research/atlas_novelty/results/": TABLES,
    "research/atlas_decoder/results/": TABLES,
    "research/atlas_replication/results/": TABLES,
    "research/atlas_retention/results/": TABLES,
    "research/atlas_retention/mechanism/": (".py", ".md", *TABLES),
}
STUDIES = (
    "atlas_events/verify.py",
    "atlas_lanl/verify.py",
    "atlas_joint/verify.py",
    "atlas_joint/verify_exposure.py",
    "atlas_stream/verify.py",
    "atlas_public/verify.py",
    "atlas_route/verify.py",
    "atlas_families/test_audit.py",
    "atlas_stress/verify.py",
    "tracepoint_atlas/verify.py",
)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def safe_name(name):
    """One spelling on Unix and Windows, including when paths come from a ZIP."""
    for part in name.split("/"):
        require(
            re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_. -]*", part)
            and not part.endswith((" ", "."))
            and not re.fullmatch(r"(?i:con|prn|aux|nul|com\d|lpt\d)", part.split(".")[0]),
            f"Nonportable path {name!r}",
        )


def check_path(path):
    # Python 3.11 has no Path.is_junction. Reparse tags distinguish junctions from cloud files.
    info = path.lstat()
    require(
        not stat.S_ISLNK(info.st_mode)
        and getattr(info, "st_reparse_tag", 0) != 0xA0000003  # IO_REPARSE_TAG_MOUNT_POINT
        and (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)),
        f"Expected a regular file or directory at {path}",
    )


def optional(name, builder=""):
    directory, _, leaf = name.rpartition("/")
    if directory == "demo/atlas":
        # Include newly referenced inline modules but no stray scripts or unreviewed Node tests.
        target = leaf.removesuffix(".mjs")
        if leaf.startswith("check-") or not re.search(
            r"""['"]""" + re.escape(target) + r"""['"]""", builder
        ):
            return False
    return bool(
        re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_. -]+", leaf)
        and leaf.endswith(OPTIONAL.get(directory + "/", ()))
    )


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def inventory(root, draft=False):
    manifest = root / MANIFEST
    check_path(manifest)
    names = {}
    for row in manifest.read_text(encoding="utf-8").splitlines():
        sha, sep, name = row.partition("  ")
        safe_name(name)
        require(sep and re.fullmatch("[0-9a-f]{64}", sha), f"Bad digest for {name}")
        require(name not in names, f"Duplicate entry {name}")
        names[name] = sha
    require(len({n.casefold() for n in names}) == len(names), "Case collision")
    required = REQUIRED | {"VERIFY.md"}
    if not draft:
        required.update(FINAL)
    for study in FOLLOW_UPS:
        if any(n.startswith(study) for n in names):
            required.update({study + "verify.py", study + "README.md"})
    missing = required - names.keys()
    require(not missing, f"Missing manifest entries {sorted(missing)}")
    check_path(root / "scripts")
    check_path(root / "scripts/build_atlas.py")
    builder = (root / "scripts/build_atlas.py").read_text(encoding="utf-8")
    for name in names.keys() - required - FINAL:
        require(optional(name, builder), f"Unexpected manifest entry {name}")
    directories = {str(p) for n in names for p in PurePosixPath(n).parents}
    seen = set()
    for directory, folders, files in os.walk(root, onerror=raise_io_error):
        for item in folders + files:
            path = Path(directory) / item
            name = path.relative_to(root).as_posix()
            check_path(path)
            if item in folders:
                require(name in directories, f"Unexpected directory {name}")
            elif name != MANIFEST:
                require(name in names, f"Unexpected file {name}")
                with path.open("rb") as stream:
                    actual = hashlib.file_digest(stream, "sha256").hexdigest()
                require(actual == names[name], f"SHA-256 mismatch for {name}")
                seen.add(name)
    require(seen == names.keys(), f"Missing files {sorted(names.keys() - seen)}")
    return names


def raise_io_error(error):
    raise error


def run(command, cwd):
    script = next(arg for arg in command if arg.endswith((".py", ".mjs")))
    print(f"Checking {script} in {cwd.name}", flush=True)
    subprocess.run(command, cwd=cwd, check=True)


def verify_paper(root, names, temp):
    """Check the paper snapshot against the actual study files where both are supplied."""
    if APP + "Tracepoint.pdf" in names:
        pdf = (root / APP / "Tracepoint.pdf").read_bytes()
        require(pdf.startswith(b"%PDF-") and pdf.rstrip().endswith(b"%%EOF"), "Incomplete PDF")
    if PAPER not in names:
        return
    out = temp / "paper"
    with ZipFile(root / PAPER) as archive:
        for entry in paper_files(archive):
            path = out / entry.filename
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(archive.read(entry))
    require((out / "main.tex").is_file(), "Missing paper main.tex")
    count = 0
    for row in json.loads((out / "evidence/sources.json").read_bytes()).values():
        source = row["source"]
        if source in names:
            require(names[source] == row["sha256"], f"Paper differs from kit for {source}")
            count += 1
    require(count > 0, "Paper does not reference any bundled evidence")
    print(f"Matched {count} paper inputs to the kit.")
    run([*PYTHON, "checks.py"], out)


def paper_files(archive):
    require(sum(f.file_size for f in archive.infolist()) <= 100_000_000, "Oversize LaTeX ZIP")
    allowed = (
        ".tex",
        ".cls",
        ".sty",
        ".bib",
        ".bst",
        ".pdf",
        ".png",
        ".md",
        ".txt",
        ".py",
        ".json",
        ".csv",
        ".json.gz",
        ".csv.gz",
        ".npz",
    )
    seen = set()
    for entry in archive.infolist():
        name = entry.filename.removesuffix("/")
        safe_name(name)
        require(name.casefold() not in seen, f"Duplicate LaTeX member {name}")
        seen.add(name.casefold())
        require(not stat.S_ISLNK(entry.external_attr >> 16), f"Link in paper {name}")
        if not entry.is_dir():
            require(name.endswith(allowed), f"Unexpected LaTeX file {name}")
            yield entry


def check_paired(root):
    """Compare the visible review lists directly, without relying on the displayed totals."""
    folder = root / "research/tracepoint_atlas/results"
    data = json.loads((folder / "atlas.json").read_bytes())
    blocks = defaultdict(list)
    for capture in data["captures"]:
        for block in capture["blocks"]:
            blocks[capture["id"]].append(block)
            if block["cycle"] is not None:
                blocks["replication"].append(block)

    def selected(pairs, arm, cap, k):
        slot = data["caps"].index(int(cap))
        return {p["id"] for p in pairs if 0 < (p["ranks"][arm][slot] or 0) <= k}

    seen = set()
    with (folder / "paired.csv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            key = tuple(row.pop(f) for f in ("capture", "a", "cap_a", "b", "cap_b", "k"))
            group, a, ca, b, cb, budget = key
            require(group in blocks and key not in seen, f"Invalid comparison {key}")
            seen.add(key)
            n = Counter()
            for block in blocks[group]:
                pairs = block["pairs"]
                truth = {p["id"] for p in pairs if p["truth"]}
                left = selected(pairs, a, ca, int(budget))
                right = selected(pairs, b, cb, int(budget))
                n["overlap"] += len(left & right)
                n["common_hits"] += len(left & right & truth)
                n["a_only"] += len((left - right) & truth)
                n["b_only"] += len((right - left) & truth)
                change = len(left & truth) - len(right & truth)
                n["delta"] += change
                n["wins" if change > 0 else "losses" if change < 0 else "ties"] += 1
            require(n == Counter({k: int(v) for k, v in row.items()}), f"Paired mismatch {key}")
    require(len(seen) == 780, "Incomplete paired laboratory study")
    print("Recalculated 780 laboratory comparisons from the paired review queues.")


def check_transfer(root):
    """Reconstruct RPC workload totals from the portable per-block ledger."""
    folder = root / "research/tracepoint_atlas/results"
    totals = defaultdict(Counter)
    seen = set()
    with (folder / "transfer_blocks.csv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            key = tuple(row.pop(k) for k in ("shard", "arm", "cap", "k"))
            block = key, row.pop("block")
            require(block not in seen, f"Duplicate transfer block {block}")
            seen.add(block)
            n = {k: int(v) for k, v in row.items()}
            require(
                n["hits"] + n["ambiguous"] <= n["reviews"] <= int(key[-1])
                and n["hits"] <= n["represented"] <= n["generated"] == n["refs"]
                and (key[2] == "0" or n["routes"] == n["reviews"]),
                f"Invalid counts in transfer block {block}",
            )
            totals[key].update(n)
    require(len(seen) == 2000 and len(totals) == 200, "Incomplete RPC inventory")
    with (folder / "transfer.csv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            key = tuple(row.pop(k) for k in ("shard", "arm", "cap", "k"))
            require(
                totals.pop(key, None) == {k: int(v) for k, v in row.items()},
                f"Incorrect transfer total {key}",
            )
    require(not totals, "Missing transfer totals")
    print("Recalculated 200 public RPC totals from 2,000 block rows.")


def unpack_html(raw):
    # gzip headers and compression differ across Python versions and platforms.
    # Preserve all other bytes. Compare the exact uncompressed JSON, including its digests.
    prefix = b'<script type="application/octet-stream" id="payload">'
    head, marker, tail = raw.partition(prefix)
    payload, end, rest = tail.partition(b"</script>")
    require(marker and end and prefix not in rest, "Expected exactly one Atlas payload")
    return head, gzip.decompress(base64.b64decode(payload, validate=True)), rest


def check_html(root, temp):
    output = temp / "rebuilt.html"
    builder = runpy.run_path(str(root / "scripts/build_atlas.py"))
    builder["build"](output)
    rebuilt = output.read_bytes()
    shipped = (root / HTML).read_bytes()
    require(unpack_html(shipped) == unpack_html(rebuilt), "HTML rebuild differs from delivery")
    mode = "byte-identical" if shipped == rebuilt else "identical outside gzip encoding"
    print(f"Rebuilt workstation is {mode}.")


def verify(root, draft=False, node="auto"):
    require(sys.version_info >= (3, 11), "Use Python 3.11 or newer.")
    names = inventory(root, draft)
    print(f"Verified inventory and SHA-256 of {len(names)} files.")
    with tempfile.TemporaryDirectory(prefix="atlas check ") as work:
        temp = Path(work)
        verify_paper(root, names, temp)
        check_html(root, temp)
    studies = ["research/" + name for name in STUDIES]
    for study in FOLLOW_UPS:
        if study + "verify.py" in names:
            studies.append(study + "verify.py")
    if "research/atlas_retention/verify_mechanism.py" in names:
        studies.append("research/atlas_retention/verify_mechanism.py")
        run([*PYTHON, "make_browser.py", "--check"], root / "research/atlas_retention")
    for supplementary in (
        "research/atlas_replication/boundary.py",
        "research/atlas_unraveled/retention/verify.py",
    ):
        if supplementary in names:
            studies.append(supplementary)
    for name in studies:
        path = root / name
        run([*PYTHON, path.name], path.parent)
    check_paired(root)
    check_transfer(root)
    binary = shutil.which("node") if node != "off" else None
    if (
        binary
        and subprocess.run(
            [binary, "-e", "process.exit(globalThis.crypto?.subtle ? 0 : 1)"]
        ).returncode
    ):
        binary = None
    if binary:
        for path in sorted((root / "demo/atlas").glob("check-*.mjs")):
            run([binary, path.name], path.parent)
    else:
        require(node != "required", "A recent Node.js with Web Crypto is required")
        print("Skipped optional Node.js checks.")
    print("DRAFT checks passed. Release incomplete." if draft else "Atlas review kit verified.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", choices=("auto", "off", "required"), default="auto")
    parser.add_argument("--draft", action="store_true", help="Permit missing paper or guides")
    args = parser.parse_args()
    try:
        verify(ROOT, args.draft, args.node)
    except (ValueError, OSError, BadZipFile, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Verification failed. {error}\n")
