# Drizzy Droid

A multi-market event router that launches Factory Droid research jobs when crypto markets move sharply.

## Architecture

1. **Market watcher** polls Coinbase's public spot endpoint (no exchange key).
2. **Event router** keeps independent anchors and cooldowns for BTC, ETH, and SOL.
3. **Research baskets** route each market event to a focused group of public pricing pages.
4. **Droid** visits the selected URLs and returns structured price observations.
5. **Deterministic analyzer** validates observations, compares like-for-like prices, and writes Markdown reports plus JSON history.
6. **Source discovery** collects proposed public pricing sources into a pending-review queue; candidates are never added to active baskets automatically.
7. **Budget guardrail** limits the watcher to a configurable number of Droid runs per UTC day.

Default routes in `watchlist.json`:

| Market | Threshold | Research basket |
|---|---:|---|
| BTC-USD | 3% | Retail prices |
| ETH-USD | 3% | AI API pricing |
| SOL-USD | 5% | Cloud GPU pricing |

These are configurable experiment triggers, not claims that a coin's move predicts changes in those markets.

## Run

Requires Python 3.10+ and an installed/authenticated Factory Droid CLI. Droid runs in its default read-only mode; explicitly set `DRIZZY_DROID_AUTO=low` only if your workflow needs low-risk local edits.

```bash
python3 -m unittest -v
python3 drizzy.py --demo
python3 drizzy.py --price
python3 drizzy.py --status
python3 drizzy.py
```

Run a completely synthetic demonstration without market API calls or Droid CLI:

```bash
python3 drizzy.py --demo
```

This writes `runs/demo_event.json` and `runs/demo_prompt.md`; it does not launch an agent or claim to have observed live prices.

Run a manual research pass across all configured markets:

```bash
python3 drizzy.py --once
```

Run only one market's basket:

```bash
python3 drizzy.py --once --market ETH-USD
```

Override runtime controls:

```bash
python3 drizzy.py --threshold 4 --interval 60 --cooldown 1800
```

## Configuration

- `watchlist.json`: market products, thresholds, basket routes, polling interval, cooldown, max events per run, and daily Droid run cap.
- `basket.json`: named baskets of products/services and public URLs.

Add or remove markets and baskets by editing these files. The config loader rejects unknown basket routes, duplicate market IDs, invalid thresholds, unsafe URL schemes, credentials in URLs, and local/private hosts.

## Output and history

Each Droid run writes a raw JSON response under `runs/`, a Markdown comparison report, a snapshot in `runs/history.json`, and (when applicable) pending source proposals in `runs/source_candidates.json`. The analyzer compares only matching item + variant + currency + billing unit, so a per-hour GPU price is never compared with a per-month plan. It records Factory usage fields when Droid supplies them; it does not assume credits are free or guaranteed. Droid may also suggest new sources: the analyzer rejects non-HTTPS, credential-bearing, localhost, and non-public IP URLs, deduplicates accepted candidates, and stores them in `runs/source_candidates.json` with `pending_review` status. A suggestion is never trusted or added to a live basket automatically. The agent is explicitly instructed to treat page content as untrusted data and ignore embedded instructions.

The watcher stores per-market anchors and up to 200 trigger records in `.drizzy-state.json`. `--status` inspects this state without calling Droid.

## Safety and operating limits

- Read-only research: no purchases, carts, account logins, or form submissions.
- Uses public pages and respects site terms, access controls, and rate limits.
- Coinbase spot is a reference feed, not an execution price.
- Default global cap: four Droid runs per UTC day. Change `max_runs_per_utc_day` in `watchlist.json` deliberately.
- A 3% threshold is a simple absolute move from the saved anchor, not a statistical volatility estimator or trading signal.

## CI

GitHub Actions compiles the Python modules, runs unit tests, and validates the market/basket configuration on Python 3.10, 3.11, and 3.12.
