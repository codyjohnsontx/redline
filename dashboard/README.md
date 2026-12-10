# Redline results dashboard

An [Evidence](https://evidence.dev) site. The pages in `pages/` are Markdown with SQL;
they read the CSV files in `sources/results/`, which `uv run redline export` writes from
committed eval runs (see the repository README, "Export and dashboard"). Do not edit those
CSV files by hand: `tests/test_dashboard.py` checks them against a fresh export.

```
npm ci
npm run sources   # turn the CSV files into the site's data
npm run dev       # live preview at http://localhost:3000
npm run build     # static site in build/
```

Deploy on Vercel by importing the repository with `dashboard` as the root directory.
`vercel.json` sets the install, build and output settings. Node 22 is pinned in
`package.json`.
