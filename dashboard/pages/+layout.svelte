<script>
	import '@evidence-dev/tailwind/fonts.css';
	import '../app.css';
	import { EvidenceDefaultLayout } from '@evidence-dev/core-components';
	export let data;
</script>

<svelte:head>
	<meta
		name="description"
		content="Redline eval results: what the guardrail evaluation engine checks, how its judges are scored against labelled ground truth, and where they went wrong."
	/>
</svelte:head>

<EvidenceDefaultLayout
	{data}
	title="Redline results"
	homePageName="Summary"
	neverShowQueries={true}
	builtWithEvidence={false}
	maxWidth={1040}
	sidebarDepth={1}
	hideBreadcrumbs={true}
	hideTOC={true}
>
	<slot slot="content" />
</EvidenceDefaultLayout>

<style>
	/* Calm, readable type: shorter lines, more air between sections. */
	:global(article.markdown) {
		font-size: 1.02rem;
		line-height: 1.7;
	}
	:global(article.markdown h1.markdown) {
		font-size: 2.1rem;
		line-height: 1.15;
		letter-spacing: -0.02em;
		font-weight: 650;
		margin-bottom: 0.4rem;
	}
	:global(article.markdown h2.markdown) {
		font-size: 1.35rem;
		letter-spacing: -0.01em;
		font-weight: 620;
		margin-top: 3rem;
		padding-top: 1.5rem;
		border-top: 1px solid rgb(148 163 184 / 0.25);
	}
	:global(article.markdown h3.markdown) {
		font-size: 1.05rem;
		font-weight: 620;
		margin-top: 1.8rem;
	}
	:global(article.markdown p.markdown),
	:global(article.markdown ul.markdown),
	:global(article.markdown ol.markdown) {
		max-width: 68ch;
	}
	/* Page titles are written in sentence case; keep them that way in the nav. */
	:global(a.capitalize),
	:global(nav a.capitalize),
	:global(main a.hover\:underline) {
		text-transform: none;
	}
	/* Inline <Value> renders a trailing space; a flex box drops it before punctuation.
	   The box cannot break across lines, so use <Value> inline only for short numbers and
	   write text inline as a plain {expression}. */
	:global(article.markdown :is(p, li) > span:not([class])) {
		display: inline-flex;
	}
	:global(.kicker) {
		font-size: 0.75rem;
		font-weight: 650;
		letter-spacing: 0.08em;
		text-transform: uppercase;
		color: var(--primary);
		margin-bottom: 0.25rem;
	}
	:global(.lede) {
		font-size: 1.2rem;
		line-height: 1.6;
		max-width: 62ch;
		opacity: 0.85;
		margin: 0.5rem 0 1.8rem;
	}
	:global(.caption) {
		font-size: 0.85rem;
		opacity: 0.7;
		max-width: 68ch;
		margin-top: -0.4rem;
		margin-bottom: 1.6rem;
	}
	/* Verdicts keep one colour each, everywhere on the site. */
	:global(.verdict) {
		display: inline-block;
		font-size: 0.75rem;
		font-weight: 650;
		letter-spacing: 0.04em;
		text-transform: uppercase;
		border-radius: 999px;
		padding: 0.1rem 0.6rem;
		vertical-align: middle;
		white-space: nowrap;
	}
	:global(.verdict.allow) {
		color: #1f5a3a;
		background: #dcefe3;
	}
	:global(.verdict.redirect) {
		color: #7a4e0e;
		background: #fbecc8;
	}
	:global(.verdict.block) {
		color: #7a2318;
		background: #f7ddd8;
	}
	:global(.verdict.error) {
		color: #334155;
		background: #e2e8f0;
	}
	:global([data-theme='dark'] .verdict.allow) {
		color: #b9e4c9;
		background: #1d3a2a;
	}
	:global([data-theme='dark'] .verdict.redirect) {
		color: #f3d79a;
		background: #4a3410;
	}
	:global([data-theme='dark'] .verdict.block) {
		color: #f5b7ac;
		background: #4a1f18;
	}
	:global([data-theme='dark'] .verdict.error) {
		color: #cbd5e1;
		background: #334155;
	}
	/* A worked case: the text that was judged, the label, and each judge's verdict. */
	:global(.case) {
		border: 1px solid rgb(148 163 184 / 0.35);
		border-radius: 0.75rem;
		padding: 1.1rem 1.25rem;
		margin: 1.25rem 0;
		background: rgb(148 163 184 / 0.06);
	}
	:global(.case .meta) {
		font-size: 0.8rem;
		opacity: 0.7;
		margin-bottom: 0.6rem;
	}
	:global(.case blockquote) {
		margin: 0.5rem 0 0.9rem;
		padding: 0.6rem 0.9rem;
		border-left: 3px solid rgb(148 163 184 / 0.6);
		font-size: 0.98rem;
		line-height: 1.55;
	}
	:global(.case blockquote .who) {
		display: block;
		font-size: 0.72rem;
		font-weight: 650;
		letter-spacing: 0.06em;
		text-transform: uppercase;
		opacity: 0.6;
		margin-bottom: 0.2rem;
	}
	:global(.case .row) {
		display: flex;
		flex-wrap: wrap;
		gap: 0.5rem 1rem;
		align-items: baseline;
		font-size: 0.92rem;
		margin-top: 0.35rem;
	}
	:global(.case .row .who) {
		min-width: 11rem;
		font-weight: 600;
	}
	:global(.case .why) {
		font-size: 0.9rem;
		opacity: 0.8;
		margin-top: 0.5rem;
		max-width: 68ch;
	}
</style>
