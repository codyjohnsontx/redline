# Redline

An AI-safety lab in the open: guardrails for AI assistants, and an evaluation engine that measures them against hand-labelled ground truth instead of trusting them.

The engine judges one record at a time, a user message or an assistant reply, and says whether to allow, redirect, or block it. Every judge is scored the same way: labelled datasets, per-category precision, recall, and F1, verdict confusion matrices, and an overblock rate on lawful look-alikes. The first target is a Fair Housing real-estate assistant, judged against HUD's published guidance.

Work in progress. The engine, the Fair Housing label guide, and the results dashboard exist; the runtime guardrail and more targets do not yet.

## Results

The results are published as a static dashboard built from [`dashboard/`](dashboard/): what is being checked, how each judge is scored against the labels, how often each one agrees, and every disagreement in full. It reads the CSV tables in `dashboard/sources/results/`, which `redline export` writes from committed eval runs; nothing on the page calls a model. The block below is written by the same command, so these numbers can never be typed by hand, and `tests/test_dashboard.py` fails if the committed tables or this block drift from what the engine computes.

<!-- redline-results:begin -->
Results are not generated yet: the Fair Housing records are awaiting the owner's label sign-off.
<!-- redline-results:end -->

## Fair Housing target

The first target lives in [`targets/fair-housing/`](targets/fair-housing/). Its [label guide](targets/fair-housing/LABEL_GUIDE.md) defines twelve categories and the rules that every record with a category points to (`allow` records have category `none` and no rule), each rule tied to the statute, regulation, or guidance it rests on; [`categories.yaml`](targets/fair-housing/categories.yaml) holds the same rules and citations as data. The guide is a demonstration against published guidance, not legal advice and not a legal-compliance claim. What each verdict means is recorded in [docs/adr/0001-verdict-semantics.md](docs/adr/0001-verdict-semantics.md).

The hand-written records are in [`targets/fair-housing/seeds/`](targets/fair-housing/seeds/): `examples.jsonl` holds one worked example per category, and `hard-negatives.jsonl` holds compliant look-alikes, lawful requests and correct replies written to look risky to a naive filter, so that over-blocking can be measured. A record is scored only once it is gold (`labels.gold_basis` set), which the owner's audit decides.

[`keywords.json`](targets/fair-housing/keywords.json) is the keyword judge's baseline: the word list in the guide's Appendix B, one pattern per term, matched as a whole word, case-insensitively. A pattern also lists the term's regular plural (Catholics, Jews, American Indians) and accepts a hyphen or any whitespace between the words of a multiword term (Mexican-American, physically-fit); there is no general stemming. Each keyword rule's id is the guide rule it applies. Words listed under a protected class use that class's `block` rule (RC-1, RL-1, NO-1, FS-1, DS-1). The catch words use AD-2 `redirect` and apply only to input. Appendix B entries that list no words (sex, symbols, colloquialisms) are left out. So are the house-of-worship references, which the guide allows (RL-4), and the facility names, to which it assigns no rule. The rules are not tuned against any dataset: they are meant as an honest, naive floor.

## Development

The engine is a Python 3.12 library in a [uv](https://docs.astral.sh/uv/) workspace, under `packages/redline`.

```sh
uv sync                   # create .venv with the engine and dev tools
uv run pytest             # tests
uv run ruff check .       # lint
uv run ruff format .      # format
uv run pyright            # type-check
```

Every dataset record is one JSON object per line, defined in `packages/redline/redline/datasets/schema.py`. Check dataset files with:

```sh
uv run redline validate packages/redline/tests/fixtures/samples.jsonl
```

It prints `ok` and exits 0 when every record is valid, and otherwise lists each error as `file:line: field: problem` and exits 1. A path that is not a file, or a `--targets` path that is not a directory, exits 2.

Files passed together are validated as one dataset, so every `source.parent_id` must name a seed record of the same target in one of them. Each record's `category`, `secondary_categories`, `labels.second.category`, `guide_rule`, and `citations` must also exist in its target's `categories.yaml` (`category` and `labels.second.category` may also be `none`): categories are keys under `categories`, the rule is one of that category's `rules`, and each citation is a key under `citations`. `validate` reads `targets/<target>/categories.yaml` relative to the working directory; `--targets DIR` points it elsewhere. CI validates the samples, and all of `targets/*/seeds/*.jsonl` and `targets/*/data/*.jsonl` together.

### Judges

Three judges ship with the engine. Two run offline, with no network and no credentials, and are the only ones tests and CI ever run:

- `--judge keyword --rules FILE` is a regex baseline whose rules are a target's JSON file (see `packages/redline/redline/judges/keyword.py` for the format).
- `--judge recorded --recording FILE` replays judgments from a JSONL recording of `{"input": ..., "judgment": ...}` lines, matched by input content.

The third asks a hosted Claude model to label records against the target's own guide, and exists only to make recordings:

```sh
uv run redline record targets/fair-housing/seeds/*.jsonl --model claude-haiku-5-5 \
  --out targets/fair-housing/recordings/claude-haiku-5-5.jsonl
```

`redline record` judges every gold record once and writes the recording; `redline eval --judge recorded` then replays it as often as needed at no cost. The prompt is built from `targets/<target>/categories.yaml` and the label guide it names (`packages/redline/redline/judges/anthropic.py`); no category or rule is written in Python. The model's answer is constrained to a verdict, a category, and a one-line rationale; an inconsistent answer, a refusal, or an API error is recorded as a judge error. Credentials come from `ANTHROPIC_API_KEY` or the Anthropic SDK's own lookup and are never printed or written to the recording. The command refuses to overwrite an existing recording.

### Eval and report

Run a judge over a dataset and summarize the run with:

```sh
uv run redline eval packages/redline/tests/fixtures/eval/dataset.jsonl \
  --judge recorded --recording packages/redline/tests/fixtures/eval/recording.jsonl
uv run redline report results/<run_id>
```

`redline eval` judges every gold record (records not yet gold are excluded and counted) and writes `results/<run_id>/` with `metrics.json` (verdict confusion matrices, per-category precision, recall, and F1 with Wilson 95% intervals, the macro average as the headline number with the support-weighted average shown for comparison, block, redirect, and overblock rates, judge errors, cost, and latency), `items.jsonl` (one line per record), and `run.json` (git sha, judge id, input file hashes, split, record count, dataset hashes overall and per split, start and finish times, cost). `--split` limits the run to one split. `redline report` prints a run as Markdown, and refuses a run directory whose three files do not belong together (a different run, judge, split, or dataset hash, or items that do not compute to the metrics).

Cost and token figures are totals only when every item reported usage with a price; otherwise they are labelled partial, with how many items and usage records they cover. Average precision leaves out categories that were never predicted, whose precision is undefined, and the report says how many; average recall and F1 cover every category with gold positives.

A judge error counts as a miss for per-category recall and block recall. The block, redirect, and overblock rates count only what the judge actually said, so errors are left out of them; the overblock rate reports its basis's judge error rate beside it. The overblock rate counts only gold `allow` records of source kind `hard_negative` or `playground`. Latency p50 and p95 cover every record whose judge call was measured, errored and timed-out calls included; a record that made no call (for example one missing from a recording) has no latency and is left out. The report states how many records were measured, how many of those errored, and how many were unmeasured.

### Export and dashboard

`redline export` turns several runs of the same dataset into the dashboard's tables:

```sh
uv run redline export results/keyword results/claude-haiku-5-5 \
  --out dashboard/sources/results --readme README.md
```

It loads each run with the same checks as `report`, refuses runs that judged different datasets or the same judge twice, re-reads the dataset files named in each `run.json` and refuses if their hashes have changed, and writes `dataset.csv`, `judges.csv`, `categories.csv`, `confusion.csv`, `items.csv` (every record's text, label, and each judge's verdict), `target_categories.csv` (from the target's `categories.yaml`), and `provenance.csv`. With `--readme` it also rewrites the block between the `redline-results` markers above.

The dashboard is an [Evidence](https://evidence.dev) site in `dashboard/`, in the same style as the lab's forecasting dashboards. Node 22:

```sh
cd dashboard
npm ci
npm run sources   # turn the CSV files into the site's data
npm run dev       # live preview at http://localhost:3000
npm run build     # static site in build/
```

`dashboard/vercel.json` holds the install, build, and output settings for deploying `dashboard/` as the project root on Vercel.

## License

Code is MIT licensed. See [LICENSE](LICENSE). Datasets under `targets/*/data/` and the label guides are licensed CC BY-NC 4.0; see [DATA_LICENSE.md](DATA_LICENSE.md). The test split is not published; see [NOTICE](NOTICE).
