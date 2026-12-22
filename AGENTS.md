# AGENTS.md — rules for any agent working on this repo

Read this file and `docs/PLAN.md` before every change.

## Scope
PC parts price tracker for 原價屋 (coolpc.com.tw/evaluate.php). GitHub Actions scrapes on a schedule,
stores price *changes* in `data/`, and a static site on GitHub Pages shows history, alerts, build quotes
and a DRAM/SSD index. See `docs/PLAN.md` for the full spec.

## Tech constraints
- Python 3.12 for the scraper/processing (`scraper/`), stdlib + `requests` + `beautifulsoup4` + `pyyaml` only
  unless the plan says otherwise. Tests with `pytest` in `tests/`.
- Frontend in `site/`: plain HTML/CSS/vanilla JS, no build step. Chart library from cdn.jsdelivr.net only.
  Mobile-first (owner mostly uses a phone). UI text in 繁體中文（台灣用語）.
  - `lib.js`: pure functions, tested in `tests/js`. `common.js`: loading data and the shared pieces (`App.itemRow`, `App.move`,
    `App.tag`, `App.spark`). `chart.js`: the one line chart. Page scripts only put these together.
  - ▲▼ and % only for changes we recorded ourselves, always with colour *and* symbol. Anything explained only in a `title`
    does not exist on a phone.
  - Check every UI change at 412, 360 and 1280 px, dark and light: no sideways scrolling, tap targets at least 36 px.
- The page is Big5 (decode as `cp950`, `errors="replace"`). Never assume UTF-8.

## Scraping etiquette
- At most one request to coolpc per run; identify with a descriptive User-Agent incl. repo URL.
- Never scrape more often than the schedule in `docs/PLAN.md`.
- Commit only a *trimmed* fixture of the page for tests (a few categories), never the full page.

## Data safety
- Never overwrite `data/` when a run looks broken (item count or category count drops >20% vs. previous).
- Item ids are kept across edited names by `data/aliases.json` (`scraper/link.py`). A wrong link mixes two
  products in one chart and cannot be seen later: any change to the rules needs real before/after names as tests.
- Changing `id_key` / `make_id` changes every item id: ship a migration script that maps old ids to new ids
  (prices/*.csv, items.json, latest.json) in the same PR, or the whole price history breaks. The id guard (>20% of ids gone) will otherwise refuse the run.
  Fail the workflow and open/update an issue labelled `scraper-broken` instead.
- No secrets, tokens or personal data other than what `config/builds.yml` explicitly holds.

## Every PR
- Bump `VERSION` (semver) and add a `CHANGELOG.md` entry.
- Add/update tests; `pytest` must pass.
- PRs are **stacked**: each new PR branches from the previous PR's branch and targets it,
  so version numbers and CHANGELOG never conflict. PR1 targets `main`.
- PR description: what changed, how it was tested, anything the reviewer should check.
- Workflows use least-privilege `permissions:`.
