"""Reconstruct pinned authentication text exports in memory with an exclusion ledger."""

import csv
import io
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

os.environ["POLARS_MAX_THREADS"] = "2"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from research.atlas_unraveled import fetch  # noqa: E402
from results_final_delivery.unraveled_shadow import adapter as a  # noqa: E402

check = fetch.check
LOCK = "989b27559c4967710a0c1c3e2eae74692f4e242633302dbdc80099e8e74854c6"
ADAPTER = "6a5506d34afbb66c5daddebafbddff8eb2ab1da1feb97bd12d1215662dcdc58e"
MAPPING = "6df57219d6b6570f06753d47c06a128887c0e548744ca26acb3e41d6366ddc65"
ADDED = {"Windows-09", "Windows-10", "Windows-11"}
EXCLUSIONS = (
    "not_candidate",
    "malformed",
    "stage_missing",
    "stage_conflict",
    "no_endpoint",
    "eligible",
)


def plan():
    data = (HERE / "design.json").read_bytes()
    check(fetch.sha(data) == LOCK, "Study plan changed")
    check(fetch.sha(Path(a.__file__).read_bytes()) == ADAPTER, "Adapter changed")
    source = ROOT / "results_final_delivery"
    check(
        fetch.sha((source / "real_shadow_workload/workload.py").read_bytes()) == MAPPING,
        "Category map",
    )
    design = json.loads(data)
    check(
        fetch.sha((source / "unraveled_shadow/PLAN.md").read_bytes()) == design["original_plan"],
        "Original plan",
    )
    check(design["sources"] == fetch.SOURCES, "Inventory")
    return design


def annotation(line):
    parts = line.rstrip().rsplit(",", 4)
    if (
        len(parts) == 5
        and parts[-2].strip().casefold() in {"benign", "detected", "mitigated"}
        and parts[-1].strip().casefold() in {"none", "ah", "sh", "apt"}
    ):
        return parts[1:]
    return None


def parse(row, kind, cap, missing=None):
    """Return one exclusion reason, form, normalized stage and stripped observation."""
    form = ""
    if kind == "auth":
        if not a.SSH.match(",".join(row).strip()):
            return "not_candidate", form, "", None
        if len(row) < 5:
            return "stage_missing", form, "", None
        form = "trailing"
        stage = row[-3].strip().casefold()
        item = a.ssh(row, cap)
    else:
        if (
            len(row) < 4
            or row[2].strip().casefold() != "microsoft-windows-security-auditing"
            or row[3].strip() not in {"4624", "4625"}
        ):
            return "not_candidate", form, "", None
        if len(row) not in (6, 10):
            return "malformed", form, "", None
        lines = row[5].splitlines()
        embedded = annotation(lines[0]) if lines else None
        external = row[-4:] if len(row) == 10 else None
        if not (external or embedded):
            return "stage_missing", form, "", None
        form = "both" if external and embedded else ("trailing" if external else "inline")
        labels = external or embedded
        stage = labels[1].strip().casefold()
        # Recognize injected labels on later lines only for checking and stripping.
        # They cannot stand in for an absent primary stage.
        clean = []
        alternate = False
        for line in lines:
            suffix = annotation(line) if line.count(",") >= 4 else None
            if suffix:
                if suffix[1].strip().casefold() != stage:
                    return "stage_conflict", form, "", None
                alternate |= suffix != labels
                line = line.rstrip().rsplit(",", 4)[0]
            clean.append(line.rstrip())
        clean_row = [*row[:5], "\n".join(clean), *labels] if alternate else row
        item = a.windows(clean_row, cap)
    if stage in a.DISALLOWED:
        return "stage_missing", form, "", None
    if item is None:
        # Keep an exclusion-only fingerprint in memory, never create a source
        # token or a message for scoring. Count overlapping role copies here too.
        if missing is not None:
            if kind == "windows":
                stamp = row[1].strip()
                key = stamp + "|" + row[3].strip() + "|" + "\n".join(clean)
                success = row[3].strip() == "4624"
            else:
                key = ",".join(row[:-4]).strip()
                match = a.SSH.match(key)
                check(match is not None, "SSH observation")
                stamp = match[1]
                success = match[2] == "Accepted"
            missing.append(
                dict(
                    fingerprint=fetch.sha(key.encode()),
                    timestamp=stamp,
                    stage=stage,
                    label=int(stage == "lateral movement"),
                    from_address=False,
                    success=success,
                )
            )
        return "no_endpoint", form, stage, None
    check(item["label"] == int(stage == "lateral movement"), "Stage mapping")
    if item["source_host"] == item["destination_host"]:
        scope = "local"
    elif item["source_evidence"] == "explicit_address":
        scope = "explicit_distinct"
    else:
        scope = "unresolved"
    item.update(
        scope=scope, stage=stage, from_address=item["source_evidence"] == "explicit_address"
    )
    return "eligible", form, stage, item


def read_file(directory, meta, path):
    check(fetch.sha(path.encode()) == meta["path_sha256"], "Source path")
    cap = path.split("/")[-1].split("-")[0].replace("_", ".")
    file = directory / (meta["git_blob"] + ".log")
    check(file.resolve().parent == directory, "File location")
    data = fetch.verified(file.read_bytes(), meta)
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        encoding = "utf-16"
    else:
        try:
            data.decode("utf-8-sig")
            encoding = "utf-8-sig"
        except UnicodeDecodeError:
            encoding = "latin1"
    csv.field_size_limit(12 << 20)
    reader = csv.reader(io.TextIOWrapper(io.BytesIO(data), encoding=encoding, newline=""))
    check(
        next(reader)[-4:] == ["Activity", "Stage", "DefenderResponse", "Signature"],
        "Annotation header",
    )
    counts, logins = Counter(), Counter()
    records = []
    missing = []
    for row in reader:
        if meta["source"] == "windows" and len(row) > 3 and row[3] in ("4624", "4625"):
            logins[row[3]] += 1
        reason, form, stage, item = parse(row, meta["source"], cap, missing)
        counts[reason] += 1
        if reason == "stage_missing" and meta["source"] == "windows":
            counts["missing_" + row[3].strip()] += 1
        if form:
            counts[form] += 1
        if reason == "no_endpoint" and stage == "lateral movement":
            counts["excluded_tags"] += 1
        if item is not None:
            records.append(item)
            counts["tags"] += item["label"]
            counts["from_address"] += int(item["source_evidence"] == "explicit_address")
    rows = sum(counts[k] for k in EXCLUSIONS)
    check(
        rows == meta["csv_records"] and logins == meta["windows_login_id_counts"],
        "Source record counts",
    )
    stats = dict(
        cohort=meta["cohort"],
        part=meta["part"],
        records=rows,
        **{
            k: counts[k]
            for k in (
                *EXCLUSIONS,
                "tags",
                "excluded_tags",
                "from_address",
                "missing_4624",
                "missing_4625",
                "inline",
                "trailing",
                "both",
            )
        },
    )
    check(len(missing) == stats["no_endpoint"], "Missing source count")
    return records, stats, missing


def consolidate(batches):
    """Match occurrences across roles and preserve repeated rows within a role."""
    groups = defaultdict(list)
    for batch in batches:
        seen = Counter()
        for event in batch:
            fingerprint = event["fingerprint"]
            groups[fingerprint, seen[fingerprint]].append(event)
            seen[fingerprint] += 1
    kept = []
    removed = Counter()
    for copies in groups.values():
        if len({e["stage"] for e in copies}) > 1:
            removed["conflict_keys"] += 1
            removed["conflict_rows"] += len(copies)
            removed["conflict_tags"] += sum(e["label"] for e in copies)
            removed["conflict_addresses"] += sum(e["from_address"] for e in copies)
            continue
        check(all(copies[0] == other for other in copies), "Unexplained export disagreement")
        removed["duplicate_rows"] += len(copies) - 1
        removed["duplicate_tags"] += sum(e["label"] for e in copies[1:])
        removed["duplicate_addresses"] += sum(e["from_address"] for e in copies[1:])
        kept.append(copies[0])
    fields = (
        "duplicate_rows",
        "duplicate_tags",
        "duplicate_addresses",
        "conflict_keys",
        "conflict_rows",
        "conflict_tags",
        "conflict_addresses",
    )
    return sorted(kept, key=lambda e: (e["timestamp"], e["fingerprint"])), {
        k: removed[k] for k in fields
    }


def load(folder):
    directory = fetch.private(folder)
    design = plan()
    index = json.loads((directory / "paths.json").read_bytes())
    manifest = fetch.manifest()
    check(len(index) == len(manifest["files"]) == 14, "Source scope")
    batches = defaultdict(list)
    absent = defaultdict(list)
    files = []
    for meta in manifest["files"]:
        events, stats, missing = read_file(directory, meta, index[meta["git_blob"]])
        batches[meta["cohort"]].append(events)
        absent[meta["cohort"]].append(missing)
        files.append(stats)
    check(list(batches) == design["cohorts"], "Capture clocks")
    clocks = {}
    cohorts = []
    for name, group in batches.items():
        events, removed = consolidate(group)
        excluded, eliminated = consolidate(absent[name])
        check(
            {e["fingerprint"] for e in excluded}.isdisjoint(e["fingerprint"] for e in events),
            "Conflicting endpoint availability",
        )
        clocks[name] = events
        cohorts.append(
            dict(
                cohort=name,
                files=len(group),
                **removed,
                events=len(events),
                tags=sum(e["label"] for e in events),
                from_address=sum(e["from_address"] for e in events),
                distinct_seconds=len({e["timestamp"] for e in events}),
                missing_duplicates=eliminated["duplicate_rows"],
                missing_duplicate_tags=eliminated["duplicate_tags"],
                missing_conflict_rows=eliminated["conflict_rows"],
                missing_conflict_tags=eliminated["conflict_tags"],
                missing_events=len(excluded),
                missing_tags=sum(e["label"] for e in excluded),
                missing_success_tags=sum(e["label"] for e in excluded if e["success"]),
            )
        )
    return files, cohorts, clocks
