"""Repeat the frozen RPC transfer protocol on shard 12 after excluding all shared traces."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import urllib.request

import alibaba_rpc as first

HERE = Path(__file__).resolve().parent
PROTOCOL_SHA = "5c064585253a2a156f7a3d08043d5a9287e06f8ccaf8d59de81f0245a6603361"
SHA = "6949729fe768fd011a3ab47506f427e9c55f1ef6a91be8bf66ede6fa7067b44c"
URL = first.URL.replace("_0.tar.gz", "_12.tar.gz")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    assert first.replay.sha(HERE / "alibaba_followup_protocol.json") == PROTOCOL_SHA
    path = HERE / "alibaba_12_first_mib.bin"
    if args.download:
        request = urllib.request.Request(URL, headers={"Range": "bytes=0-1048575"})
        with urllib.request.urlopen(request, timeout=45) as response:
            blob = response.read(1048577)
        if hashlib.sha256(blob).hexdigest() != SHA:
            raise ValueError("Unexpected download checksum")
        path.write_bytes(blob)
    first_keys = {(r["traceid"], r["rpcid"]) for r in first.rows(HERE / "alibaba_first_mib.bin")}
    prior_traces = {key[0] for key in first_keys}

    def raw(source):
        return first.rows(source, SHA, "MSCallGraph_12.csv")

    def disjoint(source):
        for row in raw(source):
            if row["traceid"] not in prior_traces:
                row[""] = "MSCallGraph_12.csv:" + row[""]
                yield row

    later_keys = {(r["traceid"], r["rpcid"]) for r in raw(path)}
    later_traces = {key[0] for key in later_keys}
    with tempfile.TemporaryDirectory() as tmp:
        report = first.run(path, Path(tmp), disjoint, URL, SHA)
    report["overlap_audit"] = dict(discovery_sha256=first.DIGEST, protocol_sha256=PROTOCOL_SHA,
        before_exclusions=sum(1 for _ in raw(path)),
        discovery_trace_count=len(prior_traces), followup_trace_count=len(later_traces),
        shared_traces=len(prior_traces & later_traces), shared_trace_rpc_keys=len(first_keys & later_keys),
        excluded_rows=sum(r["traceid"] in prior_traces for r in raw(path)))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
