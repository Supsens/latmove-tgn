"""Run the external RPC evaluations under the isolated Windows Python runtime."""
import argparse
from pathlib import Path
import runpy
import sys

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("study", choices=("discovery", "followup", "attrition"))
parser.add_argument("--download", action="store_true")
args = parser.parse_args()
if args.study == "attrition" and args.download:
    parser.error("Run discovery and followup with --download first.")
folder = Path(__file__).resolve().parents[1] / "research/journal_external"
module = {"discovery": "alibaba_rpc", "followup": "alibaba_followup", "attrition": "alibaba_attrition"}[args.study]
sys.path.insert(0, str(folder))
sys.argv = [module] + (["--download"] if args.download else [])
runpy.run_module(module, run_name="__main__")
