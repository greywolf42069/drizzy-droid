#!/usr/bin/env python3
"""Watch BTC/USD and launch a Droid product-price scan after a 3% move."""
from __future__ import annotations
import argparse, json, os, shutil, subprocess, sys, time, urllib.error, urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STATE = ROOT / '.drizzy-state.json'
RUNS = ROOT / 'runs'
SPOT_URL = 'https://api.coinbase.com/v2/prices/BTC-USD/spot'

def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')

def btc_price():
    req = urllib.request.Request(SPOT_URL, headers={'User-Agent': 'drizzy-droid/0.1', 'Accept': 'application/json'})
    with urllib.request.urlopen(req, timeout=12) as response:
        payload = json.loads(response.read().decode('utf-8'))
    price = float(payload['data']['amount'])
    if price <= 0: raise ValueError('BTC spot price must be positive')
    return price

def load_config(path):
    config = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(config, dict) or not isinstance(config.get('items'), list) or not config['items']:
        raise ValueError('Config must contain a non-empty items array')
    for item in config['items']:
        if not item.get('name') or not item.get('urls'): raise ValueError('Every item needs name and urls')
        if any(not str(u).startswith(('https://', 'http://')) for u in item['urls']):
            raise ValueError('Basket URLs must use http or https')
    return config

def read_state():
    try: return json.loads(STATE.read_text(encoding='utf-8'))
    except FileNotFoundError: return {}
    except (OSError, json.JSONDecodeError): raise RuntimeError('State file is unreadable; inspect or remove .drizzy-state.json')

def save_state(data):
    tmp = STATE.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
    tmp.replace(STATE)

def prompt_for(config, price, anchor, change):
    basket = json.dumps(config['items'], indent=2, ensure_ascii=False)
    return (
        'A BTC/USD trigger fired. Trigger price: ${:,.2f}; prior anchor: ${:,.2f}; move: {:+.2f}%; time UTC: {}.\n\n'.format(price, anchor, change, now()) +
        'Visit every configured URL using available browser/web tools. For each item extract the displayed current price, currency, exact variant, source URL, and observation time. '
        'If blocked, login-gated, unavailable, or ambiguous, report that status; never guess. Do not sign in, buy, add to cart, or submit forms. '
        'Return ONLY a valid JSON array, with no Markdown fences or prose. Each element must have name, price (number or null), currency, variant, url, observed_at, and status. Use status=available only when a price is visibly confirmed.\n\nBasket:\n' + basket
    )

def launch(config, price, anchor, change):
    command_name = os.environ.get('DRIZZY_DROID_COMMAND', 'droid')
    executable = shutil.which(command_name) if '/' not in command_name else command_name
    if not executable or ('/' in command_name and not Path(executable).is_file()):
        raise RuntimeError('Droid CLI not found. Install/authenticate droid or set DRIZZY_DROID_COMMAND.')
    cmd = [executable, 'exec', '--auto', os.environ.get('DRIZZY_DROID_AUTO', 'low'), '--output-format', 'json']
    model = os.environ.get('DRIZZY_DROID_MODEL')
    if model: cmd += ['--model', model]
    cmd.append(prompt_for(config, price, anchor, change))
    RUNS.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    report = RUNS / ('price-scan-' + stamp + '.json')
    print('[{}] launching Droid -> {}'.format(now(), report), flush=True)
    with report.open('w', encoding='utf-8') as output:
        result = subprocess.run(cmd, cwd=ROOT, stdout=output, stderr=subprocess.STDOUT, check=False)
    print('[{}] Droid exit={} report={}'.format(now(), result.returncode, report), flush=True)
    if result.returncode == 0:
        analyzer = ROOT / 'drizzy_analysis.py'
        checked = subprocess.run([sys.executable, str(analyzer), str(report)], cwd=ROOT, check=False)
        if checked.returncode != 0:
            print('Warning: deterministic analysis failed; raw Droid output retained.', file=sys.stderr)
    return result.returncode

def main():
    parser = argparse.ArgumentParser(description='Run a basket price scan when BTC moves 3%.')
    parser.add_argument('--config', type=Path, default=ROOT / 'basket.json')
    parser.add_argument('--threshold', type=float, default=3.0)
    parser.add_argument('--interval', type=int, default=30)
    parser.add_argument('--cooldown', type=int, default=900)
    parser.add_argument('--once', action='store_true', help='Run a scan immediately')
    parser.add_argument('--price', action='store_true', help='Print BTC spot and exit')
    args = parser.parse_args()
    if args.threshold <= 0 or args.interval < 5 or args.cooldown < 0: parser.error('invalid threshold, interval, or cooldown')
    config = load_config(args.config)
    price = btc_price()
    if args.price:
        print('BTC/USD ${:,.2f} ({})'.format(price, now())); return 0
    if args.once: return launch(config, price, price, 0.0)
    state = read_state()
    anchor = float(state.get('anchor_price', price))
    last_trigger = float(state.get('last_trigger_epoch', 0))
    if 'anchor_price' not in state:
        save_state({'anchor_price': anchor, 'anchor_set_at': now()})
        print('Initialized anchor at ${:,.2f}; watching +/-{:.2f}%'.format(anchor, args.threshold), flush=True)
    while True:
        try:
            price = btc_price()
            change = (price - anchor) / anchor * 100.0
            print('[{}] BTC=${:,.2f} anchor=${:,.2f} move={:+.3f}%'.format(now(), price, anchor, change), flush=True)
            if abs(change) >= args.threshold and time.time() - last_trigger >= args.cooldown:
                exit_code = launch(config, price, anchor, change)
                anchor, last_trigger = price, time.time()
                save_state({'anchor_price': anchor, 'anchor_set_at': now(), 'last_trigger_epoch': last_trigger, 'last_trigger_at': now(), 'last_droid_exit_code': exit_code})
            time.sleep(args.interval)
        except KeyboardInterrupt:
            print('\nStopped.'); return 0
        except (OSError, ValueError, KeyError, urllib.error.URLError) as exc:
            print('[{}] watcher error: {}; retrying in {}s'.format(now(), exc, args.interval), file=sys.stderr, flush=True)
            time.sleep(args.interval)

if __name__ == '__main__':
    raise SystemExit(main())
