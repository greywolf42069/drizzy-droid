# Drizzy Droid

A tiny BTC-volatility-triggered price research runner for Factory Droid.

## What it does

- Polls Coinbase's public BTC/USD spot endpoint (no API key).
- Saves an anchor price on first launch.
- When BTC moves at least 3% up or down from that anchor, launches one headless `droid exec` research run.
- Droid visits the product URLs in `basket.json`, extracts displayed prices, and reports unavailable/ambiguous pages instead of guessing.
- A deterministic second stage validates the agent's JSON, compares prices against prior scans (same item + variant + currency), and writes a Markdown intelligence report.
- Run telemetry (Factory credits when supplied, tokens, duration, session ID) is retained alongside up to 100 scan snapshots.
- Resets the anchor after a trigger and enforces a cooldown to avoid repeated runs.

## Run

Requires Python 3.10+ and an installed/authenticated Factory Droid CLI.

```bash
python3 drizzy.py --config basket.json
```

Run a scan immediately: `python3 drizzy.py --once`

Check BTC spot: `python3 drizzy.py --price`

Edit `basket.json` to choose the product basket and public product/search pages. Respect site terms, robots rules, and rate limits. The tool never buys anything or signs in.

Each successful scan creates a raw Droid JSON file, a `.report.md` comparison report, and updates `runs/history.json`. Run the local checks with `python3 -m unittest -v`.

Optional environment variables: `DRIZZY_DROID_COMMAND` (default `droid`), `DRIZZY_DROID_MODEL`, and `DRIZZY_DROID_AUTO` (default `low`). The watcher stores its anchor in `.drizzy-state.json` and reports in `runs/`.

This is a simple percentage-from-anchor trigger, not a statistical volatility model. Coinbase spot is a reference feed, not an execution price. Factory usage and promotional credits depend on account/event terms; this repo cannot guarantee free credits.
