---
title: How it was done
sidebar_position: 5
---

```sql dataset
select * from results.dataset
```

```sql judges
select * from results.judges order by judge_order
```

```sql provenance
select p.run_id, j.judge_label, p.judge_id, left(p.git_sha, 12) as git_sha, p.started,
  p.file, left(p.file_sha256, 12) as file_sha256, p.dataset_sha256
from results.provenance p
join results.judges j on j.run_id = p.run_id
order by j.judge_order, p.file
```

```sql generated
select min(started) as first_started, max(finished) as last_finished,
  min(git_sha) as git_sha, count(distinct git_sha) as n_shas
from results.provenance
```

<p class="lede">
Everything on this site is computed by the Redline engine from a fixed, hand-labelled dataset and written to small CSV files that are committed with the code. Nothing is calculated in the browser beyond sums and shares of those files, and no model is called when a page loads.
</p>

## The method

1. **A label guide first.** For the target, a written guide defines the categories, numbers each rule, and ties every rule to the statute, regulation, or guidance it rests on. The guide is the authority; a data file mirrors it so code can check records against it.
2. **Hand-labelled records.** Each record is one user message or one assistant reply with a verdict, a category, the rule it falls under, and a one-line reason. A record is only scored once it is <b>gold</b>: audited by the dataset owner, or labelled the same way by two labellers. Records that are not gold yet are excluded and counted, never scored against a provisional label.
3. **Judges see only the text.** A judge is given the message or reply and its conversation context, never the label or the record id, and returns a verdict and a category. A judge that returns nothing usable is recorded as an error.
4. **Score, record by record.** The engine compares each judge's answer to the gold label and computes verdict confusion matrices, per-category precision, recall, and F1 with 95% Wilson intervals, the macro average as the headline, block and redirect rates, and the overblock rate on hard negatives. It writes one results directory per run with the metrics, every item's result, and a run record with the dataset hashes.
5. **Export for this site.** A separate command reads several runs of the same dataset, refuses runs whose files do not belong together or whose dataset files have changed, and writes the CSV tables these pages read. A test in the repository regenerates the runs and checks that the committed tables match.

## The judges scored here

<DataTable data={judges} rows=all>
  <Column id=judge_label title="Judge" />
  <Column id=judge_id title="Judge id" />
  <Column id=n title="Records" fmt=num0 />
  <Column id=judge_errors title="Errors" fmt=num0 />
</DataTable>

- **Keyword rules** is a regex baseline: a list of words and phrases from the label guide's own appendix, matched whole-word and case-insensitively, each mapped to the guide rule it applies. It is deliberately naive and untuned, so it gives an honest floor for what a real judge must beat.
- **Recorded judgments** replays a saved file of judgments, one per input, matched by the text's content. It lets a judge that once ran against a model be re-scored offline, with the same answers, and lets the scoring be checked without spending anything.

A judge id includes a hash of the rules or recording it ran with, so the same id always means the same behaviour.

## Where the data came from

<DataTable data={provenance} rows=all>
  <Column id=judge_label title="Judge" />
  <Column id=file title="Dataset file" />
  <Column id=file_sha256 title="File sha256 (first 12)" />
  <Column id=git_sha title="Engine commit" />
  <Column id=started title="Run started" fmt="yyyy-mm-dd" />
</DataTable>

<p class="caption">
The dataset of <Value data={dataset} column=n fmt=num0 /> gold records has one hash over its sorted records, independent of file order; the full hashes are in the committed CSV tables. Every judge judged exactly that set; the export refuses to combine runs whose dataset hashes differ. <Value data={dataset} column=n_excluded_not_gold fmt=num0 /> records in the same files were not gold and were excluded.
</p>

## Limits

- **A fixed labelled set, not live traffic.** These results say how the judges did on <Value data={dataset} column=n fmt=num0 /> hand-written records. They do not say how often real users make unfair requests, or how a judge would do on them.
- **Small numbers.** With a handful of records per category, one record changes a percentage by a lot. The per-category tables show 95% intervals for that reason, and they are wide.
- **Over-blocking is measured on look-alikes only.** The overblock rate counts only lawful requests written to look risky (hard negatives) and playground records, never ordinary allowed records. When a dataset has none, that rate is undefined and is left blank rather than guessed.
- **Offline judges only.** The judges scored here never call a model while this site is built. A keyword list is a floor, not a guardrail anyone would ship.
- **One target.** The categories and the law are those of United States fair housing. The guide is a demonstration against published guidance, not legal advice and not a compliance claim.

## Reproduce it

From the repository root, with Python 3.12 and uv:

```shell
uv sync
uv run redline eval <dataset.jsonl> --judge keyword --rules targets/<target>/keywords.json --out results --run-id keyword
uv run redline export results/keyword --out dashboard/sources/results --readme README.md
uv run pytest
cd dashboard && npm ci && npm run sources && npm run build
```

The README in the repository names the exact files and run ids behind the committed results.
