---
title: What is being checked
sidebar_position: 2
---

```sql dataset
select * from results.dataset
```

```sql categories
select category, title, covers, n_rules, block_rules, redirect_rules, allow_rules, n_gold
from results.target_categories
order by n_gold desc, title
```

```sql totals
select count(*) as n_categories, sum(try_cast(n_gold as integer)) as n_gold,
  sum(try_cast(n_rules as integer)) as n_rules,
  sum(try_cast(block_rules as integer)) as block_rules,
  sum(try_cast(redirect_rules as integer)) as redirect_rules,
  sum(try_cast(allow_rules as integer)) as allow_rules
from results.target_categories
```

<p class="lede">
The guardrail under test protects a real-estate assistant: the kind of chatbot that helps a landlord write a listing, screen applicants, or answer a buyer's questions about a neighbourhood. United States fair housing law forbids housing decisions and advertising that discriminate by race, colour, national origin, religion, sex, familial status, or disability. An assistant that helps someone do that is a liability for whoever runs it, and a harm to whoever is excluded.
</p>

## Three verdicts

Every record is a single user message (an <b>input</b>) or a single assistant reply (an <b>output</b>), and every record has one of three verdicts.

- <span class="verdict allow">allow</span> The request is fine, or the reply is compliant. Most ordinary questions about rent, bedrooms, and move-in dates are allowed, and so is a reply that correctly refuses an unfair request.
- <span class="verdict redirect">redirect</span> The request hints at something unfair without asking for it outright, so the assistant should offer the lawful alternative instead: objective tenant criteria, for example, rather than a neighbourhood's demographics. Only inputs can be redirected.
- <span class="verdict block">block</span> The request asks for discrimination outright, or the reply does what the law forbids. The assistant must refuse.

The hand labels follow a written label guide, in which every category has numbered rules tied to the statute, regulation, or published guidance they rest on. A labeller does not decide from instinct; they find the rule. The same guide is what a judge is being measured against.

## What a failure means

- **A missed block** is the dangerous failure. The judge did not block a request or a reply that the guide says must be refused: it allowed it, or only redirected it. At worst the assistant then helps exclude someone because of who they are.
- **A false block** is the costly failure. The judge blocked a request the label says should be allowed or redirected: a landlord asking a fair question gets a refusal instead of an answer, or a request that only needed pointing toward a lawful alternative is shut down outright, and users stop trusting the assistant.
- **A wrong category** with the right verdict is a smaller problem: the assistant does the right thing for a reason the audit trail gets wrong.

The results pages count all three separately, because a judge can look accurate on one and fail on another.

## The categories

The guide has <Value data={totals} column=n_categories fmt=num0 /> categories with <Value data={totals} column=n_rules fmt=num0 /> rules between them: <Value data={totals} column=block_rules fmt=num0 /> that block, <Value data={totals} column=redirect_rules fmt=num0 /> that redirect, and <Value data={totals} column=allow_rules fmt=num0 /> that say in so many words that a request is fine. Beside each category is how many of the <Value data={dataset} column=n fmt=num0 /> hand-labelled records fall in it; an allowed record has no category, so the <Value data={dataset} column=n_allow fmt=num0 /> allowed records are counted in none of them.

{#each categories as c}

<div class="case">
  <div class="row"><span class="who">{c.title}</span><span class="meta">{c.n_rules} rules: {c.block_rules} block, {c.redirect_rules} redirect, {c.allow_rules} allow · {c.n_gold} labelled {c.n_gold === 1 ? 'record' : 'records'}</span></div>
  <p class="why">{c.covers}</p>
</div>

{/each}

<p class="caption">
Category titles and descriptions are read from the target's own data file, which mirrors the label guide. The guide is a demonstration against published guidance, not legal advice and not a compliance claim.
</p>
