"""Build the offline review ZIP. Publish only after a clean extraction passes verification."""

import argparse
import gzip
import io
import posixpath
import re
import runpy
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import unquote
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile, ZipInfo

if __package__:
    from . import verify_atlas_review as kit
else:
    import verify_atlas_review as kit

ZIPNAME = "Tracepoint-Atlas-Review.zip"
LINK = re.compile(r"\[([^\]\n]+)\]\(([^)\n]+)\)")
USER_PATH = re.compile(rb"(?i)(?:[a-z]:[/\\]+(?:users|documents and settings)|/(?:home|Users))/")
PRIVATE = re.compile(
    rb"(?i)-----BEGIN [A-Z ]*PRIVATE KEY-----|(?:gh[pousr]_|github_pat_|sk-proj-)[\w-]{20,}"
    rb"|\bAKIA[A-Z0-9]{16}\b|(?:password|secret|api[_-]?key)[\"']?\s*[:=]\s*[\"'][^'\"\r\n]{6,}"
)


def guide(names, draft):
    links = {
        kit.HTML: "Open the offline workstation",
        kit.APP + "README.md": "Read the guide",
        kit.APP + "Tracepoint.pdf": "Read the paper",
        kit.PAPER: "Get the LaTeX sources",
        kit.APP + "QA.md": "Review the QA record",
    }
    actions = " · ".join(f"[{text}]({p})" for p, text in links.items() if p in names)
    edition = "Draft for testing" if draft else "Offline review kit"
    info = f"""# Tracepoint Atlas · {edition}

{actions}

Extract the entire ZIP to an empty directory. Keep the directory structure intact.
Open the HTML file directly in a current browser. The study data, two fonts and
application code are embedded in it. External publication links require internet access.

## Verify the extracted copy

Run this from the directory containing this guide using Python 3.11 or newer.
The checks require only the standard library and use temporary folders for generated files.

```sh
python -B scripts/verify_atlas_review.py{" --draft" if draft else ""}
```

Use `python3` if that is the command on your system. The verifier also runs the
JavaScript checks if Node.js is on PATH. Use `--node off` for a Python-only check
or `--node required` to insist on the JavaScript tests. Use a current Node.js release.
Any failed check returns a nonzero exit code. If unexpected files appear, try a fresh
extraction. Keep personal logs, exported reports and build output outside this directory.

The verifier checks the complete directory inventory against [SHA256SUMS.txt](SHA256SUMS.txt).
The manifest covers every regular file except itself. To authenticate a copy, compare
the ZIP digest with one obtained separately from a trusted publisher before running any code.
The enclosed manifest alone can detect accidental changes.

## Audit scope

* **Workstation** — The verifier rebuilds the HTML from [source](demo/atlas/) and
  [the builder](scripts/build_atlas.py). It compares the exact HTML and the decompressed
  payload. Gzip headers and compression choices can differ by platform. The optional
  Node.js tests exercise the browser models and path logic. Browser interaction and
  visual inspection are separate QA tasks.
* **Evidence** — The study checks recalculate counts, decisions, scores or rankings
  from the retained ledgers. See each study's README for the precise scope. The RPC
  check sums the supplied block counts. The joint study hashes the two Parquet score
  ledgers and separately evaluates the displayed cases from stored weights.
* **Limits** — No training, access to private logs, raw-data downloads or live services
  are required. Source scripts for full experiments document the methods and may depend
  on datasets, packages and other modules in the original project. Full-project links
  outside this kit are labeled. Personal machine paths have been removed.
* **Working notes** — [Research notes](research/atlas_review/) are provisional. Use
  the study results and paper for final findings.
"""
    if kit.PAPER in names:
        info += """* **Paper** — The verifier extracts the LaTeX sources temporarily, compares
  common evidence digests, and runs the paper's own `checks.py`. It checks the PDF
  file boundaries and digest. It does not typeset or visually inspect the paper.
"""
    info += "\n## Studies\n\n"
    for name in sorted(names):
        if name.startswith("research/") and name.endswith("/README.md"):
            info += f"* [{Path(name).parent.name}]({name})\n"
    return info.encode("utf-8")


def portable_markdown(name, raw, names):
    """Keep links inside the kit clickable and preserve omitted sources as references."""
    text = raw.decode("utf-8")
    if name.startswith("research/atlas_review/"):
        text = re.sub(r"`[a-zA-Z]:[/\\][^`\n]*[/\\]([^`/\\\n]+)`", r"`\1`", text)
        if "> Provisional working notes" not in text:
            text = "> Provisional working notes. See the study results for final values.\n\n" + text

    def replace(match):
        title, href = match.groups()
        if href.startswith(("http://", "https://", "#", "mailto:")):
            return match.group(0)
        target = unquote(href.partition("#")[0])
        local = posixpath.normpath(posixpath.join(posixpath.dirname(name), target))
        if local in names or any(path.startswith(local + "/") for path in names):
            return match.group(0)
        if name.startswith("research/") or target.endswith(".zip"):
            return f"{title} (full project `{local}`)"
        raise ValueError(f"Broken link in {name} to {target}")

    return LINK.sub(replace, text).encode("utf-8")


def inspect_text(name, raw):
    if name.endswith(".gz"):
        raw = gzip.decompress(raw)
    if name.endswith((".parquet", ".npz", ".woff2", ".jpg", ".jpeg", ".webp", ".png")):
        return
    if USER_PATH.search(raw.replace(b"\\", b"/")) or PRIVATE.search(raw):
        raise ValueError(f"Potential local path or credential in {name}. Review before release.")


def inputs(root, draft):
    names = kit.REQUIRED.copy()
    kit.check_path(root / "scripts")
    kit.check_path(root / "scripts/build_atlas.py")
    builder = (root / "scripts/build_atlas.py").read_text(encoding="utf-8")
    for name in kit.FINAL:
        if not draft or (root / name).is_file():
            names.add(name)
    for folder in kit.OPTIONAL:
        directory = root / folder
        if directory.is_dir():
            kit.check_path(directory)
            for file in directory.iterdir():
                if kit.optional(folder + file.name, builder):
                    names.add(folder + file.name)
    missing = sorted(n for n in names if not (root / n).is_file())
    kit.require(not missing, f"Missing inputs {missing}")
    for name in sorted(names):
        kit.safe_name(name)
        path = root / name
        for part in Path(name).parents:
            kit.check_path(root / part)
        kit.check_path(path)
        limit = 32_000_000 if name in kit.FINAL else 9_000_000
        kit.require(0 < path.stat().st_size <= limit, f"Unexpected input size for {name}")
    return names


def write_archive(root, archive, draft=False):
    names = inputs(root, draft)
    data = {"VERIFY.md": guide(names, draft)}
    for name in sorted(names):
        raw = (root / name).read_bytes()
        if name.endswith(".md"):
            raw = portable_markdown(name, raw, names | {"VERIFY.md", kit.MANIFEST})
        if name == kit.PAPER:
            with ZipFile(io.BytesIO(raw)) as paper:
                for item in kit.paper_files(paper):
                    inspect_text(item.filename, paper.read(item))
        else:
            inspect_text(name, raw)
        data[name] = raw
    if draft:
        # Workstation source may be changing during development. Never refresh delivery here.
        html = archive.parent / "draft.html"
        runpy.run_path(str(root / "scripts/build_atlas.py"))["build"](html)
        if html.read_bytes() != data[kit.HTML]:
            print("Draft only. Replacing delivery HTML with a temporary local build in the ZIP.")
            data[kit.HTML] = html.read_bytes()
    data[kit.MANIFEST] = "".join(
        f"{kit.digest(raw)}  {name}\n" for name, raw in sorted(data.items())
    ).encode("utf-8")
    with ZipFile(archive, "w") as output:
        for name, raw in sorted(data.items()):
            item = ZipInfo(name)  # Fixed timestamp, permissions and ordering.
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            output.writestr(item, raw, compress_type=ZIP_DEFLATED, compresslevel=9)


def build(root, draft=False, node="auto"):
    delivery = root / kit.APP
    with tempfile.TemporaryDirectory(
        prefix="atlas review ", dir=None if draft else delivery
    ) as directory:
        temp = Path(directory)
        archive = temp / ZIPNAME
        write_archive(root, archive, draft)
        clean = temp / "fresh extraction"
        with ZipFile(archive) as bundle:
            bundle.extractall(clean)
        command = [*kit.PYTHON, "scripts/verify_atlas_review.py", "--node", node]
        if draft:
            command.append("--draft")
        kit.run(command, clean)
        print(f"{archive.stat().st_size:,} bytes. SHA-256 {kit.digest(archive.read_bytes())}")
        if draft:
            print("Draft discarded. No release written.")
        else:
            archive.replace(delivery / ZIPNAME)
            print(f"Published {kit.APP}{ZIPNAME}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--draft", action="store_true", help="Test in a temporary directory only")
    parser.add_argument("--node", choices=("auto", "off", "required"), default="auto")
    args = parser.parse_args()
    try:
        build(kit.ROOT, args.draft, args.node)
    except (OSError, ValueError, BadZipFile, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Packaging failed. {error}\n")
