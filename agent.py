#!/usr/bin/env python3
"""TailSentinel — an autonomous watch agent for Solana's long tail.

Each cycle the agent:
  1. pulls live market data for the Solana ecosystem from the CoinGecko API
  2. scores every token for momentum and risk (deterministic, traceable)
  3. issues decisions (BREAKOUT WATCH / OVERHEATED / BREAKDOWN ALERT /
     QUIET ACCUMULATION / WEAK / MONITOR) with reasoning that quotes the
     exact figures behind each call
  4. cross-checks the top movers ON-CHAIN: it resolves each token's Solana
     mint via CoinGecko and verifies live supply through Solana JSON-RPC
  5. writes a Markdown report + JSONL alert log, and diffs verdicts against
     the previous cycle so a running agent only shouts when something changes

Data: CoinGecko API (https://www.coingecko.com/en/api) — attribution included
in every report, per CoinGecko's attribution guide.
Solana: public mainnet JSON-RPC (getTokenSupply / getSlot).

Usage:
  python3 agent.py --once                 # one live cycle
  python3 agent.py --watch                # loop every config interval
  python3 agent.py --once --offline       # replay the bundled real snapshot
"""
import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from coingecko import CoinGecko, CoinGeckoError
from solana_rpc import SolanaRPC, SolanaRPCError
import scoring

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "output")
SAMPLE = os.path.join(ROOT, "data", "sample_snapshot.json")


def load_env_file():
    """Tiny .env loader (no dependencies)."""
    path = os.path.join(ROOT, ".env")
    if os.path.exists(path):
        for line in open(path):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def load_config():
    with open(os.path.join(ROOT, "config.json")) as f:
        return json.load(f)


def fmt_usd(x):
    if x is None:
        return "n/a"
    if x >= 1:
        return f"${x:,.2f}"
    return f"${x:.6f}"


def cross_check(cg, rpc, scored, cfg, log):
    """Verify top movers' supply on-chain via their Solana mint address."""
    checks = []
    movers = sorted(scored, key=lambda s: abs(s["chg_24h"]), reverse=True)
    for s in movers[: cfg["cross_check_top_movers"]]:
        entry = {"symbol": s["symbol"], "id": s["id"]}
        try:
            detail = cg.coin_detail(s["id"])
            platforms = {k: v for k, v in (detail.get("platforms") or {}).items() if v}
            mint = platforms.get("solana")
            entry["mint"] = mint
            entry["chains"] = sorted(platforms.keys())
            if not mint:
                entry["status"] = "no Solana mint listed on CoinGecko"
                checks.append(entry)
                continue
            supply = rpc.get_token_supply(mint)
            entry["onchain_supply"] = supply["ui_amount"]
            entry["slot"] = supply["slot"]
            cg_supply = s.get("circulating_supply")
            entry["coingecko_circulating_supply"] = cg_supply
            if cg_supply and supply["ui_amount"]:
                diff_pct = abs(supply["ui_amount"] - cg_supply) / cg_supply * 100
                entry["diff_pct"] = round(diff_pct, 3)
                if diff_pct <= cfg["supply_tolerance_pct"]:
                    entry["status"] = "VERIFIED on-chain"
                elif len(entry.get("chains", [])) > 1:
                    entry["status"] = (
                        "Solana-side supply differs from CoinGecko's global circulating supply "
                        f"(multi-chain token on {len(entry['chains'])} chains) — expected; "
                        "the Solana mint supply itself is confirmed live on-chain"
                    )
                else:
                    entry["status"] = "MISMATCH beyond tolerance — investigate before trusting either figure"
            else:
                entry["status"] = "on-chain supply fetched; CoinGecko circulating supply missing"
        except (CoinGeckoError, SolanaRPCError) as e:
            entry["status"] = f"cross-check unavailable: {e}"
        checks.append(entry)
        log(f"  cross-check {entry['symbol']}: {entry['status']}")
    return checks


def run_cycle(cg, rpc, cfg, offline=False, state=None):
    ts = datetime.now(timezone.utc)
    log_lines = []

    def log(msg):
        print(msg, flush=True)
        log_lines.append(msg)

    log(f"=== TailSentinel cycle @ {ts.isoformat()} {'(OFFLINE snapshot replay)' if offline else '(LIVE)'} ===")

    if offline:
        with open(SAMPLE) as f:
            snap = json.load(f)
        markets = snap["markets"]
        trending_ids = snap.get("trending_ids", [])
        log(f"Loaded bundled snapshot captured {snap['captured_at']} ({len(markets)} market rows)")
    else:
        markets = cg.solana_ecosystem_markets(per_page=cfg["universe_size"])
        log(f"CoinGecko: fetched {len(markets)} Solana-ecosystem market rows "
            f"(key: {'yes (' + cg.key_type + ')' if cg.has_key else 'none — public rate limits'})")
        try:
            tr = cg.trending()
            trending_ids = [c["item"]["id"] for c in tr.get("coins", [])]
        except CoinGeckoError as e:
            trending_ids = []
            log(f"CoinGecko trending unavailable: {e}")

    scored = scoring.score_universe(markets)
    watch = scored[: cfg["watchlist_size"]]
    log(f"Scored {len(scored)} tokens (stablecoins/wrapped excluded); watchlist = top {len(watch)} by momentum")

    # decisions
    alerts = []
    for s in watch:
        verdict, reasons = scoring.decide(s)
        s["verdict"] = verdict
        s["reasons"] = reasons
        if s["id"] in trending_ids:
            s["reasons"] = reasons + ["also on CoinGecko's trending list this cycle"]
        if verdict in cfg["alert_verdicts"]:
            alerts.append(s)

    # state diff (agent memory across cycles)
    changes = []
    if state is not None:
        for s in watch:
            old = state.get(s["id"])
            if old and old != s["verdict"]:
                changes.append(f"{s['symbol']}: {old} -> {s['verdict']}")
    new_state = {s["id"]: s["verdict"] for s in watch}

    # on-chain cross-check of top movers (live mode only)
    checks = []
    if not offline:
        log("Cross-checking top movers on Solana mainnet...")
        checks = cross_check(cg, rpc, scored, cfg, log)

    # optional: CoinGecko onchain trending pools (needs API key)
    pools_note = None
    if not offline and cg.has_key:
        try:
            pools = cg.solana_trending_pools()
            names = [p["attributes"]["name"] for p in pools.get("data", [])[:5]]
            pools_note = "CoinGecko onchain trending Solana pools: " + ", ".join(names)
        except CoinGeckoError as e:
            pools_note = f"Onchain pools unavailable: {e}"
    elif not offline:
        pools_note = "CoinGecko onchain endpoints skipped (they require an API key); Solana integration runs through Solana JSON-RPC instead."

    # ---- console summary ----
    log("")
    log(f"{'SYM':<10} {'PRICE':>14} {'24H':>8} {'MOM':>6} {'RISK':>6}  VERDICT")
    for s in watch:
        log(f"{s['symbol']:<10} {fmt_usd(s['price']):>14} {s['chg_24h']:>+7.1f}% "
            f"{s['momentum']:>6.1f} {s['risk']:>6.1f}  {s['verdict']}")
    if changes:
        log("\nVerdict changes since last cycle:")
        for c in changes:
            log(f"  * {c}")
    log(f"\n{len(alerts)} alert(s) this cycle.")

    # ---- markdown report ----
    os.makedirs(OUT, exist_ok=True)
    stamp = ts.strftime("%Y%m%d-%H%M%S")
    report_path = os.path.join(OUT, f"report-{stamp}.md")
    with open(report_path, "w") as f:
        f.write(f"# TailSentinel report — {ts.strftime('%Y-%m-%d %H:%M UTC')}\n\n")
        f.write(f"Mode: {'offline snapshot replay' if offline else 'live'} · "
                f"Universe: top {len(markets)} Solana-ecosystem tokens on CoinGecko, "
                f"{len(scored)} scored after exclusions.\n\n")
        f.write("## Alerts & decisions (watchlist)\n\n")
        for s in watch:
            f.write(f"### {s['symbol']} — {s['verdict']}\n")
            f.write(f"- Price {fmt_usd(s['price'])} · 1h {s['chg_1h']:+.2f}% · 24h {s['chg_24h']:+.2f}% · "
                    f"7d {s['chg_7d']:+.2f}% · mcap ${s['market_cap']:,.0f} (rank {s['rank']})\n")
            for r in s["reasons"]:
                f.write(f"- {r}\n")
            f.write("\n")
        if checks:
            f.write("## On-chain verification (Solana mainnet RPC)\n\n")
            for c in checks:
                f.write(f"- **{c['symbol']}** mint `{c.get('mint')}` — {c['status']}")
                if c.get("onchain_supply") is not None:
                    f.write(f" · on-chain supply {c['onchain_supply']:,.0f} at slot {c.get('slot')}")
                if c.get("diff_pct") is not None:
                    f.write(f" · vs CoinGecko circulating {c['coingecko_circulating_supply']:,.0f} (diff {c['diff_pct']}%)")
                f.write("\n")
            f.write("\n")
        if pools_note:
            f.write(f"_{pools_note}_\n\n")
        f.write("---\nMarket data: CoinGecko API (https://www.coingecko.com/en/api). "
                "On-chain data: Solana mainnet JSON-RPC. Scores are deterministic functions of the "
                "cited figures — see scoring.py. Not financial advice.\n")
    with open(os.path.join(OUT, "alerts.jsonl"), "a") as f:
        for s in alerts:
            f.write(json.dumps({"ts": ts.isoformat(), "symbol": s["symbol"], "id": s["id"],
                                "verdict": s["verdict"], "momentum": s["momentum"], "risk": s["risk"],
                                "price": s["price"], "chg_24h": s["chg_24h"]}) + "\n")
    with open(os.path.join(OUT, "state.json"), "w") as f:
        json.dump(new_state, f, indent=1)
    log(f"Report written: {report_path}")
    return new_state


def main():
    ap = argparse.ArgumentParser(description="TailSentinel — Solana long-tail watch agent")
    ap.add_argument("--once", action="store_true", help="run a single cycle and exit")
    ap.add_argument("--watch", action="store_true", help="loop forever at the configured interval")
    ap.add_argument("--offline", action="store_true", help="replay the bundled real CoinGecko snapshot")
    args = ap.parse_args()

    load_env_file()
    cfg = load_config()
    cg = CoinGecko()
    rpc = SolanaRPC()
    state = None
    state_path = os.path.join(OUT, "state.json")
    if os.path.exists(state_path):
        try:
            state = json.load(open(state_path))
        except json.JSONDecodeError:
            state = None

    if args.watch:
        while True:
            state = run_cycle(cg, rpc, cfg, offline=args.offline, state=state)
            print(f"Sleeping {cfg['watch_interval_seconds']}s...\n", flush=True)
            time.sleep(cfg["watch_interval_seconds"])
    else:
        run_cycle(cg, rpc, cfg, offline=args.offline, state=state)


if __name__ == "__main__":
    main()
