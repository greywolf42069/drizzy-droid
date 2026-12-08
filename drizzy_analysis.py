#!/usr/bin/env python3
"""Validate Droid price-scan output and compare it with the previous successful scan."""
from __future__ import annotations
import argparse, json, re, math
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RUNS = ROOT / "runs"
HISTORY = RUNS / "history.json"

def load_result(path: Path):
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, dict) and isinstance(raw.get("result"), str):
        text = raw["result"].strip()
    elif isinstance(raw, list):
        return raw
    else:
        raise ValueError("Droid output must be a JSON object with a string result field")
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE)
    data = json.loads(text)
    if not isinstance(data, list): raise ValueError("Droid result must contain a JSON array")
    return data

def normalize(rows, source_path):
    cleaned = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict): continue
        name = str(row.get("name", "")).strip()
        status = str(row.get("status", "unknown")).strip().lower()
        currency = str(row.get("currency", "")).strip().upper()
        url = str(row.get("url", "")).strip()
        price = row.get("price")
        try: price = float(price) if price is not None else None
        except (TypeError, ValueError): price = None
        if not name: continue
        if price is not None and (not math.isfinite(price) or price < 0): price = None
        if price is None and status in ("ok", "success", "available"): status = "invalid_price"
        cleaned.append({"name": name, "price": price, "currency": currency,
                        "variant": str(row.get("variant", "")).strip(), "unit": str(row.get("unit", "")).strip(), "notes": str(row.get("notes", "")).strip(), "url": url,
                        "observed_at": str(row.get("observed_at", "")).strip(),
                        "status": status, "source_file": source_path.name})
    return cleaned

def key(row):
    return (row["name"].casefold(), row["variant"].casefold(), row["currency"], row.get("unit", "").casefold())

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("raw_file", type=Path)
    args = parser.parse_args()
    envelope = json.loads(args.raw_file.read_text(encoding="utf-8"))
    rows = normalize(load_result(args.raw_file), args.raw_file)
    usage = envelope.get("usage", {}) if isinstance(envelope, dict) else {}
    run_meta = {"session_id": envelope.get("session_id") if isinstance(envelope, dict) else None,
                "duration_ms": envelope.get("duration_ms") if isinstance(envelope, dict) else None,
                "num_turns": envelope.get("num_turns") if isinstance(envelope, dict) else None,
                "factory_credits": usage.get("factory_credits") if isinstance(usage, dict) else None,
                "input_tokens": usage.get("input_tokens") if isinstance(usage, dict) else None,
                "output_tokens": usage.get("output_tokens") if isinstance(usage, dict) else None}
    RUNS.mkdir(exist_ok=True)
    history = json.loads(HISTORY.read_text(encoding="utf-8")) if HISTORY.exists() else []
    previous = {}
    if history:
        previous = {key(row): row for row in history[-1].get("items", []) if row.get("price") is not None}
    changes = []
    for row in rows:
        old = previous.get(key(row))
        row["previous_price"] = old.get("price") if old else None
        row["change_pct"] = None
        if old and old["price"] not in (None, 0) and row["price"] is not None:
            row["change_pct"] = round((row["price"] / old["price"] - 1) * 100, 2)
            if abs(row["change_pct"]) >= 1:
                changes.append(row)
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    entry = {"scanned_at": stamp, "source_file": args.raw_file.name, "run": run_meta, "items": rows}
    history.append(entry)
    HISTORY.write_text(json.dumps(history[-100:], indent=2) + "\n", encoding="utf-8")
    lines = ["# Drizzy price intelligence", "", f"Scan: {stamp}", f"Items parsed: {len(rows)}",
             f"Factory credits reported: {run_meta.get('factory_credits') if run_meta.get('factory_credits') is not None else 'not supplied'}",
             f"Droid duration: {run_meta.get('duration_ms')} ms" if run_meta.get("duration_ms") is not None else "Droid duration: not supplied",
             f"Comparable price moves >= 1%: {len(changes)}", "",
             "| Item | Current | Unit | Previous | Change | Status | Source |",
             "|---|---:|---|---:|---:|---|---|"]
    for row in rows:
        current = f'{row["price"]:,.2f} {row["currency"]}' if row["price"] is not None else "—"
        old = f'{row["previous_price"]:,.2f} {row["currency"]}' if row["previous_price"] is not None else "—"
        delta = f'{row["change_pct"]:+.2f}%' if row["change_pct"] is not None else "new / no comparable"
        source = f'[{row["url"]}]({row["url"]})' if row["url"] else "—"
        lines.append(f'| {row["name"]} | {current} | {row.get("unit", "")} | {old} | {delta} | {row["status"]} | {source} |')
    if changes:
        lines += ["", "## Notable changes", ""]
        for row in sorted(changes, key=lambda item: abs(item["change_pct"]), reverse=True):
            lines.append(f'- **{row["name"]}** ({row["variant"] or "variant unspecified"}): {row["change_pct"]:+.2f}%')
    else:
        lines += ["", "No comparable price movement of at least 1% was detected. This is not proof that prices were unchanged; missing or non-comparable observations are excluded."]
    out = args.raw_file.with_suffix(".report.md")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"validated={len(rows)} notable_changes={len(changes)} report={out}")
    return 0

if __name__ == "__main__": raise SystemExit(main())
