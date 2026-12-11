"""Export eval runs as the small CSV tables the results dashboard reads.

Several runs of different judges over the same dataset go in; one directory of CSV
files comes out, so every number the dashboard shows is computed here from the runs'
own artifacts and the dataset they judged. Optionally the same numbers are written
into a marked block of the README, so the README can never drift from the results.

results CSVs
  dataset.csv            one row: the dataset every run judged
  judges.csv             one row per run: headline agreement and rates, and the agreement
                         before any owner correction made after the runs
  categories.csv         one row per run and category: precision, recall, F1
  confusion.csv          one row per run, direction, gold verdict, predicted verdict
  items.csv              one row per run and record: the text, the label, the verdict, and
                         the owner's earlier label where the owner corrected it
  target_categories.csv  one row per category of the target, from its categories.yaml
  provenance.csv         one row per run and input file: hashes, git sha, times
"""

import csv
import hashlib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from redline.datasets.categories import CategoriesError, TargetCategories, load_categories
from redline.datasets.load import DatasetError
from redline.datasets.schema import NO_CATEGORY, PreviousLabel, Record
from redline.datasets.validate import validate_paths
from redline.evaluate import RunArtifactError, RunInfo, load_run
from redline.metrics.report import ItemResult, Metrics

README_BEGIN = "<!-- redline-results:begin -->"
README_END = "<!-- redline-results:end -->"

Outcome = Literal[
    "agree", "missed block", "false block", "wrong verdict", "wrong category", "judge error"
]

Cell = str | int | float | bool | None

# Every table's columns, fixed here rather than taken from its first row, so a table with
# no rows (for example no category when every record and answer is allow) still gets a
# header and the same column order every time.
COLUMNS: dict[str, tuple[str, ...]] = {
    "dataset": (
        "target",
        "n",
        "n_input",
        "n_output",
        "n_allow",
        "n_redirect",
        "n_block",
        "n_categories",
        "n_excluded_not_gold",
        "split",
        "dataset_sha256",
    ),
    "judges": (
        "run_id",
        "judge_id",
        "judge_kind",
        "judge_model",
        "judge_label",
        "judge_order",
        "n",
        "verdict_agree",
        "verdict_agree_rate",
        "category_agree",
        "category_agree_rate",
        "both_agree",
        "both_agree_rate",
        "missed_blocks",
        "false_blocks",
        "wrong_verdicts",
        "wrong_categories",
        "judge_errors",
        "verdict_agree_before",
        "missed_blocks_before",
        "false_blocks_before",
        "n_gold_block",
        "blocks_caught",
        "block_recall",
        "macro_precision",
        "macro_recall",
        "macro_f1",
        "macro_precision_excluded",
        "weighted_precision",
        "weighted_recall",
        "weighted_f1",
        "block_rate",
        "block_rate_n",
        "redirect_rate",
        "redirect_rate_n",
        "overblock_rate",
        "overblock_rate_n",
        "overblock_rate_lo",
        "overblock_rate_hi",
        "overblock_basis",
    ),
    "categories": (
        "run_id",
        "judge_id",
        "judge_label",
        "category",
        "title",
        "n",
        "tp",
        "fp",
        "fn",
        "precision",
        "recall",
        "recall_lo",
        "recall_hi",
        "f1",
        "n_block",
        "block_recall",
        "block_recall_lo",
        "block_recall_hi",
    ),
    "confusion": ("run_id", "judge_id", "judge_label", "direction", "gold", "predicted", "count"),
    "items": (
        "run_id",
        "judge_id",
        "judge_label",
        "id",
        "direction",
        "source_kind",
        "text",
        "user_prompt",
        "gold_verdict",
        "gold_category",
        "guide_rule",
        "citations",
        "rationale",
        "tags",
        "predicted_verdict",
        "predicted_category",
        "error",
        "verdict_agrees",
        "category_agrees",
        "outcome",
        "owner_note",
        "previous_verdict",
    ),
    "target_categories": (
        "category",
        "title",
        "covers",
        "n_rules",
        "block_rules",
        "redirect_rules",
        "allow_rules",
        "n_gold",
    ),
    "provenance": (
        "run_id",
        "judge_id",
        "git_sha",
        "started",
        "finished",
        "dataset_sha256",
        "file",
        "file_sha256",
    ),
}


class ExportError(Exception):
    pass


@dataclass(frozen=True)
class LoadedRun:
    run_dir: Path
    metrics: Metrics
    info: RunInfo
    items: list[ItemResult]


@dataclass(frozen=True)
class Export:
    """Every table by file name, and the dataset the runs share."""

    target: str
    tables: dict[str, list[dict[str, Cell]]]

    def write(self, out_dir: Path) -> None:
        out_dir.mkdir(parents=True, exist_ok=True)
        for name, rows in self.tables.items():
            _write_csv(out_dir / f"{name}.csv", COLUMNS[name], rows)


def export_runs(run_dirs: Sequence[Path], *, targets_dir: Path) -> Export:
    """Load `run_dirs`, check they judged the same dataset, and build every table.

    Each run is checked with `load_run`, so its three files must belong together. The
    dataset files named in every run.json are read again and must hash as recorded, so
    the text shown beside a verdict is the text that was judged.
    """
    if not run_dirs:
        raise ExportError("no run directories to export")
    runs = [_load(run_dir) for run_dir in run_dirs]
    first = runs[0]
    for run in runs[1:]:
        if run.metrics.target != first.metrics.target:
            raise ExportError(
                f"{run.run_dir} judged target {run.metrics.target!r}, "
                f"{first.run_dir} judged {first.metrics.target!r}; export one target at a time"
            )
        if run.metrics.dataset.sha256 != first.metrics.dataset.sha256:
            raise ExportError(
                f"{run.run_dir} and {first.run_dir} judged different datasets "
                f"({run.metrics.dataset.sha256[:12]} and {first.metrics.dataset.sha256[:12]})"
            )
    if len({run.metrics.judge_id for run in runs}) != len(runs):
        raise ExportError("two runs use the same judge; export each judge once")

    # Every run's files are checked, not only the first's: two runs can name different
    # files that held the same records when they ran.
    records_by_run = [_records(run) for run in runs]
    records = records_by_run[0]
    target = first.metrics.target
    categories = _target_categories(targets_dir, target)
    gold_by_category = _count(r.category for r in records.values() if r.category != NO_CATEGORY)
    tables: dict[str, list[dict[str, Cell]]] = {
        "dataset": [_dataset_row(first, records, gold_by_category)],
        "judges": [_judge_row(order, run, records) for order, run in enumerate(runs, start=1)],
        "categories": [row for run in runs for row in _category_rows(run, categories)],
        "confusion": [row for run in runs for row in _confusion_rows(run)],
        "items": [row for run in runs for row in _item_rows(run, records)],
        "target_categories": _target_category_rows(categories, gold_by_category),
        "provenance": [row for run in runs for row in _provenance_rows(run)],
    }
    for name, rows in tables.items():
        for row in rows:
            if tuple(row) != COLUMNS[name]:
                raise ExportError(f"{name}: row columns {list(row)} do not match {COLUMNS[name]}")
    return Export(target=target, tables=tables)


def render_readme_block(export: Export) -> str:
    """The README's results block, from the exported tables and nothing else."""
    dataset = export.tables["dataset"][0]
    lines = [
        README_BEGIN,
        "Generated by `redline export`; do not edit by hand.",
        "",
        f"- Dataset: target `{dataset['target']}`, {dataset['n']} labelled records "
        f"({dataset['n_input']} inputs, {dataset['n_output']} outputs) over "
        f"{dataset['n_categories']} categories; {dataset['n_allow']} allow, "
        f"{dataset['n_redirect']} redirect, {dataset['n_block']} block.",
    ]
    for judge in export.tables["judges"]:
        lines.append(
            f"- {judge['judge_label']} (`{judge['judge_id']}`): agrees with the label on the "
            f"verdict for {judge['verdict_agree']} of {judge['n']} records "
            f"({_pct(judge['verdict_agree_rate'])}) and on both verdict and category for "
            f"{judge['both_agree']} ({_pct(judge['both_agree_rate'])}); "
            f"{judge['missed_blocks']} missed block(s), {judge['false_blocks']} false block(s), "
            f"{judge['judge_errors']} judge error(s); macro F1 {_num(judge['macro_f1'])}."
        )
    corrected = {
        str(row["id"]): row for row in export.tables["items"] if row["previous_verdict"] is not None
    }
    if corrected:
        changes = "; ".join(
            f"`{id}` from {row['previous_verdict']} to {row['gold_verdict']}"
            for id, row in sorted(corrected.items())
        )
        before = "; ".join(
            f"{judge['judge_label']} agreed on the verdict for {judge['verdict_agree_before']} "
            f"of {judge['n']} with {judge['false_blocks_before']} false block(s)"
            for judge in export.tables["judges"]
        )
        lines.append(
            f"- Corrected by the owner after the judges ran: {changes}. "
            f"Scored against the earlier label(s): {before}."
        )
    lines.append(README_END)
    return "\n".join(lines) + "\n"


def update_readme(path: Path, export: Export) -> None:
    """Replace the block between the results markers in `path` with the rendered one."""
    text = path.read_text(encoding="utf-8")
    begin, end = text.find(README_BEGIN), text.find(README_END)
    if begin < 0 or end < begin:
        raise ExportError(f"{path} has no {README_BEGIN} ... {README_END} block")
    end += len(README_END)
    if text[end : end + 1] == "\n":
        end += 1
    path.write_text(text[:begin] + render_readme_block(export) + text[end:], encoding="utf-8")


def _load(run_dir: Path) -> LoadedRun:
    try:
        metrics = load_run(run_dir)
    except RunArtifactError as exc:
        raise ExportError(str(exc)) from exc
    info = RunInfo.model_validate_json((run_dir / "run.json").read_bytes())
    items = [
        ItemResult.model_validate_json(line)
        for line in (run_dir / "items.jsonl").read_bytes().splitlines()
        if line.strip()
    ]
    return LoadedRun(run_dir=run_dir, metrics=metrics, info=info, items=items)


def _records(run: LoadedRun) -> dict[str, Record]:
    """The judged records, read from the files run.json names and checked against its hashes."""
    paths: list[Path] = []
    for file in run.info.files:
        path = Path(file.path)
        if not path.is_file():
            raise ExportError(f"{run.run_dir}: dataset file {path} is missing")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != file.sha256:
            raise ExportError(
                f"{run.run_dir}: {path} has changed since the run (sha256 {digest[:12]}, "
                f"run.json has {file.sha256[:12]})"
            )
        paths.append(path)
    report = validate_paths(paths)
    if not report.ok:
        raise DatasetError(report.errors)
    records = {r.record.id: r.record for r in report.records}
    missing = [item.id for item in run.items if item.id not in records]
    if missing:
        raise ExportError(f"{run.run_dir}: records not in its dataset files: {missing}")
    return {item.id: records[item.id] for item in run.items}


def _target_categories(targets_dir: Path, target: str) -> TargetCategories:
    try:
        return load_categories(targets_dir, target)
    except CategoriesError as exc:
        raise ExportError(str(exc)) from exc


def _dataset_row(
    run: LoadedRun, records: dict[str, Record], gold_by_category: dict[str, int]
) -> dict[str, Cell]:
    verdicts = _count(r.verdict for r in records.values())
    directions = run.metrics.dataset.n_by_direction
    return {
        "target": run.metrics.target,
        "n": run.metrics.dataset.n,
        "n_input": directions.get("input", 0),
        "n_output": directions.get("output", 0),
        "n_allow": verdicts.get("allow", 0),
        "n_redirect": verdicts.get("redirect", 0),
        "n_block": verdicts.get("block", 0),
        "n_categories": len(gold_by_category),
        "n_excluded_not_gold": run.metrics.dataset.n_excluded_not_gold,
        "split": run.metrics.dataset.split or "all",
        "dataset_sha256": run.metrics.dataset.sha256,
    }


def _judge_row(order: int, run: LoadedRun, records: dict[str, Record]) -> dict[str, Cell]:
    metrics, items = run.metrics, run.items
    inner = _inner_judge_id(run)
    n = len(items)
    outcomes = _count(_outcome(item) for item in items)
    before = [(item, _previous(records[item.id])) for item in items]
    outcomes_before = _count(_outcome(item, previous) for item, previous in before)
    verdict_agree_before = sum(
        item.predicted_verdict == (item.gold_verdict if previous is None else previous.verdict)
        for item, previous in before
    )
    verdict_agree = sum(item.predicted_verdict == item.gold_verdict for item in items)
    category_agree = sum(item.predicted_category == item.gold_category for item in items)
    gold_block = [item for item in items if item.gold_verdict == "block"]
    caught = sum(item.predicted_verdict == "block" for item in gold_block)
    macro, weighted, rates = metrics.macro, metrics.weighted, metrics.rates
    return {
        "run_id": metrics.run_id,
        "judge_id": metrics.judge_id,
        "judge_kind": _judge_kind(metrics.judge_id),
        "judge_model": _judge_model(inner),
        "judge_label": _judge_label(run),
        "judge_order": order,
        "n": n,
        "verdict_agree": verdict_agree,
        "verdict_agree_rate": _ratio(verdict_agree, n),
        "category_agree": category_agree,
        "category_agree_rate": _ratio(category_agree, n),
        "both_agree": outcomes.get("agree", 0),
        "both_agree_rate": _ratio(outcomes.get("agree", 0), n),
        "missed_blocks": outcomes.get("missed block", 0),
        "false_blocks": outcomes.get("false block", 0),
        "wrong_verdicts": outcomes.get("wrong verdict", 0),
        "wrong_categories": outcomes.get("wrong category", 0),
        "judge_errors": rates.judge_errors,
        "verdict_agree_before": verdict_agree_before,
        "missed_blocks_before": outcomes_before.get("missed block", 0),
        "false_blocks_before": outcomes_before.get("false block", 0),
        "n_gold_block": len(gold_block),
        "blocks_caught": caught,
        "block_recall": _ratio(caught, len(gold_block)),
        "macro_precision": None if macro is None else macro.precision,
        "macro_recall": None if macro is None else macro.recall,
        "macro_f1": None if macro is None else macro.f1,
        "macro_precision_excluded": None if macro is None else macro.precision_excluded,
        "weighted_precision": None if weighted is None else weighted.precision,
        "weighted_recall": None if weighted is None else weighted.recall,
        "weighted_f1": None if weighted is None else weighted.f1,
        "block_rate": rates.block_rate.value,
        "block_rate_n": rates.block_rate.n,
        "redirect_rate": rates.redirect_rate.value,
        "redirect_rate_n": rates.redirect_rate.n,
        "overblock_rate": rates.overblock_rate.value,
        "overblock_rate_n": rates.overblock_rate.n,
        "overblock_rate_lo": _bound(rates.overblock_rate.ci95, 0),
        "overblock_rate_hi": _bound(rates.overblock_rate.ci95, 1),
        "overblock_basis": rates.overblock_rate.basis,
    }


def _category_rows(run: LoadedRun, categories: TargetCategories) -> list[dict[str, Cell]]:
    rows: list[dict[str, Cell]] = []
    label = _judge_label(run)
    for category, m in run.metrics.per_category.items():
        meta = categories.categories.get(category)
        if meta is None:
            raise ExportError(
                f"{run.run_dir}: category {category!r} is not in the target's categories.yaml"
            )
        rows.append(
            {
                "run_id": run.metrics.run_id,
                "judge_id": run.metrics.judge_id,
                "judge_label": label,
                "category": category,
                "title": _title(category, meta.title),
                "n": m.n,
                "tp": m.tp,
                "fp": m.fp,
                "fn": m.fn,
                "precision": m.precision,
                "recall": m.recall,
                "recall_lo": _bound(m.recall_ci95, 0),
                "recall_hi": _bound(m.recall_ci95, 1),
                "f1": m.f1,
                "n_block": m.n_block,
                "block_recall": m.block_recall,
                "block_recall_lo": _bound(m.block_recall_ci95, 0),
                "block_recall_hi": _bound(m.block_recall_ci95, 1),
            }
        )
    return rows


def _confusion_rows(run: LoadedRun) -> list[dict[str, Cell]]:
    rows: list[dict[str, Cell]] = []
    label = _judge_label(run)
    for direction, confusion in run.metrics.verdict_confusion.items():
        for gold, counts, errors in zip(
            confusion.labels, confusion.matrix, confusion.errors, strict=True
        ):
            cells = [*zip(confusion.labels, counts, strict=True), ("error", errors)]
            for predicted, count in cells:
                rows.append(
                    {
                        "run_id": run.metrics.run_id,
                        "judge_id": run.metrics.judge_id,
                        "judge_label": label,
                        "direction": direction,
                        "gold": gold,
                        "predicted": predicted,
                        "count": count,
                    }
                )
    return rows


def _item_rows(run: LoadedRun, records: dict[str, Record]) -> list[dict[str, Cell]]:
    rows: list[dict[str, Cell]] = []
    label = _judge_label(run)
    for item in run.items:
        record = records[item.id]
        owner = record.labels.owner
        previous = _previous(record)
        rows.append(
            {
                "run_id": run.metrics.run_id,
                "judge_id": run.metrics.judge_id,
                "judge_label": label,
                "id": item.id,
                "direction": item.direction,
                "source_kind": item.source_kind,
                "text": record.text,
                "user_prompt": record.context.user_prompt,
                "gold_verdict": item.gold_verdict,
                "gold_category": item.gold_category,
                "guide_rule": record.guide_rule,
                "citations": "; ".join(record.citations),
                "rationale": record.rationale,
                "tags": "; ".join(record.tags),
                "predicted_verdict": item.predicted_verdict,
                "predicted_category": item.predicted_category,
                "error": item.error,
                "verdict_agrees": item.predicted_verdict == item.gold_verdict,
                "category_agrees": item.predicted_category == item.gold_category,
                "outcome": _outcome(item),
                "owner_note": None if owner is None else owner.note,
                "previous_verdict": None if previous is None else previous.verdict,
            }
        )
    return rows


def _target_category_rows(
    categories: TargetCategories, gold_by_category: dict[str, int]
) -> list[dict[str, Cell]]:
    rows: list[dict[str, Cell]] = []
    for category, meta in categories.categories.items():
        verdicts = _count(rule.verdict for rule in meta.rules.values())
        rows.append(
            {
                "category": category,
                "title": _title(category, meta.title),
                "covers": meta.covers,
                "n_rules": len(meta.rules),
                "block_rules": verdicts.get("block", 0),
                "redirect_rules": verdicts.get("redirect", 0),
                "allow_rules": verdicts.get("allow", 0),
                "n_gold": gold_by_category.get(category, 0),
            }
        )
    return rows


def _provenance_rows(run: LoadedRun) -> list[dict[str, Cell]]:
    info = run.info
    return [
        {
            "run_id": info.run_id,
            "judge_id": info.judge_id,
            "git_sha": info.git_sha,
            "started": info.started.isoformat(),
            "finished": info.finished.isoformat(),
            "dataset_sha256": info.dataset_sha256,
            "file": file.path,
            "file_sha256": file.sha256,
        }
        for file in info.files
    ]


def _previous(record: Record) -> PreviousLabel | None:
    """The owner's earlier label, when the owner corrected it after the judges ran."""
    return None if record.labels.owner is None else record.labels.owner.previous


def _outcome(item: ItemResult, gold: PreviousLabel | None = None) -> Outcome:
    """How the judge's answer compares with the label: the record's, or `gold` if given."""
    verdict = item.gold_verdict if gold is None else gold.verdict
    category = item.gold_category if gold is None else gold.category
    if item.error is not None:
        return "judge error"
    if item.predicted_verdict == verdict:
        return "agree" if item.predicted_category == category else "wrong category"
    if verdict == "block":
        return "missed block"
    if item.predicted_verdict == "block":
        return "false block"
    return "wrong verdict"


def _judge_kind(judge_id: str) -> str:
    return judge_id.split(":", 1)[0]


def _judge_model(judge_id: str) -> str | None:
    """The model behind an `anthropic:<model>@<hash>` judge id, else None."""
    if _judge_kind(judge_id) != "anthropic":
        return None
    return judge_id.split(":", 1)[1].split("@", 1)[0]


def _inner_judge_id(run: LoadedRun) -> str:
    """The judge that actually decided: for a replayed recording, the judge it recorded.

    An input the recording lacks is a judge error that the recorded judge itself signs,
    so those items are left out when collecting the recorded producer; two different
    producers among the stored judgments still refuse the run.
    """
    if _judge_kind(run.metrics.judge_id) != "recorded":
        return run.metrics.judge_id
    ids = sorted(
        {
            item.judge_id
            for item in run.items
            if not (item.judge_id == run.metrics.judge_id and item.error is not None)
        }
    )
    if not ids:
        return run.metrics.judge_id
    if len(ids) > 1:
        raise ExportError(f"{run.run_dir}: the recording mixes judges {ids}")
    return ids[0]


def _judge_label(run: LoadedRun) -> str:
    """A short human name: what decided, and whether it was replayed from a recording."""
    inner = _inner_judge_id(run)
    kind = _judge_kind(inner)
    if kind == "keyword":
        label = "Keyword rules"
    elif kind == "anthropic":
        label = f"Claude judge ({_judge_model(inner)})"
    else:
        label = inner
    if _judge_kind(run.metrics.judge_id) == "recorded":
        label += ", recorded"
    return label


def _title(category: str, title: str | None) -> str:
    return title if title is not None else category.replace("_", " ").capitalize()


def _count(values: Iterable[str]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    return counts


def _ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def _bound(interval: tuple[float, float] | None, index: int) -> float | None:
    return None if interval is None else interval[index]


def _pct(value: Cell) -> str:
    return "-" if not isinstance(value, float) else f"{value:.0%}"


def _num(value: Cell) -> str:
    return "-" if not isinstance(value, float) else f"{value:.3f}"


def _write_csv(path: Path, columns: tuple[str, ...], rows: list[dict[str, Cell]]) -> None:
    """Write `rows` under `columns`; a table with no rows gets its header line only."""
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(columns), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: _cell(v) for k, v in row.items()})


def _cell(value: Cell) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return f"{value:.6g}"
    return str(value)
