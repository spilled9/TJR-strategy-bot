"""Send a signal to Telegram and/or Discord. Skips a channel silently if
its config values aren't set."""

import requests

import config


def format_message(signal: dict) -> str:
    arrow = "LONG" if signal["direction"] == "long" else "SHORT"
    return (
        f"XAUUSD {arrow} setup — {signal['source']} swept ({signal['entry_type']} entry)\n"
        f"Entry: {signal['entry']}\n"
        f"Stop:  {signal['stop']}\n"
        f"Target: {signal['target']}  ({signal['target_label']}, ~{signal['rr']}R)\n"
        f"FVG: {signal['fvg_bottom']}–{signal['fvg_top']}\n"
        f"Sweep: {signal['sweep_time'].strftime('%H:%M UTC')}  "
        f"BOS: {signal['bos_time'].strftime('%H:%M UTC')}"
    )


def send_telegram(message: str) -> None:
    if not (config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID):
        return
    url = f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}/sendMessage"
    resp = requests.post(
        url,
        json={"chat_id": config.TELEGRAM_CHAT_ID, "text": message},
        timeout=15,
    )
    resp.raise_for_status()


def send_discord(message: str) -> None:
    if not config.DISCORD_WEBHOOK_URL:
        return
    resp = requests.post(
        config.DISCORD_WEBHOOK_URL,
        json={"content": message},
        timeout=15,
    )
    resp.raise_for_status()


def send_all(signal: dict) -> None:
    message = format_message(signal)
    send_telegram(message)
    send_discord(message)
