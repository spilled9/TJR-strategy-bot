# TJR Signal Bot — XAUUSD

Scans gold (XAUUSD) for a mechanical reading of the TJR/ICT setup you
described: Asia and London session ranges as liquidity pools, entries only
in the NY AM kill zone when one of those pools gets swept, confirmed by a
Market Structure Shift, entering on the Fair Value Gap left by that move.

**This alerts you. It never places trades.**

## 1. How the logic works (edit `strategy.py` / `config.py` to change it)

1. Mark Asia session high/low (20:00–00:00 ET) and London session high/low
   (02:00–05:00 ET).
2. During the NY AM kill zone (07:00–10:00 ET, edit in `config.py`), watch
   for price to sweep one of those four levels.
3. After a sweep, require a Market Structure Shift — a close beyond a
   recent opposite-side swing point — confirming reversal.
4. Look for the Fair Value Gap left by that impulsive move.
5. Alert with entry (FVG midpoint), stop (beyond the sweep wick), and
   target (config'd reward:risk, default 1:3).

This is my mechanical translation of the commonly-taught version of the
strategy, not a copy of any paid indicator. **It will not perfectly match
your own discretionary reads** — treat the constants in `config.py`
(session times, lookback bars, minimum R:R) as a starting point to tune,
not gospel.

## 2. Before trusting it live: backtest

```bash
pip install -r requirements.txt
python backtest.py
```

This pulls the last ~60 days of 5-minute candles (Yahoo Finance's limit
for that interval) and reports how many setups fired, how many actually
got filled, and win rate / expectancy for the ones that did. If it finds
very few setups or a poor expectancy, adjust `SWEEP_LOOKBACK_BARS`,
`FVG_MAX_AGE_BARS`, or `MIN_RR` in `config.py` and re-run before wiring up
alerts.

## 3. Set up alerts

### Telegram (fastest to set up)
1. Message [@BotFather](https://t.me/BotFather) on Telegram, send `/newbot`,
   follow the prompts. You'll get a **bot token**.
2. Message your new bot anything, then visit
   `https://api.telegram.org/bot<YOUR_TOKEN>/getUpdates` in a browser —
   your **chat ID** is in the JSON response under `message.chat.id`.

### Discord
1. In your server: Server Settings → Integrations → Webhooks → New Webhook.
2. Copy the webhook URL.

Set these locally for testing:
```bash
export TELEGRAM_BOT_TOKEN="123456:ABC..."
export TELEGRAM_CHAT_ID="987654321"
export DISCORD_WEBHOOK_URL="https://discord.com/api/webhooks/..."
python main.py
```

## 4. Deploy it to actually run on a schedule (free)

This repo includes `.github/workflows/scan.yml`, which runs the scan every
5 minutes on weekdays via GitHub Actions (free for public repos, and free
tier covers this easily for private ones too).

1. Push this folder to a new GitHub repo.
2. Repo Settings → Secrets and variables → Actions → New repository secret.
   Add `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, and/or
   `DISCORD_WEBHOOK_URL`.
3. That's it — it'll start running on the next scheduled trigger. You can
   also trigger a manual run from the Actions tab (`workflow_dispatch`).

## 5. Files

| File | Purpose |
|---|---|
| `config.py` | All tunable parameters — session times, R:R, alert config |
| `data_fetcher.py` | Pulls candles from Yahoo Finance (no API key needed) |
| `strategy.py` | The sweep → MSS → FVG detection logic |
| `alerts.py` | Sends Telegram/Discord messages |
| `backtest.py` | Tests the strategy against recent history |
| `main.py` | Single scan run, called on a schedule |

## Honest caveats

- Yahoo Finance's free feed can lag or gap; fine for catching a setup,
  not for split-second execution — always confirm on your broker's chart
  before entering.
- Discretionary ICT-style setups are hard to fully mechanize. Sweep,
  MSS, and FVG all have some judgment built into how you'd draw them by
  eye — this codifies one reasonable interpretation, not necessarily
  yours. Backtest and watch it run alongside your own manual reads for a
  while before relying on it.
- Nothing here is financial advice.
