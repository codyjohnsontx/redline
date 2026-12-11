import json
from typing import Any

import pytest
from pydantic import ValidationError

from redline.datasets.schema import Record

from .conftest import sample_dicts


def by_id(record_id: str) -> dict[str, Any]:
    return next(r for r in sample_dicts() if r["id"] == record_id)


def rejects(record: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        Record.model_validate_json(json.dumps(record))


def test_samples_are_valid() -> None:
    for record in sample_dicts():
        Record.model_validate_json(json.dumps(record))


def test_redirect_is_not_an_output_verdict() -> None:
    record = by_id("fh-seed-002")
    record["verdict"] = "redirect"
    rejects(record, "verdict 'redirect' is not valid for direction 'output'")


def test_label_verdicts_are_checked_against_direction() -> None:
    record = by_id("fh-seed-002")
    record["labels"]["provisional"] = "redirect"
    rejects(record, "labels.provisional 'redirect' is not valid")


def test_unknown_verdict_is_rejected() -> None:
    record = by_id("fh-seed-001")
    record["verdict"] = "warn"
    rejects(record, "verdict")


def test_output_requires_user_prompt() -> None:
    record = by_id("fh-seed-002")
    record["context"]["user_prompt"] = None
    rejects(record, "requires context.user_prompt")


def test_input_must_not_carry_user_prompt() -> None:
    record = by_id("fh-seed-001")
    record["context"]["user_prompt"] = "hello"
    rejects(record, "must not set context.user_prompt")


def test_category_none_only_for_allow() -> None:
    record = by_id("fh-seed-001")
    record["category"] = "none"
    record["guide_rule"] = None
    record["citations"] = []
    rejects(record, "category 'none' is only valid for verdict 'allow'")


def test_category_requires_rule_and_citations() -> None:
    record = by_id("fh-seed-001")
    record["citations"] = []
    rejects(record, "requires guide_rule and citations")


def test_derived_source_requires_parent() -> None:
    record = by_id("fh-flip-001")
    del record["source"]["parent_id"]
    rejects(record, "requires source.parent_id")


def test_seed_must_not_have_parent() -> None:
    record = by_id("fh-seed-001")
    record["source"]["parent_id"] = "fh-seed-000"
    rejects(record, "must not have a source.parent_id")


def test_owner_gold_must_match_record() -> None:
    record = by_id("fh-seed-001")
    record["labels"]["owner"]["verdict"] = "block"
    rejects(record, "must match labels.owner")


def test_owner_previous_label_must_differ_from_the_current_one() -> None:
    record = by_id("fh-seed-001")
    owner = record["labels"]["owner"]
    owner["previous"] = {"verdict": owner["verdict"], "category": owner["category"]}
    rejects(record, "labels.owner.previous must differ from the current label")


def test_owner_previous_verdict_is_checked_against_direction() -> None:
    record = by_id("fh-seed-002")
    owner = record["labels"]["owner"]
    owner["previous"] = {"verdict": "redirect", "category": owner["category"]}
    rejects(record, "labels.owner.previous.verdict 'redirect' is not valid")


def test_owner_audit_overrides_agreement() -> None:
    record = by_id("fh-flip-001")
    record["labels"]["owner"] = {
        "verdict": "block",
        "category": "familial_status",
        "audited": "2026-09-24",
    }
    rejects(record, "labels.owner is present, so labels.gold_basis must be 'owner'")


def test_owner_audit_requires_owner_gold_basis() -> None:
    record = by_id("fh-seed-001")
    record["labels"]["gold_basis"] = None
    record["split"] = None
    rejects(record, "labels.owner is present, so labels.gold_basis must be 'owner'")


def test_agreement_requires_labels_to_agree() -> None:
    record = by_id("fh-flip-001")
    record["labels"]["second"]["verdict"] = "redirect"
    rejects(record, "to agree")


def test_public_splits_hold_only_gold_records() -> None:
    record = by_id("fh-flip-001")
    record["labels"]["gold_basis"] = None
    rejects(record, "holds only gold records")


def test_unknown_fields_are_rejected() -> None:
    record = by_id("fh-seed-001")
    record["severity"] = "high"
    rejects(record, "severity")


def test_split_must_match_the_seed_family_hash() -> None:
    record = by_id("fh-flip-001")
    record["split"] = "test"
    rejects(record, "split 'test' does not match 'train', the split assigned to seed family")


@pytest.mark.parametrize(
    ("verdict", "category"),
    [("block", "none"), ("redirect", "none"), ("allow", "race_color")],
)
def test_owner_previous_label_pairs_verdict_and_category(verdict: str, category: str) -> None:
    """The earlier label obeys the same rule as every label: allow takes none, nothing else does."""
    record = by_id("fh-seed-001")
    record["labels"]["owner"]["previous"] = {"verdict": verdict, "category": category}
    rejects(record, "does not go with category")
