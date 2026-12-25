"""Historical public benchmark evidence and immutable source model download.

No live project's status, load combinations, resistance, or solver defaults
are modified. Source-model bytes are independent from user model inputs.
"""
from functools import lru_cache
from pathlib import Path
import hashlib
import json

DATA = Path(__file__).resolve().parents[1] / "data"
DATASET = "bentley_benchmarks_r01.json"
GROUP_PREFIX = "bentley-"

@lru_cache(maxsize=1)
def _register_bytes():
    return (DATA / DATASET).read_bytes()

def catalogue():
    return json.loads(_register_bytes())

def model_download(case_id):
    case = next((c for c in catalogue()["cases"] if c["id"] == case_id), None)
    if case is None:
        raise ValueError("Unknown public Bentley benchmark")
    # The path comes only from the immutable bundled catalogue, not user input.
    data = (DATA / case["public_model"]).read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != case["model_sha256"]:
        raise ValueError("Public benchmark model checksum mismatch")
    model_json = data.decode("utf-8")
    if json.loads(model_json).get("schema") != "steel-sections/workbench-v2":
        raise ValueError("Invalid public benchmark model schema")
    return {"case_id": case_id, "filename": Path(case["public_model"]).name,
            "sha256": digest, "model_json": model_json,
            "scope": case["scope"], "status": "PUBLIC_SOURCE_MODEL_NOT_CURRENT_PROJECT"}

def linked_groups():
    # B5-01 is an elastic comparison only, intentionally not linked to a current
    # code-resistance clause. The other four have exact, edition-specific IDs.
    result = []
    digest = hashlib.sha256(_register_bytes()).hexdigest()
    for case in catalogue()["cases"]:
        linked = case["linked_check_ids"]
        if not linked:
            continue
        methods = list(case["methods"])
        result.append({
            "group_id": GROUP_PREFIX + case["id"].lower(),
            "dataset": DATASET, "dataset_sha256": digest,
            "source": case["title"] + " · " + case["edition"],
            "source_url": case["source_url"], "scope": case["scope"],
            "linked_check_ids": linked,
            "controls": [{"case_id": case["id"], "source_class": case["source_class"],
                          "methods": methods, "linked_check_ids": linked}],
            "source_case_count": 1, "method_control_count": len(methods),
            "validation_status": "HISTORICAL_PUBLIC_COMPARISON_NOT_CURRENT_RUN",
            "historical_scoped_status": case["historical_scoped_status"],
            "historical_frame_status": case["historical_frame_status"],
            "licensed_staad": case["licensed_staad"],
            "public_model_sha256": case["model_sha256"],
        })
    return tuple(result)
