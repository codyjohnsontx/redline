# Redline results dashboard

An [Evidence](https://evidence.dev) site. The pages in `pages/` are Markdown with SQL;
they read the CSV files in `sources/results/`, which `uv run redline export` writes from
committed eval runs. Do not edit those CSV files by hand: `tests/test_dashboard.py` checks
them against a fresh export.

How to export, preview, build, and deploy the site is in the repository README,
"Export and dashboard".
