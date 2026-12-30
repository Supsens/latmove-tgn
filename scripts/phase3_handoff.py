"""Build the submission research tables offline from this checkout, not a demo DB.

All work is staged in a new project-local temporary directory. Existing
identical files are preserved; a conflict aborts publication without replacing
user edits. No private paths, journals, raw log lines or event ledgers are exported.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT=Path(__file__).resolve().parents[1]
DEST=ROOT/"delivery/phase3/results"
SEAL="RESULTS-MANIFEST.json"
PUBLISHED_MANIFEST="5786e2a50a242ec07f730610ad9cdd2389d6438b91c54b81820e136332d306fb"
BLIND=("picodomain","picodomain_transport","authchain_v2_control")


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def inventory(folder):
    for path in sorted(folder.rglob("*")):
        if path.is_symlink() or getattr(path.stat(),"st_file_attributes",0) & 0x400:
            raise ValueError(f"Link/reparse point not allowed in a release tree: {path}")
        if path.is_file():
            yield path.relative_to(folder).as_posix(),path


def table_hashes(folder):
    return {k:digest(v) for k,v in inventory(folder) if k!=SEAL}


def seal_results(folder):
    (folder/SEAL).write_bytes((json.dumps(table_hashes(folder),indent=2,sort_keys=True)+"\n").encode())


def verify_results(folder):
    expected=json.loads((folder/SEAL).read_bytes())
    if not expected or expected!=table_hashes(folder):
        raise ValueError("Missing, changed or extra results; compare RESULTS-MANIFEST.json")
    return len(expected)


def ensure(out,builder=None,pin=PUBLISHED_MANIFEST):
    marker=out/SEAL
    if marker.exists():
        if digest(marker)!=pin:
            raise ValueError("Results manifest changed; not overwriting it. Choose a fresh --out directory.")
        wanted=json.loads(marker.read_bytes())
        actual=table_hashes(out)
        if any(wanted.get(k)!=v for k,v in actual.items()):
            raise ValueError("Results changed or contain extra files; nothing overwritten. Choose a fresh --out directory.")
        if set(actual)==set(wanted):
            return len(actual)
    (builder or build)(out)
    if digest(marker)!=pin: raise ValueError("Rebuilt result manifest differs from locked submission")
    return verify_results(out)


def publish_missing(src,dst):
    if any(p.is_symlink() for p in (dst,*dst.parents)):
        raise ValueError("Refusing to publish through a symbolic link")
    files=dict(inventory(src))
    if dst.exists():
        existing=dict(inventory(dst))
        for key,path in existing.items():
            if key not in files or digest(path)!=digest(files[key]):
                raise ValueError(f"Existing results differ (nothing overwritten): {key}")
    else:
        existing={}
    dst.mkdir(parents=True,exist_ok=True)
    for key,path in files.items():
        if key in existing: continue
        dest=dst/key; dest.parent.mkdir(parents=True,exist_ok=True)
        with dest.open("xb") as a,path.open("rb") as b: shutil.copyfileobj(b,a)


def command(*args):
    print("Running:",*args,flush=True)
    subprocess.run([sys.executable,"-B","-m",*map(str,args)],cwd=ROOT,check=True)


def build(out):
    from scripts.phase3_sources import publish
    scratch=ROOT/".build";scratch.mkdir(exist_ok=True)
    with TemporaryDirectory(prefix="phase3-rebuild-",dir=scratch,ignore_cleanup_errors=True) as tmp:
        work=Path(tmp); public=work/"published"; public.mkdir()
        command("scripts.rebuild_final_delivery","--out",public/"historical")
        command("scripts.blind_multihost",*BLIND,"--out",work/"event-gate")
        for dataset in BLIND:
            src=work/"event-gate"/dataset/"comparison.csv"
            ref=ROOT/"results_final_delivery/blind_multihost_v1"/dataset/"comparison.csv"
            if digest(src)!=digest(ref): raise ValueError(f"Event gate reproduction failed: {dataset}")
            dst=public/"original_event_gate"/(dataset+".csv"); dst.parent.mkdir(exist_ok=True)
            shutil.copyfile(src,dst)
        command("scripts.nov29_paths_predict","--out",work/"predictions")
        command("scripts.nov29_paths_evaluate","--predictions",work/"predictions","--out",work/"diagnostics",
                "--publish-aggregates",public/"paths")
        shutil.copyfile(ROOT/"docs/phase3/path-results-readme.md",public/"paths/README.md")
        command("scripts.phase3_prefix_study","--out",public/"prefix_ablation")
        publish(public/"sources")
        seal_results(public);verify_results(public)
        if digest(public/SEAL)!=PUBLISHED_MANIFEST:
            raise ValueError("Full rebuild differs from locked results; no outputs published")
        publish_missing(public,out)
    print("Verified",verify_results(out),"files in",out,flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--out",type=Path,default=DEST)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--verify-only",action="store_true")
    mode.add_argument("--ensure",action="store_true",help="check full manifest; restore missing, never replace edits")
    args=parser.parse_args()
    if args.verify_only: print("Verified",verify_results(args.out),"files.")
    elif args.ensure: print("Checked",ensure(args.out),"result companions.")
    else: build(args.out)
