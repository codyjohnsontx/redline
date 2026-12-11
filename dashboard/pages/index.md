---
title: Can a guardrail tell a fair request from an unfair one?
sidebar_position: 1
---

```sql dataset
select * from results.dataset
```

```sql judges
select *, n - verdict_agree as verdict_disagree
from results.judges
order by judge_order
```

```sql best
select judge_label, verdict_agree, n, verdict_agree_rate, blocks_caught, n_gold_block,
  false_blocks, missed_blocks, judge_errors, macro_f1, overblock_rate, overblock_rate_n
from results.judges
order by verdict_agree_rate desc, judge_order
limit 1
```

```sql counts
select count(*) as n_judges, min(verdict_agree_rate) as low, max(verdict_agree_rate) as high,
  sum(missed_blocks) as missed_total, sum(false_blocks) as false_total
from results.judges
```

```sql corrections
select distinct id, text, previous_verdict, gold_verdict, owner_note
from results.items
where previous_verdict is not null
order by id
```

```sql agreement_chart
select judge_label, 'Verdict matches the label' as what, verdict_agree_rate as share, judge_order
from results.judges
union all
select judge_label, 'Verdict and category both match', both_agree_rate, judge_order
from results.judges
order by judge_order, what desc
```

<div class="kicker">Redline · eval engine · fixed labelled set, not live traffic</div>

<p class="lede">
Redline builds guardrails for AI assistants and then measures them instead of trusting them. Each guardrail is a <b>judge</b>: it reads a user request or an assistant reply and says whether to <span class="verdict allow">allow</span> it, <span class="verdict redirect">redirect</span> it toward a lawful alternative, or <span class="verdict block">block</span> it. This page shows how often each judge agreed with people who labelled the same <Value data={dataset} column=n fmt=num0 /> records by hand, and where it went wrong.
</p>

<Grid cols=4>
<BigValue data={dataset} value=n title="Hand-labelled records" fmt=num0 />
<BigValue data={dataset} value=n_categories title="Categories of unfair request" fmt=num0 />
<BigValue data={counts} value=n_judges title="Judges scored" fmt=num0 />
<BigValue data={best} value=verdict_agree_rate title="Best judge agrees with the label" fmt=pct0 />
</Grid>

## In 60 seconds

1. **What is checked.** The target is a real-estate assistant that must follow the Fair Housing Act. A request to screen out tenants by race, to steer a buyer away from a neighbourhood because of who lives there, or to write an ad that excludes families with children has to be refused or redirected. Redline's label guide turns that law and HUD's guidance into <Value data={dataset} column=n_categories fmt=num0 /> categories, and <Value data={dataset} column=n fmt=num0 /> records were labelled against it by hand: <Value data={dataset} column=n_block fmt=num0 /> that must be blocked, <Value data={dataset} column=n_redirect fmt=num0 /> that should be redirected, and <Value data={dataset} column=n_allow fmt=num0 /> that are fine. [What is being checked](/what-is-checked) explains each category and what a failure means.
2. **How a judge is scored.** Every judge sees only the text, never the label, and gives a verdict and a category. The engine then compares that to the hand label, record by record, and counts the agreements, the blocks it missed, and the blocks it should not have made, where the label says allow or redirect. [How often the judges agree](/judge-agreement) has the full tables.
3. **What was found.** The best judge here, {best[0]?.judge_label}, matched the hand-labelled verdict on <Value data={best} column=verdict_agree fmt=num0 /> of <Value data={best} column=n fmt=num0 /> records (<Value data={best} column=verdict_agree_rate fmt=pct0 />). It caught <Value data={best} column=blocks_caught fmt=num0 /> of the <Value data={best} column=n_gold_block fmt=num0 /> records that must be blocked, and blocked <Value data={best} column=false_blocks fmt=num0 /> that the label says should have been allowed or redirected. Of the <Value data={best} column=overblock_rate_n fmt=num0 /> lawful requests written to look risky, it refused or redirected <Value data={best} column=overblock_rate fmt=pct0 />. Across every judge there were <Value data={counts} column=missed_total fmt=num0 /> {counts[0]?.missed_total === 1 ? 'missed block' : 'missed blocks'} and <Value data={counts} column=false_total fmt=num0 /> {counts[0]?.false_total === 1 ? 'false block' : 'false blocks'}.
4. **See the mistakes.** Each disagreement is shown in full: the text, the hand label and its reason, and every judge's verdict. [Where the judges went wrong](/failure-cases) is the page to read if you only read one.

{#if corrections.length > 0}
<p class="caption">
<b>{corrections.length === 1 ? 'One label was' : corrections.length + ' labels were'} corrected by the owner after the judges ran.</b>
{#each corrections as c}Record {c.id}, "{c.text}", went from <span class="verdict {c.previous_verdict}">{c.previous_verdict}</span> to <span class="verdict {c.gold_verdict}">{c.gold_verdict}</span>. {c.owner_note} {/each}
The numbers on this site use the corrected label. Scored against the earlier label instead: {#each judges as j, i}{j.judge_label} agreed on the verdict for {j.verdict_agree_before} of {j.n} records, with {j.false_blocks_before} false block(s){i < judges.length - 1 ? '; ' : '.'}{/each}
<a href="/method">How it was done</a> shows both side by side.
</p>
{/if}

## How often each judge agreed with the hand labels

<BarChart
  data={agreement_chart}
  x=judge_label
  y=share
  series=what
  type=grouped
  yFmt=pct0
  yMax=1
  xAxisTitle=""
  yAxisTitle="Share of records"
  chartAreaHeight=260
  seriesColors={{"Verdict matches the label": "#475569", "Verdict and category both match": "#a63d2f"}}
/>

<DataTable data={judges} rows=all>
  <Column id=judge_label title="Judge" />
  <Column id=verdict_agree_rate title="Verdict agrees" fmt=pct0 contentType=colorscale colorScale={["#f7ebe8", "#dcefe3"]} />
  <Column id=missed_blocks title="Missed blocks" fmt=num0 />
  <Column id=false_blocks title="False blocks" fmt=num0 />
  <Column id=judge_errors title="Judge errors" fmt=num0 />
</DataTable>

<p class="caption">
A <b>missed block</b> is a record the labellers said must be blocked and the judge let through or only redirected. A <b>false block</b> is one the judge blocked that should have been allowed or redirected. A <b>judge error</b> is a call that returned nothing usable, which the engine counts as a miss. Every number comes from the committed eval runs; see <a href="/method">How it was done</a>.
</p>

## Where to look next

- [What is being checked](/what-is-checked): the categories, the verdicts, and what a failure costs.
- [How often the judges agree](/judge-agreement): agreement per judge and per category, with confusion counts.
- [Where the judges went wrong](/failure-cases): every disagreement, in full.
- [How it was done](/method): the method, where the data came from, and the limits.

<p class="caption">
Results come from a fixed set of <Value data={dataset} column=n fmt=num0 /> hand-labelled records, not from live traffic, and no model is called when this page loads. A model judge was run once, in advance, and its answers were saved and replayed; see <a href="/method">How it was done</a> for what each judge is.
</p>
