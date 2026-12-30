"""Count event overlap with published PicoDomain times and adjacent-day controls."""
import json
import sys
from bisect import bisect_left, bisect_right
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import blind_pico_adapter as pico


def index(rows):
    pairs = defaultdict(list)
    for row in rows:
        if row["success"]:
            pairs[row["source_host"], row["destination_host"]].append(row["timestamp"])
    return pairs


def main():
    # Materialize sorted telemetry in both modalities before consulting references.
    indices = {
        "successful_auth": index(pico.telemetry()),
        "completed_tcp": index(pico.telemetry(transport=True)),
    }
    hops = pico.references()[0]["hops"]
    results = {}
    for name, pairs in indices.items():
        dates = {}
        for days in (-1, 0, 1):
            offset = days * 86400
            counts = []
            for hop in hops:
                times = pairs[hop["source_host"], hop["destination_host"]]
                first = bisect_left(times, hop["start"] + offset)
                last = bisect_right(times, hop["end"] + offset)
                counts.append(last - first)
            all_times = sorted(t for pair_times in pairs.values() for t in pair_times)
            background = [
                bisect_right(all_times, h["end"] + offset) - bisect_left(all_times, h["start"] + offset)
                for h in hops
            ]
            dates[str(days)] = {"rows_by_hop": counts, "covered_hops": sum(c > 0 for c in counts),
                                "all_pairs_rows_by_window": background,
                                "within_stream_span": [all_times[0] <= h["start"] + offset and
                                                       h["end"] + offset <= all_times[-1] for h in hops]}
        results[name] = dates
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()

