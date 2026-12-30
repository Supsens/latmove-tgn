"""Package code only. Never includes local credentials, results or user documents."""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
parser=argparse.ArgumentParser();parser.add_argument('output');args=parser.parse_args()
root=Path(__file__).resolve().parents[2]
paths=[]
for folder in ('src','tests','configs','scripts','cloud','data/fixtures','third_party/tgn'):
    paths.extend(p for p in (root/folder).rglob('*') if p.is_file()
                 and '__pycache__' not in p.parts and p.suffix not in ('.pyc','.zip'))
paths.extend(root/p for p in ('pyproject.toml','README.md'))
out=Path(args.output);out.parent.mkdir(parents=True,exist_ok=True)
with ZipFile(out,'w',ZIP_DEFLATED) as z:
    for p in paths:z.write(p,p.relative_to(root))
print(json.dumps({'path':str(out),'files':len(paths),'sha256':hashlib.sha256(out.read_bytes()).hexdigest()}))
