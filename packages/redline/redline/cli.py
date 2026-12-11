"""The `redline` command line."""

import argparse
import asyncio
import sys
from collections.abc import Sequence
from pathlib import Path

from pydantic import ValidationError

from redline.datasets.categories import CategoriesError
from redline.datasets.load import DatasetError
from redline.datasets.validate import validate_paths
from redline.evaluate import EvalError, RunArtifactError, load_run, run_eval
from redline.export import ExportError, export_runs, update_readme
from redline.judges.anthropic import AnthropicJudge, write_recording
from redline.judges.base import Judge, JudgeInput
from redline.judges.keyword import KeywordJudge
from redline.judges.recorded import RecordedJudge, RecordingError
from redline.metrics.report import render_markdown


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="redline")
    commands = parser.add_subparsers(dest="command", required=True)

    validate = commands.add_parser("validate", help="validate JSONL dataset files")
    validate.add_argument("paths", nargs="+", type=Path, metavar="FILE")
    validate.add_argument(
        "--targets",
        type=Path,
        default=Path("targets"),
        help="directory holding <target>/categories.yaml (default: targets)",
    )

    evaluate = commands.add_parser("eval", help="run a judge over dataset files")
    evaluate.add_argument("paths", nargs="+", type=Path, metavar="FILE")
    evaluate.add_argument("--judge", required=True, choices=["keyword", "recorded"])
    evaluate.add_argument("--rules", type=Path, help="keyword rules JSON (--judge keyword)")
    evaluate.add_argument("--recording", type=Path, help="recorded judgments (--judge recorded)")
    evaluate.add_argument("--split", choices=["train", "val", "test"])
    evaluate.add_argument("--out", type=Path, default=Path("results"), help="default: results")
    evaluate.add_argument("--run-id")
    evaluate.add_argument("--concurrency", type=int, default=8)

    record = commands.add_parser(
        "record",
        help="ask a hosted Claude model to judge the gold records once and save a recording",
    )
    record.add_argument("paths", nargs="+", type=Path, metavar="FILE")
    record.add_argument("--model", required=True, help="Claude model id, such as claude-haiku-5-5")
    record.add_argument("--out", type=Path, required=True, help="recording JSONL to write")
    record.add_argument(
        "--targets",
        type=Path,
        default=Path("targets"),
        help="directory holding <target>/categories.yaml and its guide (default: targets)",
    )
    record.add_argument("--concurrency", type=int, default=4)

    report = commands.add_parser("report", help="summarize an eval run as Markdown")
    report.add_argument("run_dir", type=Path, metavar="RUN_DIR")

    export = commands.add_parser(
        "export", help="write eval runs of one dataset as the dashboard's CSV tables"
    )
    export.add_argument("run_dirs", nargs="+", type=Path, metavar="RUN_DIR")
    export.add_argument("--out", type=Path, required=True, help="directory for the CSV files")
    export.add_argument(
        "--targets",
        type=Path,
        default=Path("targets"),
        help="directory holding <target>/categories.yaml (default: targets)",
    )
    export.add_argument(
        "--readme", type=Path, help="also rewrite this file's redline-results block"
    )

    args = parser.parse_args(argv)
    if args.command == "report":
        return _report(args.run_dir)
    if args.command == "export":
        return _export(args)

    paths: list[Path] = args.paths
    if args.command == "eval":
        judge_file: Path | None = args.rules if args.judge == "keyword" else args.recording
        if judge_file is None:
            flag = "--rules" if args.judge == "keyword" else "--recording"
            print(f"--judge {args.judge} requires {flag}", file=sys.stderr)
            return 2
        paths = [*paths, judge_file]
    missing = [path for path in paths if not path.is_file()]
    if missing:
        for path in missing:
            print(f"{path}: not a file", file=sys.stderr)
        return 2
    if args.command == "validate":
        return _validate(paths, args.targets)
    if args.command == "record":
        return _record(args)
    return _eval(args)


def _validate(paths: list[Path], targets_dir: Path) -> int:
    if not targets_dir.is_dir():
        print(f"{targets_dir}: not a directory", file=sys.stderr)
        return 2
    report = validate_paths(paths, targets_dir)
    for error in report.errors:
        print(error, file=sys.stderr)
    if not report.ok:
        print(f"invalid: {len(report.errors)} error(s) in {len(paths)} file(s)", file=sys.stderr)
        return 1
    print(f"ok: {len(report.records)} record(s) in {len(paths)} file(s)")
    return 0


def _eval(args: argparse.Namespace) -> int:
    try:
        judge: Judge
        if args.judge == "keyword":
            judge = KeywordJudge.from_file(args.rules)
        else:
            judge = RecordedJudge.from_file(args.recording)
    except (ValidationError, RecordingError) as exc:
        print(f"cannot load the {args.judge} judge: {exc}", file=sys.stderr)
        return 1
    if args.concurrency < 1:
        print("--concurrency must be at least 1", file=sys.stderr)
        return 2
    try:
        run = run_eval(
            args.paths,
            judge,
            out_dir=args.out,
            split=args.split,
            run_id=args.run_id,
            concurrency=args.concurrency,
        )
    except DatasetError as exc:
        for error in exc.errors:
            print(error, file=sys.stderr)
        print(f"invalid dataset: {len(exc.errors)} error(s)", file=sys.stderr)
        return 1
    except EvalError as exc:
        print(exc, file=sys.stderr)
        return 1
    metrics = run.metrics
    macro_f1 = "-" if metrics.macro is None else f"{metrics.macro.f1:.3f}"
    print(
        f"wrote {run.run_dir}: n {metrics.dataset.n}, macro F1 {macro_f1}, "
        f"judge errors {metrics.rates.judge_errors}"
    )
    return 0


def _record(args: argparse.Namespace) -> int:
    """Judge every gold record once with a hosted model and write the recording.

    The recording is what `eval --judge recorded` replays, so the model is called once per
    record here and never again. Credentials come from the SDK's own lookup and are never
    printed.
    """
    if args.out.exists():
        print(f"{args.out} already exists; choose another recording path", file=sys.stderr)
        return 1
    if args.concurrency < 1:
        print("--concurrency must be at least 1", file=sys.stderr)
        return 2
    report = validate_paths(args.paths, args.targets)
    if not report.ok:
        for error in report.errors:
            print(error, file=sys.stderr)
        print(f"invalid dataset: {len(report.errors)} error(s)", file=sys.stderr)
        return 1
    gold = [r.record for r in report.records if r.record.labels.gold_basis is not None]
    if not gold:
        print("no gold records to record; audit the labels first", file=sys.stderr)
        return 1
    targets = sorted({r.target for r in gold})
    if len(targets) > 1:
        print(f"records span several targets {targets}; record one at a time", file=sys.stderr)
        return 1
    try:
        judge = AnthropicJudge.from_target(args.targets, targets[0], model=args.model)
    except (CategoriesError, ValueError, OSError) as exc:
        print(f"cannot build the model judge: {exc}", file=sys.stderr)
        return 1
    inputs = [JudgeInput.from_record(r) for r in gold]
    # A recording is replayed by input content, so two records with the same text and
    # context could not both be replayed; refuse before spending anything.
    ids_by_key: dict[str, list[str]] = {}
    for record, judge_input in zip(gold, inputs, strict=True):
        ids_by_key.setdefault(judge_input.key(), []).append(record.id)
    duplicates = [ids for ids in ids_by_key.values() if len(ids) > 1]
    if duplicates:
        for ids in duplicates:
            print(f"records {ids} have the same text and context", file=sys.stderr)
        print(
            "a recording holds one judgment per input; make the records distinct", file=sys.stderr
        )
        return 1
    judgments = asyncio.run(judge.judge_many(inputs, concurrency=args.concurrency))
    errors = sum(j.error is not None for j in judgments)
    if errors == len(judgments):
        first = judgments[0].error
        print(f"every judgment failed ({first}); nothing written", file=sys.stderr)
        return 1
    try:
        write_recording(args.out, list(zip(inputs, judgments, strict=True)))
    except FileExistsError:
        print(f"{args.out} was created meanwhile; nothing overwritten", file=sys.stderr)
        return 1
    tokens = sum(j.usage.tokens_in + j.usage.tokens_out for j in judgments if j.usage is not None)
    print(
        f"wrote {args.out}: {len(judgments)} judgment(s) from {judge.id}, "
        f"{errors} error(s), {tokens} tokens"
    )
    return 0 if errors == 0 else 1


def _export(args: argparse.Namespace) -> int:
    run_dirs: list[Path] = args.run_dirs
    not_dirs = [run_dir for run_dir in run_dirs if not run_dir.is_dir()]
    if not_dirs:
        for run_dir in not_dirs:
            print(f"{run_dir}: not a directory", file=sys.stderr)
        return 2
    if args.readme is not None and not args.readme.is_file():
        print(f"{args.readme}: not a file", file=sys.stderr)
        return 2
    try:
        export = export_runs(run_dirs, targets_dir=args.targets)
        export.write(args.out)
        if args.readme is not None:
            update_readme(args.readme, export)
    except DatasetError as exc:
        for error in exc.errors:
            print(error, file=sys.stderr)
        print(f"invalid dataset: {len(exc.errors)} error(s)", file=sys.stderr)
        return 1
    except ExportError as exc:
        print(exc, file=sys.stderr)
        return 1
    judges = ", ".join(str(row["judge_id"]) for row in export.tables["judges"])
    print(f"wrote {args.out}: target {export.target}, {len(run_dirs)} run(s): {judges}")
    return 0


def _report(run_dir: Path) -> int:
    if not run_dir.is_dir():
        print(f"{run_dir}: not a directory", file=sys.stderr)
        return 2
    try:
        metrics = load_run(run_dir)
    except RunArtifactError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(render_markdown(metrics), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
