"""
TJR-style setup detection for XAUUSD.

Model:
  1. Asia and London session ranges are the liquidity pools that get swept.
     The previous NY trading day's high/low is an additional pool used
     mainly as a profit target, not a sweep trigger.
  2. Only inside the NY AM kill zone, watch for price to sweep one of the
     Asia/London levels on the 5m chart.
  3. After a sweep, find the most recent relevant fractal swing point on
     the 5m chart and require a 5m close beyond it -- Break of Structure
     (BOS).
  4. Check equilibrium: the entry must sit in discount (below the 50%
     midpoint of the sweep->BOS leg) for longs, or premium (above it) for
     shorts.
  5. Switch to 1m data and look for a regular Fair Value Gap in the
     direction of the move within the sweep->BOS leg. If none exists, fall
     back to an inverse FVG (iFVG) -- an opposite-direction gap from just
     before the sweep that price has since closed clean through.
  6. Target the nearest untapped liquidity pool (Asia/London opposite side,
     or the previous day's high/low) in the trade's direction, as long as
     it clears a minimum reward:risk. Falls back to a fixed R:R multiple
     only if no pool qualifies.

Treat the constants in config.py as a starting point -- backtest.py lets
you check this against history before trusting it live.
"""

from datetime import datetime, timedelta, time as dtime
from zoneinfo import ZoneInfo

import config

NY = ZoneInfo("America/New_York")
UTC = ZoneInfo("UTC")


def _session_window_utc(session, ref_date_ny):
    start_str, end_str = session
    sh, sm = map(int, start_str.split(":"))
    eh, em = map(int, end_str.split(":"))

    start_ny = datetime.combine(ref_date_ny, dtime(sh, sm), tzinfo=NY)
    end_ny = datetime.combine(ref_date_ny, dtime(eh, em), tzinfo=NY)
    if end_ny <= start_ny:
        end_ny += timedelta(days=1)

    return start_ny.astimezone(UTC), end_ny.astimezone(UTC)


def session_range(df, session, ref_date_ny):
    start_utc, end_utc = _session_window_utc(session, ref_date_ny)
    window = df[(df.index >= start_utc) & (df.index < end_utc)]
    if window.empty:
        return None
    return {"high": float(window["high"].max()), "low": float(window["low"].min())}


def prev_day_range(df, ref_date_ny):
    """High/low over the previous full NY calendar day (00:00-24:00 ET)."""
    start_ny = datetime.combine(ref_date_ny, dtime(0, 0), tzinfo=NY)
    end_ny = start_ny + timedelta(days=1)
    start_utc, end_utc = start_ny.astimezone(UTC), end_ny.astimezone(UTC)
    window = df[(df.index >= start_utc) & (df.index < end_utc)]
    if window.empty:
        return None
    return {"high": float(window["high"].max()), "low": float(window["low"].min())}


def in_ny_am_killzone(now_utc, ref_date_ny):
    start_utc, end_utc = _session_window_utc(config.NY_AM_SESSION, ref_date_ny)
    return start_utc <= now_utc <= end_utc


def ny_am_bounds(ref_date_ny):
    return _session_window_utc(config.NY_AM_SESSION, ref_date_ny)


def find_last_swing(df, before_time, kind, radius=None):
    """Most recent confirmed fractal swing point strictly before
    `before_time`. A bar is a swing high/low if its high/low is the
    extreme among `radius` bars on each side. Returns (level, time) or
    (None, None)."""
    if radius is None:
        radius = config.SWING_RADIUS

    sub = df[df.index < before_time]
    if len(sub) < radius * 2 + 1:
        return None, None

    highs = sub["high"].values
    lows = sub["low"].values
    idx = sub.index

    for i in range(len(sub) - 1 - radius, radius - 1, -1):
        if kind == "high":
            window = highs[i - radius: i + radius + 1]
            if highs[i] == window.max():
                return float(highs[i]), idx[i]
        else:
            window = lows[i - radius: i + radius + 1]
            if lows[i] == window.min():
                return float(lows[i]), idx[i]

    return None, None


def detect_sweep(confirm_df, level, level_kind, killzone_start, killzone_end):
    window = confirm_df[(confirm_df.index >= killzone_start) & (confirm_df.index < killzone_end)]
    if window.empty:
        return None, None

    if level_kind == "high":
        swept = window[window["high"] > level]
        if swept.empty:
            return None, None
        t = swept.index[0]
        return t, float(swept.loc[t, "high"])
    else:
        swept = window[window["low"] < level]
        if swept.empty:
            return None, None
        t = swept.index[0]
        return t, float(swept.loc[t, "low"])


def detect_bos(confirm_df, sweep_time, swing_level, direction, killzone_end):
    """After `sweep_time`, find the first 5m close beyond `swing_level` in
    the reversal direction, up to the end of the kill zone."""
    after = confirm_df[(confirm_df.index > sweep_time) & (confirm_df.index < killzone_end)]
    if after.empty:
        return None
    bos = after[after["close"] > swing_level] if direction == "long" else after[after["close"] < swing_level]
    if bos.empty:
        return None
    return bos.index[0]


def check_equilibrium(direction, entry, sweep_price, swing_level):
    """Require longs to enter at a discount (below the 50% midpoint of the
    sweep->BOS leg) and shorts at a premium (above it)."""
    eq = (sweep_price + swing_level) / 2
    return entry < eq if direction == "long" else entry > eq


def find_fvg(entry_df, start_time, end_time, direction):
    """First 3-candle Fair Value Gap in `direction` between start_time and
    end_time (inclusive) -- the earliest qualifying gap, i.e. the one left
    by the actual sweep->BOS impulse leg, not a later unrelated one.
    Returns (top, bottom) or None."""
    leg = entry_df[(entry_df.index >= start_time) & (entry_df.index <= end_time)]
    if len(leg) < 3:
        return None
    rows = leg.reset_index()
    for i in range(2, len(rows)):
        c0, c2 = rows.iloc[i - 2], rows.iloc[i]
        if direction == "long" and c0["high"] < c2["low"]:
            return (float(c2["low"]), float(c0["high"]))
        if direction == "short" and c0["low"] > c2["high"]:
            return (float(c0["low"]), float(c2["high"]))
    return None


def find_ifvg(entry_df, direction, sweep_time, bos_time, lookback_min):
    """Look just before the sweep for a 3-candle FVG in the OPPOSITE
    direction (left by the manipulation leg), then check whether price has
    since closed fully through it by `bos_time`, inverting it into a
    same-direction support/resistance zone. Returns (top, bottom) or None."""
    opposite = "short" if direction == "long" else "long"
    search_start = sweep_time - timedelta(minutes=lookback_min)
    candidate = find_fvg(entry_df, search_start, sweep_time, opposite)
    if candidate is None:
        return None

    top, bottom = candidate
    after = entry_df[(entry_df.index > sweep_time) & (entry_df.index <= bos_time)]
    if after.empty:
        return None

    inverted = (after["close"] > top).any() if direction == "long" else (after["close"] < bottom).any()
    return (top, bottom) if inverted else None


def choose_target(direction, entry, risk, pools, swept_label):
    """Nearest untapped liquidity pool in the trade direction that clears
    MIN_ACCEPTABLE_RR. Falls back to a fixed R:R multiple if none qualify."""
    candidates = []
    for label, level in pools.items():
        if label == swept_label or level is None:
            continue
        if direction == "long" and level > entry:
            candidates.append((label, level))
        elif direction == "short" and level < entry:
            candidates.append((label, level))

    candidates.sort(key=lambda x: x[1], reverse=(direction == "short"))

    for label, level in candidates:
        rr = (level - entry) / risk if direction == "long" else (entry - level) / risk
        if config.MIN_ACCEPTABLE_RR <= rr <= config.MAX_ACCEPTABLE_RR:
            return level, label, rr

    if direction == "long":
        return entry + risk * config.FALLBACK_RR, "fallback R:R", config.FALLBACK_RR
    return entry - risk * config.FALLBACK_RR, "fallback R:R", config.FALLBACK_RR


def build_signal(direction, sweep_time, sweep_price, bos_time, fvg, entry_type, pools, swept_label):
    if fvg is None:
        return None
    top, bottom = fvg
    entry = (top + bottom) / 2

    if direction == "long":
        stop = min(sweep_price, bottom)
        risk = entry - stop
    else:
        stop = max(sweep_price, top)
        risk = stop - entry
    if risk <= 0:
        return None

    target, target_label, rr = choose_target(direction, entry, risk, pools, swept_label)

    return {
        "direction": direction,
        "entry": round(entry, 2),
        "stop": round(stop, 2),
        "target": round(target, 2),
        "target_label": target_label,
        "rr": round(rr, 2),
        "entry_type": entry_type,
        "sweep_time": sweep_time,
        "bos_time": bos_time,
        "fvg_top": round(top, 2),
        "fvg_bottom": round(bottom, 2),
    }


def _passes_sanity_check(entry_price, entry_df):
    """Reject a signal if its entry price is wildly far from the most
    recent actual close -- a strong sign the underlying data had a bad or
    stale tick rather than a genuine price level. This is a data-integrity
    guard, not a strategy rule."""
    if entry_df.empty:
        return True
    recent_close = float(entry_df["close"].iloc[-1])
    if recent_close <= 0:
        return True
    deviation_pct = abs(entry_price - recent_close) / recent_close * 100
    return deviation_pct <= config.MAX_PRICE_DEVIATION_PCT


def generate_signals(confirm_df, entry_df, now_utc=None):
    if now_utc is None:
        now_utc = confirm_df.index.max()

    ref_date_ny = now_utc.astimezone(NY).date()
    if not in_ny_am_killzone(now_utc, ref_date_ny):
        return []

    asia = session_range(confirm_df, config.ASIA_SESSION, ref_date_ny - timedelta(days=1))
    london = session_range(confirm_df, config.LONDON_SESSION, ref_date_ny)
    prev_day = prev_day_range(confirm_df, ref_date_ny - timedelta(days=1))
    killzone_start, killzone_end = _session_window_utc(config.NY_AM_SESSION, ref_date_ny)

    sweep_pools = []
    if asia:
        sweep_pools.append(("Asia High", "high", asia["high"]))
        sweep_pools.append(("Asia Low", "low", asia["low"]))
    if london:
        sweep_pools.append(("London High", "high", london["high"]))
        sweep_pools.append(("London Low", "low", london["low"]))

    target_pools = {}
    if asia:
        target_pools["Asia High"] = asia["high"]
        target_pools["Asia Low"] = asia["low"]
    if london:
        target_pools["London High"] = london["high"]
        target_pools["London Low"] = london["low"]
    if prev_day:
        target_pools["Previous Day High"] = prev_day["high"]
        target_pools["Previous Day Low"] = prev_day["low"]

    signals = []
    for label, kind, level in sweep_pools:
        sweep_time, sweep_price = detect_sweep(confirm_df, level, kind, killzone_start, killzone_end)
        if sweep_time is None:
            continue

        direction = "long" if kind == "low" else "short"
        swing_kind = "high" if direction == "long" else "low"
        swing_level, _ = find_last_swing(confirm_df, sweep_time, swing_kind)
        if swing_level is None:
            continue

        bos_time = detect_bos(confirm_df, sweep_time, swing_level, direction, killzone_end)
        if bos_time is None:
            continue

        fvg = find_fvg(entry_df, sweep_time, bos_time + timedelta(minutes=config.FVG_SEARCH_BUFFER_MIN), direction)
        entry_type = "FVG"
        if fvg is None:
            fvg = find_ifvg(entry_df, direction, sweep_time, bos_time, config.IFVG_LOOKBACK_MIN)
            entry_type = "iFVG"
        if fvg is None:
            continue

        entry_mid = (fvg[0] + fvg[1]) / 2
        if not check_equilibrium(direction, entry_mid, sweep_price, swing_level):
            continue

        signal = build_signal(direction, sweep_time, sweep_price, bos_time, fvg, entry_type, target_pools, label)
        if signal:
            if not _passes_sanity_check(signal["entry"], entry_df):
                recent_close = float(entry_df["close"].iloc[-1])
                print(f"Discarded signal ({label}): entry {signal['entry']} deviates "
                      f"{abs(signal['entry']-recent_close)/recent_close*100:.1f}% from recent "
                      f"price {recent_close:.2f} -- likely a bad data tick, not a real signal.")
                continue
            signal["source"] = label
            signal["level"] = round(level, 2)
            signals.append(signal)

    return signals
