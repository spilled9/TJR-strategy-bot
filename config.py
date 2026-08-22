"""
TJR Signal Bot — configuration

All times are given as LOCAL New York time strings and converted to UTC
at runtime using zoneinfo, so Daylight Saving transitions are handled
automatically.
"""

import os

# ---------------------------------------------------------------------------
# Instrument
# ---------------------------------------------------------------------------
SYMBOL = "GC=F"               # COMEX gold futures -- reliable on Yahoo's
                              # free API, tracks XAUUSD closely enough for
                              # spotting these setups

# ---------------------------------------------------------------------------
# Session windows (New York local time, 24h "HH:MM")
# ---------------------------------------------------------------------------
ASIA_SESSION = ("20:00", "00:00")     # previous evening -> midnight ET
LONDON_SESSION = ("02:00", "05:00")   # early morning ET
NY_AM_SESSION = ("07:00", "10:00")    # the ONLY window the bot looks for
                                       # entries in

# ---------------------------------------------------------------------------
# Timeframes -- matches how you actually trade this:
#   5m -> sweeps, BOS (break of structure), FVG/iFVG, equilibrium
#   1m -> precise entry execution
# (1h isn't fetched separately: the Asia/London high/low over a session
# window is the same value whether you compute it from 5m or 1h candles --
# the finer data just gives an equally accurate, if not more precise, read.)
# ---------------------------------------------------------------------------
CONFIRM_INTERVAL = "5m"
ENTRY_INTERVAL = "1m"
CONFIRM_PERIOD = "5d"          # enough 5m bars for swing lookback + sessions
ENTRY_PERIOD = "7d"            # Yahoo's max history for 1m data

# ---------------------------------------------------------------------------
# Strategy tuning
# ---------------------------------------------------------------------------
SWING_RADIUS = 3               # fractal swing-point radius on the 5m chart
                              # for BOS -- a bar counts as a swing high/low
                              # only if it's the extreme among this many
                              # bars on each side
FVG_SEARCH_BUFFER_MIN = 15     # minutes past BOS confirmation to keep
                              # searching 1m data for the regular entry FVG
IFVG_LOOKBACK_MIN = 60         # minutes before the sweep to search for an
                              # opposite-direction FVG that later gets
                              # inverted (iFVG) -- used as a fallback entry
                              # when no regular FVG is found

MIN_ACCEPTABLE_RR = 1.5        # skip a liquidity-pool target if it implies
                              # worse reward:risk than this
MAX_ACCEPTABLE_RR = 8.0        # skip a liquidity-pool target if it implies
                              # BETTER than this -- usually means the stop
                              # (from a tiny FVG) is unrealistically small
                              # relative to a far-off target, not a
                              # genuinely great trade
FALLBACK_RR = 3.0              # used only when no liquidity pool sits in
                              # the trade direction at a sane distance

MAX_PRICE_DEVIATION_PCT = 2.0  # reject a signal if its entry is this far
                              # (as a %) from the most recent actual close
                              # -- catches bad/stale data ticks before an
                              # alert goes out based on a phantom price

# ---------------------------------------------------------------------------
# Alerting — set these as environment variables / GitHub Actions secrets.
# Leave a channel's variables unset to skip that channel.
# ---------------------------------------------------------------------------
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")

DISCORD_WEBHOOK_URL = os.environ.get("DISCORD_WEBHOOK_URL", "")

STATE_FILE = os.environ.get("STATE_FILE", "sent_signals.json")

# ---------------------------------------------------------------------------
# Position sizing (shown in alerts, not used to place any trade)
# ---------------------------------------------------------------------------
ACCOUNT_BALANCE = float(os.environ.get("ACCOUNT_BALANCE", "200"))  # USD
RISK_PERCENT_PER_TRADE = float(os.environ.get("RISK_PERCENT_PER_TRADE", "1.0"))  # % of account
OZ_PER_LOT = 100        # standard XAUUSD contract size on most MT4/5 brokers --
                         # VERIFY against your own broker's contract specs, this
                         # varies by broker
MIN_LOT = 0.01           # typical broker minimum (a "micro lot")
