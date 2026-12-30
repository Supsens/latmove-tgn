"""Check scoring and reduction with test-only positions in the first two blocks."""

import argparse
from pathlib import Path

import numpy as np
import polars as pl
from forecast import NAMES, History, Stream, check, configure, prepare, restored
from measures import summarize
from report import reduce
from run import period
from test_precampaign import check_history
from verify import exact_ap


def pilot(scratch, base):
    configure()
    s = Stream(scratch)
    check(s.info["pilot"] and s.info["rows"] == 432196, "Use the two-block horizon pilot")
    base.mkdir(parents=True, exist_ok=False)
    prepare(s, base, fit_end=1200, pilot=True)
    history, model = restored(s.info, base, pilot=True)
    f = pl.concat(list(s.chunks(0)))
    positions = range(0, 120000, 29)
    check_history(f[:120000], History(s.info), positions)
    print("Independent queries", len(positions))
    g = f.filter((pl.col("tick") >= 2800) & (pl.col("src") != pl.col("dst")))["id"].to_numpy()
    s.info["unambiguous_ids"] = g[::1000].tolist()
    s.info["ambiguous_ids"] = g[-2:].tolist()

    def split(a, b, key):
        part = f.filter((pl.col("tick") >= a) & (pl.col("tick") < b))
        n = int((part["src"] != part["dst"]).sum())
        return period(s, history, model, base, key, n, len(part), a, b, 0)

    cal = split(1200, 2800, "calibration")
    day = split(2800, 86400, "d00")
    check((cal["remote"], day["remote"]) == (52967, 264954), "Pilot shape")
    book = reduce(base, dict(calibration=cal, days=[day]))
    summary = summarize(book)
    check(len(summary["ambiguity"]) == 2, "Candidate check")
    for k, name in enumerate(NAMES):
        check(abs(summary["full"][name]["ap"] - exact_ap(book, k, 1)) < 1e-14, "Exact AP")
    # Exercise recovery on the two checkpoint boundaries.
    history, model = restored(s.info, base, pilot=True)
    check(cal == split(1200, 2800, "calibration") and day == split(2800, 86400, "d00"), "Resume")
    check(np.isfinite(history.state.x).all(), "Resumed state")
    print("Passed both windows. All positions are engineering fixtures.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("scratch", type=Path)
    p.add_argument("storage", type=Path)
    opt = p.parse_args()
    pilot(opt.scratch, opt.storage)
