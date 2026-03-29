#!/usr/bin/env python3
"""
Kraken Exchange CLI
A command-line interface for interacting with the Kraken cryptocurrency exchange API.

Public endpoints require no authentication.
Private endpoints require API key and secret (set via environment variables or flags).

Usage:
    python3 kraken_cli.py ticker --pair XBTUSD
    python3 kraken_cli.py ohlc --pair ETHUSD --interval 60
    python3 kraken_cli.py orderbook --pair XBTUSD --count 10
    python3 kraken_cli.py assets
    python3 kraken_cli.py pairs
    python3 kraken_cli.py balance  # requires API credentials
    python3 kraken_cli.py trades --pair XBTUSD  # requires API credentials

Environment variables:
    KRAKEN_API_KEY    - Your Kraken API key
    KRAKEN_API_SECRET - Your Kraken API secret
"""

import argparse
import base64
import hashlib
import hmac
import json
import os
import sys
import time
import urllib.parse

import requests

BASE_URL = "https://api.kraken.com"
API_VERSION = "0"


# ---------------------------------------------------------------------------
# Low-level API helpers
# ---------------------------------------------------------------------------

def public_request(endpoint: str, params: dict = None) -> dict:
    url = f"{BASE_URL}/{API_VERSION}/public/{endpoint}"
    response = requests.get(url, params=params or {}, timeout=10)
    response.raise_for_status()
    data = response.json()
    if data.get("error"):
        raise RuntimeError(f"Kraken API error: {data['error']}")
    return data["result"]


def private_request(endpoint: str, api_key: str, api_secret: str, params: dict = None) -> dict:
    url_path = f"/{API_VERSION}/private/{endpoint}"
    url = f"{BASE_URL}{url_path}"

    params = params or {}
    params["nonce"] = str(int(time.time() * 1000))

    post_data = urllib.parse.urlencode(params)
    encoded = (params["nonce"] + post_data).encode()
    message = url_path.encode() + hashlib.sha256(encoded).digest()
    signature = hmac.new(
        base64.b64decode(api_secret),
        message,
        hashlib.sha512,
    )
    sig_digest = base64.b64encode(signature.digest()).decode()

    headers = {
        "API-Key": api_key,
        "API-Sign": sig_digest,
        "Content-Type": "application/x-www-form-urlencoded",
    }

    response = requests.post(url, data=params, headers=headers, timeout=10)
    response.raise_for_status()
    data = response.json()
    if data.get("error"):
        raise RuntimeError(f"Kraken API error: {data['error']}")
    return data["result"]


def get_credentials(args) -> tuple[str, str]:
    api_key = getattr(args, "api_key", None) or os.environ.get("KRAKEN_API_KEY", "")
    api_secret = getattr(args, "api_secret", None) or os.environ.get("KRAKEN_API_SECRET", "")
    if not api_key or not api_secret:
        sys.exit(
            "Error: API credentials required.\n"
            "Set KRAKEN_API_KEY and KRAKEN_API_SECRET environment variables,\n"
            "or use --api-key and --api-secret flags."
        )
    return api_key, api_secret


def pretty(data) -> str:
    return json.dumps(data, indent=2)


# ---------------------------------------------------------------------------
# Command handlers
# ---------------------------------------------------------------------------

def cmd_ticker(args):
    result = public_request("Ticker", {"pair": args.pair.upper()})
    for pair, info in result.items():
        print(f"Pair:        {pair}")
        print(f"Ask:         {info['a'][0]}  (lot size: {info['a'][2]})")
        print(f"Bid:         {info['b'][0]}  (lot size: {info['b'][2]})")
        print(f"Last trade:  {info['c'][0]}  (volume: {info['c'][1]})")
        print(f"Volume 24h:  {info['v'][1]}")
        print(f"VWAP 24h:    {info['p'][1]}")
        print(f"Trades 24h:  {info['t'][1]}")
        print(f"Low 24h:     {info['l'][1]}")
        print(f"High 24h:    {info['h'][1]}")
        print(f"Open:        {info['o']}")


def cmd_ohlc(args):
    params = {"pair": args.pair.upper(), "interval": args.interval}
    if args.since:
        params["since"] = args.since
    result = public_request("OHLC", params)
    pair_key = next(k for k in result if k != "last")
    candles = result[pair_key]
    print(f"{'Time':<12} {'Open':<14} {'High':<14} {'Low':<14} {'Close':<14} {'Volume':<14}")
    print("-" * 82)
    for c in candles[-args.limit:]:
        ts = time.strftime("%Y-%m-%d %H:%M", time.gmtime(c[0]))
        print(f"{ts:<12} {c[1]:<14} {c[2]:<14} {c[3]:<14} {c[4]:<14} {c[6]:<14}")


def cmd_orderbook(args):
    result = public_request("Depth", {"pair": args.pair.upper(), "count": args.count})
    pair_key = next(iter(result))
    book = result[pair_key]
    print(f"Order Book: {pair_key}  (top {args.count})\n")
    print(f"{'ASKS (sell)':<40}  {'BIDS (buy)'}")
    print(f"{'Price':<20} {'Volume':<18}  {'Price':<20} {'Volume'}")
    print("-" * 80)
    asks = book["asks"][:args.count]
    bids = book["bids"][:args.count]
    for i in range(max(len(asks), len(bids))):
        ask_str = f"{asks[i][0]:<20} {asks[i][1]:<18}" if i < len(asks) else " " * 38
        bid_str = f"{bids[i][0]:<20} {bids[i][1]}" if i < len(bids) else ""
        print(f"{ask_str}  {bid_str}")


def cmd_assets(args):
    result = public_request("Assets")
    if args.asset:
        filtered = {k: v for k, v in result.items() if args.asset.upper() in k}
    else:
        filtered = result
    print(f"{'Symbol':<12} {'Alt Name':<12} {'Decimals':<10} {'Display Decimals'}")
    print("-" * 50)
    for symbol, info in sorted(filtered.items()):
        print(f"{symbol:<12} {info.get('altname',''):<12} {info.get('decimals',''):<10} {info.get('display_decimals','')}")


def cmd_pairs(args):
    params = {}
    if args.pair:
        params["pair"] = args.pair.upper()
    if args.info:
        params["info"] = args.info
    result = public_request("AssetPairs", params)
    print(f"{'Pair':<20} {'Alt Name':<20} {'Base':<8} {'Quote':<8} {'Status'}")
    print("-" * 70)
    for name, info in sorted(result.items()):
        print(f"{name:<20} {info.get('altname',''):<20} {info.get('base',''):<8} {info.get('quote',''):<8} {info.get('status','')}")


def cmd_balance(args):
    api_key, api_secret = get_credentials(args)
    result = private_request("Balance", api_key, api_secret)
    print(f"{'Asset':<12} {'Balance'}")
    print("-" * 30)
    for asset, balance in sorted(result.items()):
        if float(balance) > 0 or not args.nonzero:
            print(f"{asset:<12} {balance}")


def cmd_trades(args):
    api_key, api_secret = get_credentials(args)
    params = {"type": args.type}
    if args.pair:
        params["pair"] = args.pair.upper()
    if args.start:
        params["start"] = args.start
    if args.end:
        params["end"] = args.end
    result = private_request("TradesHistory", api_key, api_secret, params)
    trades = result.get("trades", {})
    print(f"Total trades: {result.get('count', len(trades))}\n")
    print(f"{'Trade ID':<20} {'Pair':<12} {'Type':<6} {'Price':<14} {'Volume':<14} {'Time'}")
    print("-" * 85)
    for tid, t in list(trades.items())[:args.limit]:
        ts = time.strftime("%Y-%m-%d %H:%M", time.gmtime(t["time"]))
        print(f"{tid:<20} {t.get('pair',''):<12} {t.get('type',''):<6} {t.get('price',''):<14} {t.get('vol',''):<14} {ts}")


def cmd_time(args):
    result = public_request("Time")
    rfc = result.get("rfc1123", "")
    unix = result.get("unixtime", "")
    print(f"Server time: {rfc}  (unix: {unix})")


# ---------------------------------------------------------------------------
# Argument parser
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="kraken_cli",
        description="Kraken Exchange CLI — interact with the Kraken API from the terminal.",
    )

    # Global private-endpoint credentials (optional; env vars preferred)
    parser.add_argument("--api-key", metavar="KEY", help="Kraken API key (or set KRAKEN_API_KEY)")
    parser.add_argument("--api-secret", metavar="SECRET", help="Kraken API secret (or set KRAKEN_API_SECRET)")

    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    # time
    sub.add_parser("time", help="Show Kraken server time")

    # ticker
    p_ticker = sub.add_parser("ticker", help="Get ticker info for a trading pair")
    p_ticker.add_argument("--pair", required=True, help="Trading pair, e.g. XBTUSD")

    # ohlc
    p_ohlc = sub.add_parser("ohlc", help="Get OHLC candlestick data")
    p_ohlc.add_argument("--pair", required=True, help="Trading pair, e.g. ETHUSD")
    p_ohlc.add_argument("--interval", type=int, default=60,
                        choices=[1, 5, 15, 30, 60, 240, 1440, 10080, 21600],
                        help="Candle interval in minutes (default: 60)")
    p_ohlc.add_argument("--since", type=int, help="Return data since this UNIX timestamp")
    p_ohlc.add_argument("--limit", type=int, default=20, help="Number of candles to display (default: 20)")

    # orderbook
    p_book = sub.add_parser("orderbook", help="Get order book depth")
    p_book.add_argument("--pair", required=True, help="Trading pair, e.g. XBTUSD")
    p_book.add_argument("--count", type=int, default=10, help="Number of levels (default: 10)")

    # assets
    p_assets = sub.add_parser("assets", help="List available assets")
    p_assets.add_argument("--asset", help="Filter by asset symbol substring")

    # pairs
    p_pairs = sub.add_parser("pairs", help="List available trading pairs")
    p_pairs.add_argument("--pair", help="Filter by specific pair")
    p_pairs.add_argument("--info", choices=["info", "leverage", "fees", "margin"],
                         help="Type of pair info to return")

    # balance  (private)
    p_bal = sub.add_parser("balance", help="[AUTH] Get account balances")
    p_bal.add_argument("--nonzero", action="store_true", help="Show only non-zero balances")

    # trades  (private)
    p_trades = sub.add_parser("trades", help="[AUTH] Get trade history")
    p_trades.add_argument("--pair", help="Filter by trading pair")
    p_trades.add_argument("--type", default="all",
                          choices=["all", "any position", "closed position",
                                   "closing position", "no position"],
                          help="Type of trade (default: all)")
    p_trades.add_argument("--start", type=int, help="Start UNIX timestamp")
    p_trades.add_argument("--end", type=int, help="End UNIX timestamp")
    p_trades.add_argument("--limit", type=int, default=20, help="Max trades to show (default: 20)")

    return parser


COMMAND_MAP = {
    "time": cmd_time,
    "ticker": cmd_ticker,
    "ohlc": cmd_ohlc,
    "orderbook": cmd_orderbook,
    "assets": cmd_assets,
    "pairs": cmd_pairs,
    "balance": cmd_balance,
    "trades": cmd_trades,
}


def main():
    parser = build_parser()
    args = parser.parse_args()

    handler = COMMAND_MAP.get(args.command)
    if handler is None:
        parser.print_help()
        sys.exit(1)

    try:
        handler(args)
    except requests.exceptions.ConnectionError:
        sys.exit("Error: Could not connect to the Kraken API. Check your network connection.")
    except requests.exceptions.Timeout:
        sys.exit("Error: Request timed out.")
    except requests.exceptions.HTTPError as e:
        sys.exit(f"HTTP error: {e}")
    except RuntimeError as e:
        sys.exit(str(e))
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == "__main__":
    main()
