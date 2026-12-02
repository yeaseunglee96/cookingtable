
# Resolve shared imports after the workspace folder migration.
import sys as _workspace_sys
from pathlib import Path as _WorkspacePath
_WORKSPACE_ROOT = next(p for p in _WorkspacePath(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
for _directory in ["experiments/archive/legacy/scripts","tools/dataset","tools/reports","tools/handoff","tests/legacy","tools/database","presentations/tools","methods/baseline"]:
    _workspace_sys.path.insert(0, str(_WORKSPACE_ROOT / _directory))

from path_support import rebase
"""Validate the draft contract, references, chronology, and refusal examples."""

import copy
import json
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = next(p for p in Path(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
BASE = ROOT / "docs/analysis/project_analysis"


def read(name):
    return rebase(json.loads((BASE / name).read_text(encoding="utf-8")))


def main():
    schema = read("label_schema.schema.json")
    example = read("label_schema.example.json")
    vocab = read("vocab_proposal.json")
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    validator.validate(example)
    terms = {term["id"]: term for term in vocab["terms"]}
    assert len(terms) == len(vocab["terms"])
    assert sum(t["tier"] == "mvp" for t in terms.values()) == vocab["mandatory_tag_count"] == 5
    assert sum(t["tier"] == "optional" for t in terms.values()) == vocab["optional_tag_count"] == 4
    assert example["vocabulary"]["version"] == vocab["version"]
    assert example["vocabulary"]["id"] == vocab["vocabulary_id"]
    assert set(schema["$defs"]["annotation"]["properties"]["term_id"]["enum"]) == set(terms)
    groups = {}
    for key in ("samples", "observations", "annotations", "runs"):
        groups[key] = {item["id"]: item for item in example[key]}
        assert len(groups[key]) == len(example[key]), key
    duration = example["video"]["duration_s"]
    for item in example["samples"] + example["observations"]:
        begin, end = item["time_range_s"]
        assert 0 <= begin <= end <= duration
    for sample in example["samples"]:
        assert (BASE / sample["uri"]).resolve().is_file()
    for obs in example["observations"]:
        assert set(obs["sample_ids"]) <= set(groups["samples"])
    for ann in example["annotations"]:
        assert ann["track"] in terms[ann["term_id"]]["allowed_tracks"]
        assert ann["run_id"] in groups["runs"]
        assert set(ann["evidence_observation_ids"]) <= set(groups["observations"])
        for attr in ann["attributes"].values():
            assert set(attr["evidence_observation_ids"]) <= set(groups["observations"])
        for boundary in (ann["start"], ann["end"]):
            begin, end = boundary["interval_s"]
            assert 0 <= begin <= boundary["estimate_s"] <= end <= duration
        assert ann["start"]["estimate_s"] <= ann["end"]["estimate_s"]
    for run in example["runs"]:
        assert set(run["input_sample_ids"]) <= set(groups["samples"])
    assert (BASE / example["video"]["original_uri"]).resolve().is_file()
    bad_examples = []
    bad = copy.deepcopy(example)
    bad["annotations"][0]["term_id"] = "unlisted_tag"
    bad_examples.append(("unlisted_tag", bad))
    bad = copy.deepcopy(example)
    bad["annotations"][0]["attributes"]["temperature_c"]["value"] = 180
    bad_examples.append(("unknown_with_invented_value", bad))
    bad = copy.deepcopy(example)
    bad["annotations"][0]["status"] = "accepted"
    bad["annotations"][0]["evidence_observation_ids"] = []
    bad_examples.append(("accepted_without_evidence", bad))
    bad = copy.deepcopy(example)
    bad["evaluation"]["frozen_reference"] = True
    bad_examples.append(("unreviewed_frozen_reference", bad))
    bad = copy.deepcopy(example)
    bad["document_kind"] = "human_reference"
    bad_examples.append(("proposal_disguised_as_reference", bad))
    for name, bad in bad_examples:
        assert not validator.is_valid(bad), name
    for name in ("report.html", "opencv_operations.html", "resolution_quality.html", "label_schema.html"):
        assert (BASE / name).is_file(), name
    results = {"schema": "2020-12 valid", "example": "valid draft, not ground truth",
               "references_and_chronology": "passed for supplied example",
               "mandatory_terms": 5, "optional_terms": 4,
               "rejected_examples": [name for name, _ in bad_examples]}
    (BASE / "validation.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
