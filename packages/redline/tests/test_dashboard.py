"""The committed dashboard tables and the README's results block are what the engine computes.

The recipe is fixed here: every dataset file under the Fair Housing seeds, judged by the
keyword rules and by each committed recording, exported together. The test regenerates
all of it in a temporary directory and compares, column by column, with what is committed
under `dashboard/sources/results/`, ignoring only the columns that change on every run
(the engine commit and the run times). Until results are committed, the README must say
so in the same block the export would fill.
"""

import csv
from pathlib import Path

import pytest

from redline.cli import main
from redline.export import README_BEGIN, README_END, export_runs, render_readme_block

from .conftest import TARGETS

ROOT = TARGETS.parent
README = ROOT / "README.md"
RESULTS = ROOT / "dashboard" / "sources" / "results"
JUDGES = RESULTS / "judges.csv"
TARGET = "fair-housing"
SEEDS = sorted((TARGETS / TARGET / "seeds").glob("*.jsonl"))
KEYWORDS = TARGETS / TARGET / "keywords.json"
RECORDINGS = sorted((TARGETS / TARGET / "recordings").glob("*.jsonl"))
VOLATILE = {"provenance.csv": {"git_sha", "started", "finished"}}

Row = dict[str, str]


def read_csv(path: Path) -> list[Row]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def strip(row: Row, ignore: set[str]) -> Row:
    return {k: v for k, v in row.items() if k not in ignore}


def readme_block() -> str:
    text = README.read_text(encoding="utf-8")
    begin, end = text.index(README_BEGIN), text.index(README_END) + len(README_END)
    return text[begin:end] + "\n"


def regenerate(out: Path) -> list[Path]:
    """Run the fixed recipe from the repository root, as the README documents it.

    Returns the run directories, keyword first. Paths are relative to the root so the
    provenance table records the same file names a human's run would.
    """
    files = [str(path.relative_to(ROOT)) for path in SEEDS]
    runs = [out / "keyword"]
    code = main(
        [
            *("eval", *files, "--judge", "keyword", "--rules", str(KEYWORDS.relative_to(ROOT))),
            *("--out", str(out), "--run-id", "keyword"),
        ]
    )
    assert code == 0, "the keyword eval over the committed seeds must succeed"
    for recording in RECORDINGS:
        run_id = recording.stem
        code = main(
            [
                *("eval", *files, "--judge", "recorded"),
                *("--recording", str(recording.relative_to(ROOT))),
                *("--out", str(out), "--run-id", run_id),
            ]
        )
        assert code == 0, f"the recorded eval of {recording.name} must succeed"
        runs.append(out / run_id)
    return runs


@pytest.mark.skipif(not JUDGES.exists(), reason="no results committed yet")
def test_committed_tables_match_a_fresh_export(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(ROOT)
    runs = regenerate(tmp_path / "runs")
    export = export_runs(runs, targets_dir=TARGETS)
    fresh = tmp_path / "csv"
    export.write(fresh)

    committed = sorted(path.name for path in RESULTS.glob("*.csv"))
    assert committed == sorted(path.name for path in fresh.glob("*.csv"))
    for name in committed:
        ignore = VOLATILE.get(name, set())
        theirs = [strip(row, ignore) for row in read_csv(RESULTS / name)]
        ours = [strip(row, ignore) for row in read_csv(fresh / name)]
        assert theirs == ours, f"{name} differs from a fresh export; rerun redline export"

    assert readme_block() == render_readme_block(export), "README block differs; rerun export"


@pytest.mark.skipif(JUDGES.exists(), reason="results are committed")
def test_readme_says_results_are_not_generated_yet() -> None:
    block = readme_block()
    assert "not generated yet" in block
    assert "%" not in block and not any(ch.isdigit() for ch in block.split("\n", 1)[1])
