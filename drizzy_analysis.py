#!/usr/bin/env python3
"""Validate Droid research, compare prices, and queue source discoveries for review."""
from __future__ import annotations
import argparse, ipaddress, json, math
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parent
RUNS = ROOT / "runs"
HISTORY = RUNS / "history.json"
SOURCE_QUEUE = RUNS / "source_candidates.json"

def parse_payload(path: Path):
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, dict) and isinstance(raw.get("result"), str):
        text = raw["result"].strip()
        fence = chr(96) * 3
        if text.startswith(fence):
            text = text[len(fence):]
            if text.lower().startswith("json"):
                text = text[4:]
            if text.rstrip().endswith(fence):
                text = text.rstrip()[:-len(fence)]
            text = text.strip()
        payload = json.loads(text)
    elif isinstance(raw, (dict, list)):
        payload = raw
    else:
        raise ValueError("Droid output must be a JSON envelope, object, or array")
    if isinstance(payload, list):
        return payload, []
    if not isinstance(payload, dict):
        raise ValueError("Droid result must be an object or array")
    observations = payload.get("observations", [])
    proposals = payload.get("source_proposals", [])
    if not isinstance(observations, list) or not isinstance(proposals, list):
        raise ValueError("observations and source_proposals must be arrays")
    return observations, proposals

def load_result(path: Path):
    """Compatibility helper: return only observation rows."""
    return parse_payload(path)[0]

def normalize(rows, source_path):
    cleaned = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        name = str(row.get("name", "")).strip()
        if not name:
            continue
        raw_price = row.get("price")
        try:
            price = float(raw_price) if raw_price is not None and not isinstance(raw_price, bool) else None
        except (TypeError, ValueError):
            price = None
        if price is not None and (not math.isfinite(price) or price < 0):
            price = None
        status = str(row.get("status", "unknown")).strip().lower()
        if price is None and status in ("ok", "success", "available"):
            status = "invalid_price"
        cleaned.append({
            "name": name, "price": price,
            "currency": str(row.get("currency", "")).strip().upper(),
            "variant": str(row.get("variant", "")).strip(),
            "unit": str(row.get("unit", "")).strip(),
            "notes": str(row.get("notes", "")).strip(),
            "url": str(row.get("url", "")).strip(),
            "observed_at": str(row.get("observed_at", "")).strip(),
            "status": status, "source_file": source_path.name
        })
    return cleaned

def key(row):
    return (row["name"].casefold(), row["variant"].casefold(), row["currency"], row.get("unit", "").casefold())

def safe_source_url(value):
    try:
        parsed = urlsplit(str(value).strip())
        if parsed.scheme.lower() != "https" or not parsed.hostname or parsed.username or parsed.password:
            return None
        host = parsed.hostname.lower().rstrip(".")
        if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
            return None
        try:
            address = ipaddress.ip_address(host)
            if not address.is_global:
                return None
        except ValueError:
            if "." not in host or any(not label or len(label) > 63 for label in host.split(".")):
                return None
        return urlunsplit(("https", parsed.netloc.lower(), parsed.path or "/", parsed.query, ""))
    except (TypeError, ValueError):
        return None

def update_source_queue(proposals, source_file):
    RUNS.mkdir(exist_ok=True)
    queue = json.loads(SOURCE_QUEUE.read_text(encoding="utf-8")) if SOURCE_QUEUE.exists() else []
    if not isinstance(queue, list):
        raise ValueError("Source candidate queue must be a JSON array")
    known = {item.get("url") for item in queue if isinstance(item, dict)}
    added = []
    for proposal in proposals[:20]:
        if not isinstance(proposal, dict):
            continue
        url = safe_source_url(proposal.get("url"))
        name = str(proposal.get("name", "")).strip()
        reason = str(proposal.get("reason", "")).strip()
        if not url or not name or not reason or url in known:
            continue
        candidate = {
            "name": name[:160], "url": url,
            "category": str(proposal.get("category", "unspecified")).strip()[:80],
            "proposed_basket": str(proposal.get("proposed_basket", "")).strip()[:80],
            "reason": reason[:1000], "evidence": str(proposal.get("evidence", "")).strip()[:1500],
            "status": "pending_review",
            "first_seen_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "source_file": source_file
        }
        queue.append(candidate)
        added.append(candidate)
        known.add(url)
    queue = queue[-500:]
    tmp = SOURCE_QUEUE.with_suffix(".tmp")
    tmp.write_text(json.dumps(queue, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(SOURCE_QUEUE)
    return added, queue

def md_cell(value):
    return str(value if value is not None else "").replace("|", r"\|").replace("\n", " ").replace("\r", " ")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("raw_file", type=Path)
    args = parser.parse_args()
    observations, proposals = parse_payload(args.raw_file)
    rows = normalize(observations, args.raw_file)
    envelope = json.loads(args.raw_file.read_text(encoding="utf-8"))
    usage = envelope.get("usage", {}) if isinstance(envelope, dict) else {}
    run_meta = {
        "session_id": envelope.get("session_id") if isinstance(envelope, dict) else None,
        "duration_ms": envelope.get("duration_ms") if isinstance(envelope, dict) else None,
        "num_turns": envelope.get("num_turns") if isinstance(envelope, dict) else None,
        "factory_credits": usage.get("factory_credits") if isinstance(usage, dict) else None,
        "input_tokens": usage.get("input_tokens") if isinstance(usage, dict) else None,
        "output_tokens": usage.get("output_tokens") if isinstance(usage, dict) else None
    }
    RUNS.mkdir(exist_ok=True)
    history = json.loads(HISTORY.read_text(encoding="utf-8")) if HISTORY.exists() else []
    if not isinstance(history, list):
        raise ValueError("Price history must be a JSON array")
    previous = {
        key(row): row for row in history[-1].get("items", [])
        if isinstance(row, dict) and row.get("price") is not None
    } if history else {}
    changes = []
    for row in rows:
        old = previous.get(key(row))
        row["previous_price"] = old.get("price") if old else None
        row["change_pct"] = None
        if old and old.get("price") not in (None, 0) and row["price"] is not None:
            row["change_pct"] = round((row["price"] / old["price"] - 1) * 100, 2)
            if abs(row["change_pct"]) >= 1:
                changes.append(row)
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    history.append({"scanned_at": stamp, "source_file": args.raw_file.name, "run": run_meta, "items": rows})
    tmp = HISTORY.with_suffix(".tmp")
    tmp.write_text(json.dumps(history[-100:], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(HISTORY)
    added, queue = update_source_queue(proposals, args.raw_file.name)
    pending = sum(1 for item in queue if item.get("status") == "pending_review")
    lines = [
        "# Drizzy price intelligence", "", f"Scan: {stamp}",
        f"Items parsed: {len(rows)}",
        f"Factory credits reported: {run_meta.get('factory_credits') if run_meta.get('factory_credits') is not None else 'not supplied'}",
        f"Droid duration: {run_meta.get('duration_ms')} ms" if run_meta.get("duration_ms") is not None else "Droid duration: not supplied",
        f"Comparable price moves >= 1%: {len(changes)}",
        f"New source proposals queued: {len(added)}", "",
        "| Item | Current | Unit | Previous | Change | Status | Source |",
        "|---|---:|---|---:|---:|---|---|"
    ]
    for row in rows:
        current = f'{row["price"]:,.4f} {row["currency"]}' if row["price"] is not None else "—"
        old = f'{row["previous_price"]:,.4f} {row["currency"]}' if row["previous_price"] is not None else "—"
        delta = f'{row["change_pct"]:+.2f}%' if row["change_pct"] is not None else "new / no comparable"
        source = f'[{md_cell(row["url"])}]({row["url"]})' if row["url"] else "—"
        lines.append("| {} | {} | {} | {} | {} | {} | {} |".format(
            md_cell(row["name"]), current, md_cell(row["unit"]), old, delta, md_cell(row["status"]), source
        ))
    lines += [
        "", "## Source discovery queue", "",
        f"Pending review: {pending}",
        "Candidates are untrusted suggestions. They are not added to active baskets automatically.", ""
    ]
    for item in added:
        lines.append("- **{}** — {} ({})".format(md_cell(item["name"]), item["url"], md_cell(item["reason"])))
    if not added:
        lines.append("No new valid source proposals in this run.")
    out = args.raw_file.with_suffix(".report.md")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("validated={} notable_changes={} new_sources={} report={}".format(len(rows), len(changes), len(added), out))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
