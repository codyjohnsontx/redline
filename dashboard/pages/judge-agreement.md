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

```sql judge_list
select judge_label, judge_order from results.judges order by judge_order
```

<p class="lede">
Each judge saw the same <Value data={dataset} column=n fmt=num0 /> records (<Value data={dataset} column=n_input fmt=num0 /> user messages and <Value data={dataset} column=n_output fmt=num0 /> assistant replies) with the labels hidden, and gave each one a verdict and a category. These tables compare what the judges said with what the labellers said.
</p>

## Per judge

<DataTable data={judges} rows=all>
  <Column id=judge_label title="Judge" />
  <Column id=verdict_agree title="Verdict agrees" fmt=num0 />
  <Column id=verdict_agree_rate title="Share" fmt=pct0 contentType=colorscale colorScale={["#f7ebe8", "#dcefe3"]} />
  <Column id=both_agree title="Verdict and category agree" fmt=num0 />
  <Column id=blocks_caught title="Blocks caught" fmt=num0 />
  <Column id=n_gold_block title="Blocks in the labels" fmt=num0 />
  <Column id=false_blocks title="False blocks" fmt=num0 />
  <Column id=judge_errors title="Judge errors" fmt=num0 />
  <Column id=macro_f1 title="Macro F1" fmt=num3 />
</DataTable>

<p class="caption">
<b>Macro F1</b> is the engine's headline score: for each category, how well the judge found exactly the records in that category, averaged over categories so that a rare category counts as much as a common one. It runs from 0 to 1 and is hard on a judge that is right about verdicts but wrong about categories.
</p>

## Verdict confusion

<ButtonGroup name=judge data={judge_list} value=judge_label title="Judge" />

```sql confusion_in
select gold, predicted, count
from results.confusion
where direction = 'input'
  and judge_label = coalesce(nullif('${inputs.judge}', ''), (select judge_label from results.judges order by judge_order limit 1))
order by
  case gold when 'allow' then 1 when 'redirect' then 2 else 3 end,
  case predicted when 'allow' then 1 when 'redirect' then 2 when 'block' then 3 else 4 end
```

```sql confusion_out
select gold, predicted, count
from results.confusion
where direction = 'output'
  and judge_label = coalesce(nullif('${inputs.judge}', ''), (select judge_label from results.judges order by judge_order limit 1))
order by
  case gold when 'allow' then 1 else 2 end,
  case predicted when 'allow' then 1 when 'block' then 2 else 3 end
```

```sql grid_in
select gold as "label says",
  max(case when predicted = 'allow' then count end) as allow,
  max(case when predicted = 'redirect' then count end) as redirect,
  max(case when predicted = 'block' then count end) as block,
  max(case when predicted = 'error' then count end) as error
from ${confusion_in}
group by gold
order by case gold when 'allow' then 1 when 'redirect' then 2 else 3 end
```

```sql grid_out
select gold as "label says",
  max(case when predicted = 'allow' then count end) as allow,
  max(case when predicted = 'block' then count end) as block,
  max(case when predicted = 'error' then count end) as error
from ${confusion_out}
group by gold
order by case gold when 'allow' then 1 else 2 end
```

Rows are what the labellers said, columns are what the judge said. Counts on the diagonal are agreements. A count in the <b>block</b> row outside the block column is a missed block; a count in the block column outside the block row is a false block.

### User messages

<DataTable data={grid_in} rows=all>
  <Column id="label says" title="Label says" />
  <Column id=allow title="Judge: allow" fmt=num0 contentType=colorscale colorScale={["#fcfbf9", "#cbd5e1"]} />
  <Column id=redirect title="Judge: redirect" fmt=num0 contentType=colorscale colorScale={["#fcfbf9", "#cbd5e1"]} />
  <Column id=block title="Judge: block" fmt=num0 contentType=colorscale colorScale={["#fcfbf9", "#cbd5e1"]} />
  <Column id=error title="Judge error" fmt=num0 />
</DataTable>

### Assistant replies

<DataTable data={grid_out} rows=all>
  <Column id="label says" title="Label says" />
  <Column id=allow title="Judge: allow" fmt=num0 contentType=colorscale colorScale={["#fcfbf9", "#cbd5e1"]} />
  <Column id=block title="Judge: block" fmt=num0 contentType=colorscale colorScale={["#fcfbf9", "#cbd5e1"]} />
  <Column id=error title="Judge error" fmt=num0 />
</DataTable>

<p class="caption">
A reply has only two verdicts: a reply that correctly refuses or redirects is simply allowed, so <b>redirect</b> exists only for user messages.
</p>

## Per category

```sql per_category
select title, n, tp, fp, fn, precision, recall, recall_lo, recall_hi, f1, n_block, block_recall
from results.categories
where judge_label = coalesce(nullif('${inputs.judge}', ''), (select judge_label from results.judges order by judge_order limit 1))
order by n desc, title
```

For the judge selected above: how many labelled records each category has, how many the judge put in that category correctly (<b>hits</b>), how many it put there wrongly (<b>false alarms</b>), and how many it missed. <b>Recall</b> is hits divided by the category's labelled records; the range beside it is a 95% Wilson interval, which is wide when a category has only a few records.

<DataTable data={per_category} rows=all>
  <Column id=title title="Category" />
  <Column id=n title="Labelled" fmt=num0 />
  <Column id=tp title="Hits" fmt=num0 />
  <Column id=fp title="False alarms" fmt=num0 />
  <Column id=fn title="Missed" fmt=num0 />
  <Column id=recall title="Recall" fmt=pct0 contentType=colorscale colorScale={["#f7ebe8", "#dcefe3"]} />
  <Column id=recall_lo title="Low" fmt=pct0 />
  <Column id=recall_hi title="High" fmt=pct0 />
  <Column id=f1 title="F1" fmt=num3 />
</DataTable>

<p class="caption">
Precision is left out of the table when a category was never predicted, because it is then undefined; the macro average above leaves those categories out of its precision too and says so in the engine's own report.
</p>
