"""Build a tiny LANL-schema corpus when raw dumps are unavailable."""

from __future__ import annotations

import gzip
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    existing = RAW / "auth.txt.gz"
    if existing.exists() and existing.stat().st_size > 1_000_000:
        raise SystemExit(f"refusing to overwrite real dump at {existing}")
    with gzip.open(RAW / "redteam.txt.gz", "wt", encoding="utf-8") as f:
        f.write("1200,U1@DOM1,C17693,C10\n")
        f.write("1280,U1@DOM1,C10,C20\n")
        f.write("1360,U1@DOM1,C20,C30\n")
    with gzip.open(RAW / "auth.txt.gz", "wt", encoding="utf-8") as f:
        t = 1
        for i in range(2000):
            a, b = i % 40, (i * 3) % 40
            f.write(f"{t},U{a}@DOM1,U{b}@DOM1,C{a},C{b},Kerberos,Network,LogOn,Success\n")
            t += 3
        f.write("1200,U1@DOM1,U9@DOM1,C17693,C10,NTLM,Network,LogOn,Success\n")
        f.write("1280,U1@DOM1,U9@DOM1,C10,C20,NTLM,Network,LogOn,Success\n")
        f.write("1360,U1@DOM1,U9@DOM1,C20,C30,NTLM,Network,LogOn,Success\n")
    with gzip.open(RAW / "flows.txt.gz", "wt", encoding="utf-8") as f:
        t = 1
        for i in range(1500):
            a, b = i % 40, (i * 5) % 40
            f.write(f"{t},2,C{a},N{1000+i},C{b},445,6,4,320\n")
            t += 4
    print(f"wrote synthetic dumps in {RAW}")


if __name__ == "__main__":
    main()
