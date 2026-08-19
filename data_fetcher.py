"""
Pulls recent candles for XAUUSD (via COMEX gold futures, GC=F) from Yahoo
Finance at whatever interval/period is requested. No API key needed.
"""

import pandas as pd
import yfinance as yf

import config


def fetch_candles(interval: str, period: str) -> pd.DataFrame:
    """Return a DataFrame of candles at the given interval, indexed by UTC
    timestamp. Raises RuntimeError if Yahoo returns nothing usable."""
    df = yf.download(
        tickers=config.SYMBOL,
        period=period,
        interval=interval,
        progress=False,
        auto_adjust=False,
    )

    if df.empty:
        raise RuntimeError(
            f"No data returned for {config.SYMBOL} at interval={interval}, "
            f"period={period}. Yahoo Finance may be rate-limiting, or this "
            "interval/period combination exceeds their history limits."
        )

    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)

    df = df.rename(columns=str.lower)
    df.index = pd.to_datetime(df.index, utc=True)
    return df[["open", "high", "low", "close", "volume"]]


def fetch_confirm_and_entry():
    """Fetch the two timeframes the strategy needs: 5m for sweep/BOS/FVG,
    1m for precise entry. Returns (confirm_df, entry_df)."""
    confirm_df = fetch_candles(config.CONFIRM_INTERVAL, config.CONFIRM_PERIOD)
    entry_df = fetch_candles(config.ENTRY_INTERVAL, config.ENTRY_PERIOD)
    return confirm_df, entry_df
