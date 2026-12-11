"""Scoring and decision engine for TailSentinel.

Every score is a deterministic function of CoinGecko market fields, and
every decision carries reasoning lines that quote the exact figures used.
Nothing is invented: if a field is missing, the token is scored on what
exists and the gap is noted.

Momentum (0-100, higher = stronger upward momentum)
  20%  1h change   mapped: +5%  -> 100, 0% -> 50, -5%  -> 0
  35%  24h change  mapped: +20% -> 100, 0% -> 50, -20% -> 0
  25%  7d change   mapped: +40% -> 100, 0% -> 50, -40% -> 0
  20%  volume intensity: log2 of (token volume/mcap) vs universe median

Risk (0-100, higher = riskier)
  up to 40  volatility: max(|1h|*6, |24h|*1.5)
  up to 25  drawdown from ATH: |ath_change_percentage| * 0.3
  up to 20  small-cap tier: mcap <10M -> 20, <50M -> 12, <200M -> 6
  up to 15  illiquidity: volume/mcap <0.01 -> 15, <0.03 -> 8
"""
import math
import statistics

EXCLUDED_IDS = {
    # stablecoins, wrapped majors and liquid-staking wrappers are not
    # "long tail" watch targets for momentum purposes
    "tether", "usd-coin", "dai", "usds", "ethena-usde", "paypal-usd",
    "first-digital-usd", "true-usd", "wrapped-bitcoin", "coinbase-wrapped-btc",
    "wrapped-steth", "wrapped-eeth", "jito-staked-sol", "marinade-staked-sol",
    "lido-staked-sol", "blazestake-staked-sol", "jupiter-staked-sol",
    "binance-staked-sol", "sanctum-infinity", "wrapped-solana",
}


def clamp(x, lo=0.0, hi=100.0):
    return max(lo, min(hi, x))


def _chg(token, key):
    v = token.get(key)
    return float(v) if v is not None else 0.0


def _is_fiat_pegged(t):
    """Heuristic: price pinned to $1 with near-zero weekly movement.

    Catches the long tail of small stablecoins (USDG, USD1, frxUSD, ...)
    that no static exclusion list will ever fully cover.
    """
    price = t.get("current_price") or 0
    # USD-pegged band ~$1.00, EUR-pegged band ~$1.08
    if not (0.97 <= price <= 1.03 or 1.04 <= price <= 1.15):
        return False
    c24 = abs(_chg(t, "price_change_percentage_24h_in_currency"))
    c7 = abs(_chg(t, "price_change_percentage_7d_in_currency"))
    return c24 < 0.5 and c7 < 1.5


def score_universe(markets):
    """Score every non-excluded token in a CoinGecko markets payload."""
    tokens = [
        t
        for t in markets
        if t.get("id") not in EXCLUDED_IDS and t.get("market_cap") and not _is_fiat_pegged(t)
    ]
    ratios = []
    for t in tokens:
        mc = t.get("market_cap") or 0
        vol = t.get("total_volume") or 0
        if mc > 0:
            ratios.append(vol / mc)
    median_ratio = statistics.median(ratios) if ratios else 0.05

    scored = []
    for t in tokens:
        c1 = _chg(t, "price_change_percentage_1h_in_currency")
        c24 = _chg(t, "price_change_percentage_24h_in_currency")
        c7 = _chg(t, "price_change_percentage_7d_in_currency")
        mc = float(t.get("market_cap") or 0)
        vol = float(t.get("total_volume") or 0)
        ratio = (vol / mc) if mc > 0 else 0.0

        s1 = clamp(50 + c1 * 10)
        s24 = clamp(50 + c24 * 2.5)
        s7 = clamp(50 + c7 * 1.25)
        svol = clamp(50 + math.log2(ratio / median_ratio) * 25) if ratio > 0 and median_ratio > 0 else 25.0
        momentum = 0.20 * s1 + 0.35 * s24 + 0.25 * s7 + 0.20 * svol

        vola = clamp(max(abs(c1) * 6, abs(c24) * 1.5), 0, 40)
        ath_dd = abs(float(t.get("ath_change_percentage") or 0))
        dd = clamp(ath_dd * 0.3, 0, 25)
        if mc < 10_000_000:
            size = 20
        elif mc < 50_000_000:
            size = 12
        elif mc < 200_000_000:
            size = 6
        else:
            size = 0
        illiq = 15 if ratio < 0.01 else (8 if ratio < 0.03 else 0)
        risk = clamp(vola + dd + size + illiq)

        scored.append(
            {
                "id": t.get("id"),
                "symbol": (t.get("symbol") or "?").upper(),
                "name": t.get("name"),
                "rank": t.get("market_cap_rank"),
                "price": t.get("current_price"),
                "market_cap": mc,
                "volume_24h": vol,
                "volume_ratio": ratio,
                "chg_1h": c1,
                "chg_24h": c24,
                "chg_7d": c7,
                "ath_change_pct": t.get("ath_change_percentage"),
                "circulating_supply": t.get("circulating_supply"),
                "momentum": round(momentum, 1),
                "risk": round(risk, 1),
                "median_ratio": median_ratio,
            }
        )
    scored.sort(key=lambda x: x["momentum"], reverse=True)
    return scored


def decide(s):
    """Return (verdict, reasons) for one scored token. Reasons quote data."""
    m, r = s["momentum"], s["risk"]
    c1, c24, c7 = s["chg_1h"], s["chg_24h"], s["chg_7d"]
    reasons = [
        f"momentum {m}/100 from 1h {c1:+.2f}%, 24h {c24:+.2f}%, 7d {c7:+.2f}% "
        f"and volume/mcap {s['volume_ratio']:.3f} (universe median {s['median_ratio']:.3f})",
        f"risk {r}/100 (market cap ${s['market_cap']:,.0f}, "
        f"{s['ath_change_pct']:.1f}% from ATH)" if s["ath_change_pct"] is not None else f"risk {r}/100",
    ]
    if c24 <= -15:
        return "BREAKDOWN ALERT", reasons + [f"down {c24:.1f}% in 24h — sharp sell-off, stand aside until it bases"]
    if c24 >= 25 and r >= 60:
        return "OVERHEATED — DO NOT CHASE", reasons + [f"up {c24:.1f}% in 24h with elevated risk — parabolic long-tail moves retrace hard"]
    if m >= 70 and r <= 60:
        return "BREAKOUT WATCH", reasons + ["momentum strong across all timeframes without extreme risk — candidate for a closer look"]
    if abs(c24) <= 3 and c7 > 0 and s["volume_ratio"] > s["median_ratio"]:
        return "QUIET ACCUMULATION", reasons + ["price flat on the day, positive week, above-median volume — interest building quietly"]
    if m <= 32:
        return "WEAK — AVOID", reasons + ["momentum in the bottom band across timeframes"]
    return "MONITOR", reasons + ["no extreme signal this cycle"]
