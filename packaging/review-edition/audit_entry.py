"""Run the standalone score-audit ZIP directly, including with isolated CPython."""
import sys
from zipfile import Path, ZipFile

sys.path.insert(0, sys.argv[0])
from verify_scores import verify

with ZipFile(sys.argv[0]) as archive:
    verify(Path(archive))
