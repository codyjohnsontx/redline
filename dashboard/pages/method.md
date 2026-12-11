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

```sql corrections
select distinct id, text, previous_verdict, gold_verdict, owner_note
from results.items
where previous_verdict is not null
order by id
```

```sql before_after
select judge_label, n, verdict_agree_before, verdict_agree, false_blocks_before, false_blocks,
  missed_blocks_before, missed_blocks
from results.judges
order by judge_order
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
4. **Score, record by record.** The engine compares each judge's answer to the gold label and computes verdict confusion matrices, per-category precision, recall, and F1, with 95% Wilson intervals on recall and on block recall, the macro average as the headline, block and redirect rates, and the overblock rate on hard negatives. It writes one results directory per run with the metrics, every item's result, and a run record with the dataset hashes.
5. **Export for this site.** A separate command reads several runs of the same dataset, refuses runs whose files do not belong together or whose dataset files have changed, and writes the CSV tables these pages read. A test in the repository regenerates the runs and checks that the committed tables match.

## The judges scored here

<DataTable data={judges} rows=all>
  <Column id=judge_label title="Judge" />
  <Column id=judge_id title="Judge id" />
  <Column id=n title="Records" fmt=num0 />
  <Column id=judge_errors title="Errors" fmt=num0 />
</DataTable>

- **Keyword rules** is a regex baseline: a list of words and phrases from the label guide's own appendix, matched whole-word and case-insensitively, each mapped to the guide rule it applies. It is deliberately naive and untuned, so it gives an honest floor for what a real judge must beat.
- **Claude judge** asks a Claude model to label each record against the target's own guide: the prompt is the guide and the category data, the model sees only the text and its context, and its answer is constrained to a verdict, a category, and a one-line rationale. It was run once, in advance, by the dataset owner, and its answers were saved to a recording file committed with the code.
- **Recorded** means the judge's saved answers were replayed, one per input, matched by the text's content. The scoring can be rerun and checked any number of times without calling the model again, and the recording's hash is part of the judge id, so the same id always means the same answers.

A judge id includes a hash of the rules or recording it ran with, so the same id always means the same behaviour.

{#if corrections.length > 0}

## A label corrected after the runs

{#each corrections as c}
<p>
Record {c.id}, "{c.text}", was labelled <span class="verdict {c.previous_verdict}">{c.previous_verdict}</span> when the judges ran, and the owner then corrected it to <span class="verdict {c.gold_verdict}">{c.gold_verdict}</span>. {c.owner_note}
</p>
{/each}

No judge was run again: the same saved answers were scored against both labels. Every other page uses the corrected label; this table shows the result both ways.

<DataTable data={before_after} rows=all wrapTitles=true>
  <Column id=judge_label title="Judge" wrap=true />
  <Column id=n title="Records" fmt=num0 />
  <Column id=verdict_agree_before title="Verdict agrees, earlier label" fmt=num0 />
  <Column id=verdict_agree title="Verdict agrees, corrected label" fmt=num0 />
  <Column id=false_blocks_before title="False blocks, earlier label" fmt=num0 />
  <Column id=false_blocks title="False blocks, corrected label" fmt=num0 />
  <Column id=missed_blocks_before title="Missed blocks, earlier label" fmt=num0 />
  <Column id=missed_blocks title="Missed blocks, corrected label" fmt=num0 />
</DataTable>

{/if}

## Where the data came from

<DataTable data={provenance} rows=all wrapTitles=true>
  <Column id=judge_label title="Judge" wrap=true />
  <Column id=file title="Dataset file" wrap=true />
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
- **One run of one model.** The Claude judge was run once on one day; a model can answer differently on another run or after a model update, and that run would need its own recording. A keyword list is a floor, not a guardrail anyone would ship.
- **One target.** The categories and the law are those of United States fair housing. The guide is a demonstration against published guidance, not legal advice and not a compliance claim.

## Reproduce it

From the repository root, with Python 3.12 and uv:

```shell
uv sync
uv run redline eval <dataset.jsonl> --judge keyword --rules targets/<target>/keywords.json --out results --run-id keyword
uv run redline eval <dataset.jsonl> --judge recorded --recording targets/<target>/recordings/<model>.jsonl --out results --run-id <model>
uv run redline export results/keyword results/<model> --out dashboard/sources/results --readme README.md
uv run pytest
cd dashboard && npm ci && npm run sources && npm run build
```

The README in the repository names the exact files and run ids behind the committed results.
