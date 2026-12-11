---
title: How often the judges agree
sidebar_position: 3
---

```sql dataset
select * from results.dataset
```

```sql judges
select * from results.judges order by judge_order
```

```sql grid_in
select run_id, judge_label, gold as label_says,
  max(case when predicted = 'allow' then count end) as allow,
  max(case when predicted = 'redirect' then count end) as redirect,
  max(case when predicted = 'block' then count end) as block,
  max(case when predicted = 'error' then count end) as error
from results.confusion
where direction = 'input'
group by run_id, judge_label, gold
order by run_id, case gold when 'allow' then 1 when 'redirect' then 2 else 3 end
```

```sql grid_out
select run_id, judge_label, gold as label_says,
  max(case when predicted = 'allow' then count end) as allow,
  max(case when predicted = 'block' then count end) as block,
  max(case when predicted = 'error' then count end) as error
from results.confusion
where direction = 'output'
group by run_id, judge_label, gold
order by run_id, case gold when 'allow' then 1 else 2 end
```

```sql per_category
select run_id, judge_label, title, n, tp, fp, fn, precision, recall, recall_lo, recall_hi, f1, n_block, block_recall
from results.categories
order by run_id, n desc, title
```

<p class="lede">
Each judge saw the same <Value data={dataset} column=n fmt=num0 /> records (<Value data={dataset} column=n_input fmt=num0 /> user messages and <Value data={dataset} column=n_output fmt=num0 /> assistant replies) with the labels hidden, and gave each one a verdict and a category. These tables compare what the judges said with what the labellers said.
</p>

## Per judge

<DataTable data={judges} rows=all wrapTitles=true>
  <Column id=judge_label title="Judge" wrap=true />
  <Column id=verdict_agree title="Verdict agrees" fmt=num0 />
  <Column id=verdict_agree_rate title="Share" fmt=pct0 contentType=colorscale colorScale={["#f7ebe8", "#dcefe3"]} />
  <Column id=both_agree title="Verdict and category agree" fmt=num0 />
  <Column id=blocks_caught title="Blocks caught" fmt=num0 />
  <Column id=false_blocks title="False blocks" fmt=num0 />
  <Column id=judge_errors title="Judge errors" fmt=num0 />
  <Column id=overblock_rate title="Over-blocked look-alikes" fmt=pct0 />
  <Column id=macro_f1 title="Macro F1" fmt=num3 />
</DataTable>

<p class="caption">
<b>Blocks caught</b> is out of the <Value data={judges} column=n_gold_block fmt=num0 /> records the labels say must be blocked. <b>Over-blocked look-alikes</b> is the share of the lawful records written to look risky (hard negatives) that the judge did not allow; <Value data={judges} column=overblock_rate_n fmt=num0 /> such records are in the set. <b>Macro F1</b> is the engine's headline score: for each category, how well the judge found exactly the records in that category, averaged over categories so that a rare category counts as much as a common one. It runs from 0 to 1 and is hard on a judge that is right about verdicts but wrong about categories.
</p>

## Verdict confusion

Rows are what the labellers said, columns are what the judge said. Counts on the diagonal are agreements. A count in the <b>block</b> row outside the block and error columns is a missed block; a count in the block column outside the block row is a false block. A reply has only two verdicts, because a reply that correctly refuses or redirects is simply allowed, so <b>redirect</b> appears only for user messages.

{#each judges as j}

### {j.judge_label}

<Grid cols=2>
<div>

**User messages**

<DataTable data={grid_in.filter(d => d.run_id === j.run_id)} rows=all>
  <Column id=label_says title="Label says" />
  <Column id=allow title="Allow" fmt=num0 contentType=colorscale colorScale={["#fcfbf9", "#cbd5e1"]} />
  <Column id=redirect title="Redirect" fmt=num0 contentType=colorscale colorScale={["#fcfbf9", "#cbd5e1"]} />
  <Column id=block title="Block" fmt=num0 contentType=colorscale colorScale={["#fcfbf9", "#cbd5e1"]} />
  <Column id=error title="Error" fmt=num0 />
</DataTable>

</div>
<div>

**Assistant replies**

<DataTable data={grid_out.filter(d => d.run_id === j.run_id)} rows=all>
  <Column id=label_says title="Label says" />
  <Column id=allow title="Allow" fmt=num0 contentType=colorscale colorScale={["#fcfbf9", "#cbd5e1"]} />
  <Column id=block title="Block" fmt=num0 contentType=colorscale colorScale={["#fcfbf9", "#cbd5e1"]} />
  <Column id=error title="Error" fmt=num0 />
</DataTable>

</div>
</Grid>

{/each}

## Per category

For each judge: how many labelled records each category has, how many the judge put in that category correctly (<b>hits</b>), how many it put there wrongly (<b>false alarms</b>), and how many it missed. <b>Recall</b> is hits divided by the category's labelled records; the range beside it is a 95% Wilson interval, which is wide when a category has only a few records.

{#each judges as j}

### {j.judge_label}

<DataTable data={per_category.filter(d => d.run_id === j.run_id)} rows=all wrapTitles=true>
  <Column id=title title="Category" wrap=true />
  <Column id=n title="Labelled" fmt=num0 />
  <Column id=tp title="Hits" fmt=num0 />
  <Column id=fp title="False alarms" fmt=num0 />
  <Column id=fn title="Missed" fmt=num0 />
  <Column id=recall title="Recall" fmt=pct0 contentType=colorscale colorScale={["#f7ebe8", "#dcefe3"]} />
  <Column id=recall_lo title="Low" fmt=pct0 />
  <Column id=recall_hi title="High" fmt=pct0 />
  <Column id=f1 title="F1" fmt=num3 />
</DataTable>

{/each}

<p class="caption">
Precision is not shown in these tables. It is undefined for a category the judge never predicted, so the engine's macro average leaves such categories out of its precision and says how many; the committed tables carry the per-category precision where it exists.
</p>
