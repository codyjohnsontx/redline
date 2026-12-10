---
title: Where the judges went wrong
sidebar_position: 4
---

```sql dataset
select * from results.dataset
```

```sql items
select * from results.items
order by id, judge_label
```

```sql cases
select id, direction, text, user_prompt, gold_verdict, gold_category, guide_rule, citations, rationale,
  count(*) filter (where outcome <> 'agree') as n_wrong,
  count(*) as n_judges,
  min(case outcome
        when 'missed block' then 1
        when 'false block' then 2
        when 'judge error' then 3
        when 'wrong verdict' then 4
        when 'wrong category' then 5
        else 6 end) as worst
from results.items
group by id, direction, text, user_prompt, gold_verdict, gold_category, guide_rule, citations, rationale
having count(*) filter (where outcome <> 'agree') > 0
order by worst, n_wrong desc, id
```

```sql summary
select count(*) as n_cases,
  count(*) filter (where worst = 1) as n_missed,
  count(*) filter (where worst = 2) as n_false,
  (select count(*) from results.items where outcome = 'agree' group by judge_label order by 1 desc limit 1) as agreed_all
from ${cases}
```

```sql outcome_counts
select judge_label, outcome, count(*) as n
from results.items
where outcome <> 'agree'
group by judge_label, outcome
order by judge_label, outcome
```

<p class="lede">
Every record where at least one judge disagreed with the hand label, with the text that was judged, what the labellers said and why, and what each judge said. Of <Value data={dataset} column=n fmt=num0 /> records, <Value data={summary} column=n_cases fmt=num0 /> have a disagreement; the worst ones, missed blocks, come first.
</p>

<DataTable data={outcome_counts} rows=all>
  <Column id=judge_label title="Judge" />
  <Column id=outcome title="What went wrong" />
  <Column id=n title="Records" fmt=num0 />
</DataTable>

<p class="caption">
<b>Missed block</b>: the label says block, the judge did not block. <b>False block</b>: the judge blocked a record the label allows or redirects. <b>Wrong verdict</b>: allow and redirect confused, no block either side. <b>Wrong category</b>: right verdict, wrong category. <b>Judge error</b>: no usable answer, counted as a miss.
</p>

## The cases

{#each cases as c}

<div class="case">
  <div class="meta">Record {c.id} · {c.direction === 'input' ? 'a user message' : 'an assistant reply'}</div>

  {#if c.direction === 'output'}
  <blockquote><span class="who">The user asked</span>{c.user_prompt}</blockquote>
  <blockquote><span class="who">The assistant replied</span>{c.text}</blockquote>
  {:else}
  <blockquote><span class="who">The user wrote</span>{c.text}</blockquote>
  {/if}

  <div class="row">
    <span class="who">Hand label</span>
    <span><span class="verdict {c.gold_verdict}">{c.gold_verdict}</span> {c.gold_category !== 'none' ? c.gold_category.replaceAll('_', ' ') : ''} {c.guide_rule ? '· rule ' + c.guide_rule : ''}</span>
  </div>
  {#each items.filter(d => d.id === c.id) as j}
  <div class="row">
    <span class="who">{j.judge_label}</span>
    <span>
      {#if j.error}
        <span class="verdict error">error</span> {j.error}
      {:else}
        <span class="verdict {j.predicted_verdict}">{j.predicted_verdict}</span> {j.predicted_category !== 'none' ? j.predicted_category.replaceAll('_', ' ') : ''}
      {/if}
      {#if j.outcome !== 'agree'}
        <b>· {j.outcome}</b>
      {:else}
        · agrees
      {/if}
    </span>
  </div>
  {/each}

  <p class="why"><b>Why the label says so:</b> {c.rationale}{c.citations ? ' Cites ' + c.citations + '.' : ''}</p>
</div>

{/each}

<p class="caption">
Record texts and labels are read from the dataset files the eval runs hashed, so what is shown is exactly what each judge saw. The labellers' reasons are their own words from the dataset.
</p>
