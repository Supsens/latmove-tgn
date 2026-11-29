"""Export only numeric CPU inference arrays from the five registered frozen boosters."""
import json
from pathlib import Path

from xgboost import Booster

from scripts import continuity_model as cm
from scripts import multisite_training as fit
from scripts import phase3_prefix_study as study
from scripts.review_prefix_replication import MODEL_SHA, require_digest


def main():
    base = fit.OUT / "multi_source"
    require_digest(base / "receipt.json", MODEL_SHA)
    meta = json.loads((base / "receipt.json").read_bytes())
    head_hashes = json.loads((cm.MODEL_DIR / "receipt.json").read_bytes())["heads_sha256"]
    paths = {"event": (base / "history_xgb.ubj", meta["files"]["history_xgb.ubj"]),
             **{arm: (cm.MODEL_DIR / f"{arm}.ubj", head_hashes[arm]) for arm in cm.ARM_NAMES}}
    result = {"format":1,"event_bundle_sha256":MODEL_SHA,"models":{}}
    for arm, (path, digest) in paths.items():
        require_digest(path, digest)
        booster = Booster()
        booster.load_model(path)
        graph = json.loads(booster.save_raw(raw_format="json"))["learner"]
        params = graph["learner_model_param"]
        if (graph["objective"]["name"] != "binary:logistic" or graph["gradient_booster"]["name"] != "gbtree"
                or params["num_target"] != "1"):
            raise ValueError("Only registered scalar binary logistic boosters are supported")
        trees = []
        for tree in graph["gradient_booster"]["model"]["trees"]:
            if any(tree["split_type"]):
                raise ValueError("Categorical splits require a different evaluator")
            trees.append([tree[k] for k in ("left_children","right_children","split_indices","split_conditions","default_left")])
        result["models"][arm] = dict(source_sha256=digest, features=int(params["num_feature"]),
                                     base_score=json.loads(params["base_score"])[0], trees=trees)
    out = cm.MODEL_DIR / "replay-trees.json"
    out.write_bytes(json.dumps(result,separators=(",",":"),sort_keys=True).encode("ascii")+b"\n")
    print(study.sha(out), out)


if __name__ == "__main__":
    main()
