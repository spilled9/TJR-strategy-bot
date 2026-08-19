"""
Single-run scan: fetch data, look for a signal, alert on anything new.

Designed to be called repeatedly (e.g. every 5-15 minutes during the NY AM
kill zone) by a scheduler such as GitHub Actions, cron, or a small always-on
box. Each run is stateless except for `sent_signals.json`, which just
remembers what's already been alerted so re-runs don't spam duplicates.
"""

import hashlib
import json
import os

import config
import data_fetcher
import strategy
import alerts


def _signal_id(signal: dict) -> str:
    raw = f"{signal['source']}-{signal['sweep_time']}-{signal['bos_time']}-{signal['direction']}"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def _load_sent() -> set:
    if not os.path.exists(config.STATE_FILE):
        return set()
    with open(config.STATE_FILE) as f:
        return set(json.load(f))


def _save_sent(sent: set) -> None:
    with open(config.STATE_FILE, "w") as f:
        json.dump(sorted(sent), f)


def run() -> None:
    confirm_df, entry_df = data_fetcher.fetch_confirm_and_entry()
    signals = strategy.generate_signals(confirm_df, entry_df)

    if not signals:
        print("No signal this run.")
        return

    sent = _load_sent()
    new_count = 0

    for signal in signals:
        sid = _signal_id(signal)
        if sid in sent:
            continue
        print("New signal:", alerts.format_message(signal))
        alerts.send_all(signal)
        sent.add(sid)
        new_count += 1

    if new_count:
        _save_sent(sent)
    else:
        print(f"{len(signals)} signal(s) found, all already sent this session.")


if __name__ == "__main__":
    run()
