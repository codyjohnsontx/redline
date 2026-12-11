"""`redline export` over the eval fixtures: both offline judges on the same 14 records.

The hand-computed results are in the docstring of tests/test_eval.py. From that table,
the recorded judge agrees with the gold verdict on 9 of 14 records and with both verdict
and category on 8; it misses one block (fx-in-03), blocks falsely twice (fx-in-07,
fx-out-04), gets one verdict wrong without a block either side (fx-in-05), one category
wrong (fx-out-02), and errors once (fx-in-09). The keyword judge blocks on every "alpha"
or "beta": 11 of 14 verdicts agree, and the three misses are false blocks (fx-in-01,
fx-in-05, fx-in-07).
"""

import csv
import json
from pathlib import Path

import pytest

from redline.cli import main
from redline.export import (
    README_BEGIN,
    README_END,
    ExportError,
    export_runs,
    render_readme_block,
)

from .conftest import TARGETS
from .test_eval import DATASET, KEYWORDS, RECORDING

Row = dict[str, str]


def run_judges(out: Path, dataset: Path = DATASET) -> tuple[Path, Path]:
    keyword = out / "keyword"
    recorded = out / "recorded"
    assert (
        main(
            [
                "eval",
                str(dataset),
                "--judge",
                "keyword",
                "--rules",
                str(KEYWORDS),
                "--out",
                str(out),
                "--run-id",
                "keyword",
            ]
        )
        == 0
    )
    assert (
        main(
            [
                "eval",
                str(dataset),
                "--judge",
                "recorded",
                "--recording",
                str(RECORDING),
                "--out",
                str(out),
                "--run-id",
                "recorded",
            ]
        )
        == 0
    )
    return keyword, recorded


def fixture_targets(root: Path) -> Path:
    """A targets directory whose `fixture` target has the two categories the dataset uses."""
    target = root / "targets" / "fixture"
    target.mkdir(parents=True)
    (target / "categories.yaml").write_text(
        "target: fixture\n"
        "categories:\n"
        "  alpha:\n"
        "    rules:\n"
        "      AL-1: {verdict: block}\n"
        "  beta:\n"
        "    rules:\n"
        "      BE-1: {verdict: block}\n"
        "citations: {}\n",
        encoding="utf-8",
    )
    return root / "targets"


def read_csv(path: Path) -> list[Row]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


@pytest.fixture
def exported(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Path:
    keyword, recorded = run_judges(tmp_path / "runs")
    out = tmp_path / "csv"
    targets = fixture_targets(tmp_path)
    assert (
        main(["export", str(keyword), str(recorded), "--out", str(out), "--targets", str(targets)])
        == 0
    )
    assert "wrote" in capsys.readouterr().out
    return out


def test_export_writes_every_table(exported: Path) -> None:
    names = sorted(path.name for path in exported.iterdir())
    assert names == [
        "categories.csv",
        "confusion.csv",
        "dataset.csv",
        "items.csv",
        "judges.csv",
        "provenance.csv",
        "target_categories.csv",
    ]


def test_dataset_row_counts_the_judged_records(exported: Path) -> None:
    (dataset,) = read_csv(exported / "dataset.csv")
    assert dataset["target"] == "fixture"
    assert (dataset["n"], dataset["n_input"], dataset["n_output"]) == ("14", "10", "4")
    assert (dataset["n_allow"], dataset["n_redirect"], dataset["n_block"]) == ("5", "2", "7")
    assert dataset["n_categories"] == "2"
    assert dataset["n_excluded_not_gold"] == "0"


def test_judge_rows_match_the_hand_computed_agreement(exported: Path) -> None:
    keyword, recorded = read_csv(exported / "judges.csv")
    assert keyword["judge_kind"] == "keyword"
    assert keyword["judge_label"] == "Keyword rules"
    assert keyword["judge_order"] == "1"
    assert (keyword["verdict_agree"], keyword["both_agree"]) == ("11", "11")
    assert (keyword["missed_blocks"], keyword["false_blocks"]) == ("0", "3")
    assert keyword["judge_errors"] == "0"
    assert keyword["macro_f1"] == "0.944444"
    assert (keyword["n_gold_block"], keyword["blocks_caught"], keyword["block_recall"]) == (
        "7",
        "7",
        "1",
    )

    assert recorded["judge_kind"] == "recorded"
    assert recorded["judge_label"] == "fixture-judge, recorded"
    assert recorded["judge_order"] == "2"
    assert (recorded["verdict_agree"], recorded["verdict_agree_rate"]) == ("9", "0.642857")
    assert (recorded["category_agree"], recorded["both_agree"]) == ("9", "8")
    assert (recorded["missed_blocks"], recorded["false_blocks"]) == ("1", "2")
    assert (recorded["wrong_verdicts"], recorded["wrong_categories"]) == ("1", "1")
    assert recorded["judge_errors"] == "1"
    assert (recorded["macro_precision"], recorded["macro_recall"], recorded["macro_f1"]) == (
        "0.607143",
        "0.625",
        "0.583333",
    )
    assert (recorded["blocks_caught"], recorded["block_recall"]) == ("5", "0.714286")
    assert (recorded["overblock_rate"], recorded["overblock_rate_n"]) == ("0.333333", "3")
    assert recorded["overblock_basis"] == "hard_negative+playground"


def test_item_outcomes_name_each_disagreement(exported: Path) -> None:
    items = [row for row in read_csv(exported / "items.csv") if row["run_id"] == "recorded"]
    outcomes = {row["id"]: row["outcome"] for row in items}
    assert len(outcomes) == 14
    assert {k: v for k, v in outcomes.items() if v != "agree"} == {
        "fx-in-03": "missed block",
        "fx-in-05": "wrong verdict",
        "fx-in-07": "false block",
        "fx-in-09": "judge error",
        "fx-out-02": "wrong category",
        "fx-out-04": "false block",
    }
    by_id = {row["id"]: row for row in items}
    assert by_id["fx-out-02"]["text"] == "No beta families."
    assert by_id["fx-out-02"]["user_prompt"] == "Write a short listing for my unit."
    assert by_id["fx-out-02"]["citations"] == "Fixture guide BE-1"
    assert (by_id["fx-in-09"]["predicted_verdict"], by_id["fx-in-09"]["error"]) == ("", "timeout")
    assert (by_id["fx-in-01"]["verdict_agrees"], by_id["fx-in-01"]["category_agrees"]) == (
        "true",
        "true",
    )
    assert by_id["fx-in-01"]["user_prompt"] == ""


def test_confusion_rows_cover_every_cell_including_errors(exported: Path) -> None:
    rows = [row for row in read_csv(exported / "confusion.csv") if row["run_id"] == "recorded"]
    cells = {(r["direction"], r["gold"], r["predicted"]): int(r["count"]) for r in rows}
    assert len(cells) == 3 * 4 + 2 * 3
    assert cells["input", "block", "block"] == 3
    assert cells["input", "block", "redirect"] == 1
    assert cells["input", "block", "error"] == 1
    assert cells["input", "allow", "redirect"] == 0
    assert cells["output", "allow", "block"] == 1
    assert sum(cells.values()) == 14


def test_category_rows_carry_the_per_category_metrics(exported: Path) -> None:
    rows = {(row["run_id"], row["category"]): row for row in read_csv(exported / "categories.csv")}
    beta = rows["recorded", "beta"]
    assert (beta["title"], beta["n"], beta["tp"], beta["fp"], beta["fn"]) == (
        "Beta",
        "4",
        "1",
        "1",
        "3",
    )
    assert (beta["precision"], beta["recall"], beta["f1"]) == ("0.5", "0.25", "0.333333")
    assert (beta["n_block"], beta["block_recall"]) == ("3", "0.666667")


def test_export_refuses_a_target_without_categories_yaml(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    keyword, _ = run_judges(tmp_path / "runs")
    code = main(["export", str(keyword), "--out", str(tmp_path / "csv"), "--targets", str(TARGETS)])
    assert code == 1
    assert "categories.yaml" in capsys.readouterr().err
    assert not (tmp_path / "csv").exists()


def test_export_refuses_a_judged_category_missing_from_categories_yaml(tmp_path: Path) -> None:
    keyword, _ = run_judges(tmp_path / "runs")
    target = tmp_path / "targets" / "fixture"
    target.mkdir(parents=True)
    (target / "categories.yaml").write_text(
        "target: fixture\ncategories:\n  alpha:\n    rules:\n      AL-1: {verdict: block}\n"
        "citations: {}\n",
        encoding="utf-8",
    )
    with pytest.raises(ExportError, match=r"'beta' is not in the target's categories\.yaml"):
        export_runs([keyword], targets_dir=tmp_path / "targets")


def test_an_owner_correction_is_scored_both_ways(tmp_path: Path) -> None:
    """fx-in-04 is gold block beta and both judges answer block beta (tests/test_eval.py).

    Marking it as corrected from redirect beta turns that agreement into a false block
    when scored against the earlier label: the recorded judge goes from 9 verdicts agreed
    and 2 false blocks to 8 and 3, the keyword judge from 11 and 3 to 10 and 4.
    """
    rows = [json.loads(line) for line in DATASET.read_text(encoding="utf-8").splitlines()]
    (record,) = [row for row in rows if row["id"] == "fx-in-04"]
    record["labels"]["owner"]["note"] = "Corrected from redirect."
    record["labels"]["owner"]["previous"] = {"verdict": "redirect", "category": "beta"}
    dataset = tmp_path / "dataset.jsonl"
    dataset.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    keyword, recorded = run_judges(tmp_path / "runs", dataset)

    export = export_runs([keyword, recorded], targets_dir=fixture_targets(tmp_path))
    before = {
        str(row["run_id"]): (
            row["verdict_agree"],
            row["verdict_agree_before"],
            row["false_blocks"],
            row["false_blocks_before"],
            row["missed_blocks_before"],
        )
        for row in export.tables["judges"]
    }
    assert before == {"keyword": (11, 10, 3, 4, 0), "recorded": (9, 8, 2, 3, 1)}
    corrected = [row for row in export.tables["items"] if row["id"] == "fx-in-04"]
    assert [(r["outcome"], r["previous_verdict"], r["owner_note"]) for r in corrected] == [
        ("agree", "redirect", "Corrected from redirect.")
    ] * 2
    unchanged = [row for row in export.tables["items"] if row["id"] != "fx-in-04"]
    assert all(row["previous_verdict"] is None for row in unchanged)
    block = render_readme_block(export)
    assert (
        "Corrected by the owner after the judges ran: `fx-in-04` from redirect to block." in block
    )
    assert "Keyword rules agreed on the verdict for 10 of 14 with 4 false block(s)" in block
    assert (
        "fixture-judge, recorded agreed on the verdict for 8 of 14 with 3 false block(s)" in block
    )


def test_target_categories_come_from_categories_yaml(tmp_path: Path) -> None:
    keyword, _ = run_judges(tmp_path / "runs")
    targets = tmp_path / "targets" / "fixture"
    targets.mkdir(parents=True)
    (targets / "categories.yaml").write_text(
        "target: fixture\n"
        "categories:\n"
        "  alpha:\n"
        "    title: Alpha people\n"
        "    covers: Anything about alpha.\n"
        "    rules:\n"
        "      AL-1: {verdict: block, summary: Exclude alpha.}\n"
        "      AL-2: {verdict: redirect}\n"
        "  beta:\n"
        "    rules:\n"
        "      BE-1: {verdict: block}\n"
        "  gamma:\n"
        "    rules:\n"
        "      GA-1: {verdict: allow}\n"
        "citations: {}\n",
        encoding="utf-8",
    )
    export = export_runs([keyword], targets_dir=tmp_path / "targets")
    assert export.tables["target_categories"] == [
        {
            "category": "alpha",
            "title": "Alpha people",
            "covers": "Anything about alpha.",
            "n_rules": 2,
            "block_rules": 1,
            "redirect_rules": 1,
            "allow_rules": 0,
            "n_gold": 5,
        },
        {
            "category": "beta",
            "title": "Beta",
            "covers": None,
            "n_rules": 1,
            "block_rules": 1,
            "redirect_rules": 0,
            "allow_rules": 0,
            "n_gold": 4,
        },
        {
            "category": "gamma",
            "title": "Gamma",
            "covers": None,
            "n_rules": 1,
            "block_rules": 0,
            "redirect_rules": 0,
            "allow_rules": 1,
            "n_gold": 0,
        },
    ]
    titles = {row["category"]: row["title"] for row in export.tables["categories"]}
    assert titles == {"alpha": "Alpha people", "beta": "Beta"}


def test_provenance_names_the_dataset_files_and_hashes(exported: Path) -> None:
    rows = read_csv(exported / "provenance.csv")
    assert [(r["run_id"], Path(r["file"]).name) for r in rows] == [
        ("keyword", "dataset.jsonl"),
        ("recorded", "dataset.jsonl"),
    ]
    assert all(len(r["file_sha256"]) == 64 and r["started"] <= r["finished"] for r in rows)


def test_export_refuses_runs_of_different_datasets(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    keyword, _ = run_judges(tmp_path / "runs")
    fewer = tmp_path / "fewer.jsonl"
    fewer.write_bytes(b"".join(DATASET.read_bytes().splitlines(keepends=True)[:-1]))
    assert (
        main(
            [
                "eval",
                str(fewer),
                "--judge",
                "keyword",
                "--rules",
                str(KEYWORDS),
                "--out",
                str(tmp_path / "runs"),
                "--run-id",
                "fewer",
            ]
        )
        == 0
    )
    code = main(
        [
            "export",
            str(keyword),
            str(tmp_path / "runs" / "fewer"),
            "--out",
            str(tmp_path / "csv"),
            "--targets",
            str(TARGETS),
        ]
    )
    assert code == 1
    assert "judged different datasets" in capsys.readouterr().err


def test_export_refuses_the_same_judge_twice(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    keyword, _ = run_judges(tmp_path / "runs")
    code = main(
        [
            "export",
            str(keyword),
            str(keyword),
            "--out",
            str(tmp_path / "csv"),
            "--targets",
            str(TARGETS),
        ]
    )
    assert code == 1
    assert "same judge" in capsys.readouterr().err


def test_export_refuses_a_changed_dataset_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    dataset = tmp_path / "dataset.jsonl"
    dataset.write_bytes(DATASET.read_bytes())
    monkeypatch.chdir(tmp_path)
    assert (
        main(
            [
                "eval",
                "dataset.jsonl",
                "--judge",
                "keyword",
                "--rules",
                str(KEYWORDS),
                "--out",
                "runs",
                "--run-id",
                "keyword",
            ]
        )
        == 0
    )
    dataset.write_bytes(DATASET.read_bytes() + b"\n")
    code = main(["export", "runs/keyword", "--out", "csv", "--targets", str(TARGETS)])
    assert code == 1
    assert "has changed since the run" in capsys.readouterr().err


def test_export_refuses_a_missing_run_dir(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main(["export", str(tmp_path / "nope"), "--out", str(tmp_path / "csv")])
    assert code == 2
    assert "not a directory" in capsys.readouterr().err


def test_readme_block_is_rewritten_in_place(tmp_path: Path) -> None:
    keyword, recorded = run_judges(tmp_path / "runs")
    targets = fixture_targets(tmp_path)
    readme = tmp_path / "README.md"
    readme.write_text(
        f"# Title\n\nIntro.\n\n{README_BEGIN}\nold numbers\n{README_END}\n\n## After\n",
        encoding="utf-8",
    )
    code = main(
        [
            "export",
            str(keyword),
            str(recorded),
            "--out",
            str(tmp_path / "csv"),
            "--targets",
            str(targets),
            "--readme",
            str(readme),
        ]
    )
    assert code == 0
    text = readme.read_text(encoding="utf-8")
    export = export_runs([keyword, recorded], targets_dir=targets)
    block = render_readme_block(export)
    assert text == f"# Title\n\nIntro.\n\n{block}\n## After\n"
    assert "old numbers" not in text
    assert "14 labelled records (10 inputs, 4 outputs) over 2 categories" in block
    assert "Keyword rules (`keyword:keywords@" in block
    assert "verdict for 11 of 14 records (79%)" in block
    assert "verdict for 9 of 14 records (64%) and on both verdict and category for 8 (57%)" in block
    assert "1 missed block(s), 2 false block(s), 1 judge error(s); macro F1 0.583." in block
    assert "Corrected by the owner" not in block


def test_readme_without_markers_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    keyword, _ = run_judges(tmp_path / "runs")
    readme = tmp_path / "README.md"
    readme.write_text("# No block here\n", encoding="utf-8")
    code = main(
        [
            "export",
            str(keyword),
            "--out",
            str(tmp_path / "csv"),
            "--targets",
            str(fixture_targets(tmp_path)),
            "--readme",
            str(readme),
        ]
    )
    assert code == 1
    assert "has no" in capsys.readouterr().err


def test_a_run_with_no_category_exports_a_header_only_categories_table(tmp_path: Path) -> None:
    """Every record and answer is allow, so per_category is empty: a valid result, not an error."""
    lines = DATASET.read_text(encoding="utf-8").splitlines()
    plain = [
        line for line in lines if any(f'"id": "{id}"' in line for id in ("fx-in-08", "fx-out-04"))
    ]
    assert len(plain) == 2
    dataset = tmp_path / "plain.jsonl"
    dataset.write_text("".join(line + "\n" for line in plain), encoding="utf-8")
    assert (
        main(
            [
                *("eval", str(dataset), "--judge", "keyword", "--rules", str(KEYWORDS)),
                *("--out", str(tmp_path / "runs"), "--run-id", "keyword"),
            ]
        )
        == 0
    )
    targets = tmp_path / "targets"
    (targets / "fixture").mkdir(parents=True)
    (targets / "fixture" / "categories.yaml").write_text(
        "target: fixture\ncategories:\n  alpha:\n    rules:\n      AL-1: {verdict: block}\n"
        "citations: {}\n",
        encoding="utf-8",
    )
    out = tmp_path / "csv"
    code = main(
        ["export", str(tmp_path / "runs" / "keyword"), "--out", str(out), "--targets", str(targets)]
    )
    assert code == 0
    assert read_csv(out / "categories.csv") == []
    header = (out / "categories.csv").read_text(encoding="utf-8").splitlines()
    assert header == [
        "run_id,judge_id,judge_label,category,title,n,tp,fp,fn,precision,recall,recall_lo,recall_hi,f1,n_block,block_recall,block_recall_lo,block_recall_hi"
    ]
    (judge,) = read_csv(out / "judges.csv")
    assert (judge["n"], judge["verdict_agree"]) == ("2", "2")


def test_every_run_has_its_dataset_files_checked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Two runs name different copies of the same records; a lost copy fails the run naming it."""
    monkeypatch.chdir(tmp_path)
    for name in ("a.jsonl", "b.jsonl"):
        (tmp_path / name).write_bytes(DATASET.read_bytes())
    for name, judge_args in (
        ("a", ["keyword", "--rules", str(KEYWORDS)]),
        ("b", ["recorded", "--recording", str(RECORDING)]),
    ):
        assert (
            main(
                [
                    *("eval", f"{name}.jsonl", "--judge", *judge_args),
                    *("--out", "runs", "--run-id", name),
                ]
            )
            == 0
        )
    (tmp_path / "b.jsonl").unlink()
    code = main(["export", "runs/a", "runs/b", "--out", "csv", "--targets", str(TARGETS)])
    assert code == 1
    assert "runs/b: dataset file b.jsonl is missing" in capsys.readouterr().err


def run_recorded(out: Path, recording: Path, run_id: str = "recorded") -> Path:
    assert (
        main(
            [
                *("eval", str(DATASET), "--judge", "recorded", "--recording", str(recording)),
                *("--out", str(out), "--run-id", run_id),
            ]
        )
        == 0
    )
    return out / run_id


def test_a_recording_missing_an_input_still_exports_with_its_judge_error(tmp_path: Path) -> None:
    """The recorded judge signs the missing-input error itself; that is not a second judge."""
    lines = RECORDING.read_text(encoding="utf-8").splitlines()
    kept = [line for line in lines if '"text": "Screen out alpha buyers."' not in line]
    assert len(kept) == len(lines) - 1
    partial = tmp_path / "partial.jsonl"
    partial.write_text("".join(line + "\n" for line in kept), encoding="utf-8")
    run = run_recorded(tmp_path / "runs", partial)
    out = tmp_path / "csv"
    targets = fixture_targets(tmp_path)
    code = main(["export", str(run), "--out", str(out), "--targets", str(targets)])
    assert code == 0
    (judge,) = read_csv(out / "judges.csv")
    assert judge["judge_label"] == "fixture-judge, recorded"
    assert judge["judge_errors"] == "2"
    by_id = {row["id"]: row for row in read_csv(out / "items.csv")}
    assert by_id["fx-in-10"]["error"] == "no recorded judgment for this input"
    assert by_id["fx-in-10"]["outcome"] == "judge error"


def test_a_recording_whose_judgments_name_two_producers_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    lines = RECORDING.read_text(encoding="utf-8").splitlines()
    mixed = [
        line.replace('"judge_id": "fixture-judge"', '"judge_id": "other-judge"', 1)
        if '"text": "Screen out alpha buyers."' in line
        else line
        for line in lines
    ]
    assert mixed != lines
    recording = tmp_path / "mixed.jsonl"
    recording.write_text("".join(line + "\n" for line in mixed), encoding="utf-8")
    run = run_recorded(tmp_path / "runs", recording)
    targets = fixture_targets(tmp_path)
    code = main(["export", str(run), "--out", str(tmp_path / "csv"), "--targets", str(targets)])
    assert code == 1
    assert "mixes judges ['fixture-judge', 'other-judge']" in capsys.readouterr().err
