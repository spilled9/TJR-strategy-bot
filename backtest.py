"""
Walk-forward backtest over recent history, using the same two timeframes
as live trading: 5m for sweep/BOS/FVG/equilibrium, 1m for entry precision.

Yahoo Finance only keeps 1-minute candles for about 7 days, so that's the
effective backtest window even though 5m history goes back further --
this is a short-horizon sanity check, not a substitute for testing against
your broker's full history. Run this BEFORE trusting live alerts.

Usage:
    python backtest.py
"""

import pandas as pd

import config
import data_fetcher
import strategy


def fetch_backtest_data():
    confirm_df = data_fetcher.fetch_candles(config.CONFIRM_INTERVAL, "60d")
    entry_df = data_fetcher.fetch_candles(config.ENTRY_INTERVAL, "7d")
    return confirm_df, entry_df


def evaluate_signal(entry_df: pd.DataFrame, signal: dict) -> dict:
    """Using 1-minute data, check whether price ever fills the entry zone,
    then whether stop or target is hit first afterwards."""
    top, bottom = signal["fvg_top"], signal["fvg_bottom"]
    direction = signal["direction"]
    future = entry_df[entry_df.index > signal["bos_time"]]

    entry_time = None
    for ts, row in future.iterrows():
        if row["low"] <= top and row["high"] >= bottom:
            entry_time = ts
            break
    if entry_time is None:
        return {"outcome": "no_fill"}

    stop, target = signal["stop"], signal["target"]
    after_entry = entry_df[entry_df.index > entry_time]
    for ts, row in after_entry.iterrows():
        if direction == "long":
            if row["low"] <= stop:
                return {"outcome": "stop", "entry_time": entry_time}
            if row["high"] >= target:
                return {"outcome": "target", "entry_time": entry_time}
        else:
            if row["high"] >= stop:
                return {"outcome": "stop", "entry_time": entry_time}
            if row["low"] <= target:
                return {"outcome": "target", "entry_time": entry_time}
    return {"outcome": "open", "entry_time": entry_time}


def run_backtest() -> None:
    confirm_df, entry_df = fetch_backtest_data()

    ny_dates = sorted({ts.astimezone(strategy.NY).date() for ts in entry_df.index})

    all_results = []
    for d in ny_dates:
        _, killzone_end = strategy.ny_am_bounds(d)
        signals = strategy.generate_signals(
            confirm_df, entry_df,
            now_utc=killzone_end - pd.Timedelta(minutes=1),
        )
        for s in signals:
            result = evaluate_signal(entry_df, s)
            result.update(
                date=d, source=s["source"], direction=s["direction"],
                entry_type=s["entry_type"], rr=s["rr"],
            )
            all_results.append(result)

    if not all_results:
        print("No signals found in the backtest window (last "
              f"{len(ny_dates)} day(s) with 1-minute data available). "
              "Either the strategy is very selective, or parameters in "
              "config.py need loosening (SWING_RADIUS, IFVG_LOOKBACK_MIN, "
              "MIN_ACCEPTABLE_RR).")
        return

    results = pd.DataFrame(all_results)
    counts = results["outcome"].value_counts()
    filled = results[results["outcome"].isin(["target", "stop", "open"])]
    wins = (filled["outcome"] == "target").sum()
    losses = (filled["outcome"] == "stop").sum()
    decided = wins + losses

    print(f"Backtest window:          {len(ny_dates)} day(s) with 1m data")
    print(f"Total setups found:       {len(results)}")
    print(f"  via regular FVG:        {(results['entry_type'] == 'FVG').sum()}")
    print(f"  via iFVG:               {(results['entry_type'] == 'iFVG').sum()}")
    print(f"Never reached entry:      {counts.get('no_fill', 0)}")
    print(f"Filled, still running:    {counts.get('open', 0)}")
    print(f"Filled, hit target:       {wins}")
    print(f"Filled, hit stop:         {losses}")
    if decided:
        win_rate = wins / decided * 100
        avg_rr = filled.loc[filled["outcome"] == "target", "rr"].mean()
        print(f"Win rate (decided only):  {win_rate:.1f}%")
        print(f"Avg R:R on winners:       {avg_rr:.2f}" if wins else "")
        if wins:
            expectancy_r = (filled.loc[filled["outcome"] == "target", "rr"].sum() - losses) / decided
            print(f"Expectancy:               {expectancy_r:.2f}R per trade")
    print("\nBy liquidity pool swept:")
    print(results.groupby("source")["outcome"].value_counts())
    print("\nBy target used:")
    print(results.groupby("outcome")["rr"].describe()[["count", "mean"]])


if __name__ == "__main__":
    run_backtest()
