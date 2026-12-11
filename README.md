# TailSentinel — an autonomous watch agent for Solana's long tail

**One-liner:** TailSentinel watches the Solana ecosystem's long-tail tokens on live CoinGecko data, scores momentum vs. risk with fully traceable reasoning, verifies token supply directly on Solana mainnet, and issues its own alerts and decisions every cycle — no human in the loop, no invented numbers.

Built for the **Long Tail Hackathon** (CoinGecko API × Superteam Earn), **AI Agents track**. New project, designed and built during the hackathon window (from 1 Dec 2026).

---

## What it does

Solana's long tail — hundreds of ecosystem tokens beyond SOL and the top majors — moves fast and is where retail users get hurt: parabolic pumps, silent breakdowns, thin liquidity. Nobody can watch 100 tokens at once. TailSentinel does it autonomously:

1. **Fetches** the top 100 Solana-ecosystem tokens from the CoinGecko API (price, 1h/24h/7d change, volume, market cap, ATH distance) plus CoinGecko's trending list.
2. **Filters** out stablecoins (static list + a fiat-peg heuristic), wrapped majors and staking wrappers — the momentum watch only makes sense for real long-tail assets.
3. **Scores** every remaining token with a deterministic momentum score and risk score (formulas below, implemented in `scoring.py`).
4. **Decides** — issues one verdict per watchlist token: `BREAKOUT WATCH`, `OVERHEATED — DO NOT CHASE`, `BREAKDOWN ALERT`, `QUIET ACCUMULATION`, `WEAK — AVOID`, or `MONITOR`. Every verdict ships with reasoning lines that quote the exact figures behind it.
5. **Verifies on-chain** — for the cycle's top movers it resolves each token's Solana mint address from CoinGecko and checks the live token supply through Solana mainnet JSON-RPC (`getTokenSupply`), comparing it against CoinGecko's circulating supply and stamping the Solana slot it read at. Multi-chain tokens are flagged honestly (Solana-side supply ≠ global supply).
6. **Remembers** — verdicts are diffed against the previous cycle (`output/state.json`), so a running agent only raises "verdict changed" events when something actually moves.
7. **Reports** — a Markdown report per cycle (`output/report-*.md`), a machine-readable alert stream (`output/alerts.jsonl`), and a console summary.

The agent never trades and never touches funds — the hackathon FAQ explicitly welcomes research/monitoring/reporting agents. Its job is reliable, grounded judgement at machine cadence.

## Quickstart

No dependencies. Python 3.10+, standard library only.

```bash
git clone <this-repo> && cd longtail-agent

python3 agent.py --once            # one live cycle (keyless CoinGecko API)
python3 agent.py --watch           # loop every 15 min (config.json)
python3 agent.py --once --offline  # replay the bundled real CoinGecko snapshot
```

Optional: copy `.env.example` to `.env` and add a CoinGecko API key for higher rate limits and CoinGecko's onchain endpoints (see below). **Never commit a real key.**

Sample of a real live run (2 Dec 2026, keyless — full log in `output/demo-run.log`, full report in `output/report-*.md`):

```
=== TailSentinel cycle @ 2026-12-02T03:47:49+00:00 (LIVE) ===
CoinGecko: fetched 100 Solana-ecosystem market rows (key: none — public rate limits)
Scored 65 tokens (stablecoins/wrapped excluded); watchlist = top 25 by momentum
Cross-checking top movers on Solana mainnet...
  cross-check ZEC: VERIFIED on-chain

SYM                 PRICE      24H    MOM   RISK  VERDICT
USELESS         $0.089508    +1.2%   70.0   33.3  BREAKOUT WATCH
PUMP            $0.002873    -4.1%   60.7   26.4  MONITOR
WIF             $0.135523    -4.4%   60.5   37.6  MONITOR
...
11 alert(s) this cycle.
```

And the reasoning behind one verdict, exactly as written to the report:

> **USELESS — BREAKOUT WATCH** · Price $0.089508 · 7d +32.41% · mcap $89,502,273
> momentum 70.0/100 from 1h −0.58%, 24h +1.19%, 7d +32.41% and volume/mcap 0.191 (universe median 0.029); risk 33.3/100 (−79.4% from ATH)

## Scoring model (deterministic, auditable)

**Momentum (0–100)** = 20% × 1h-change score + 35% × 24h-change score + 25% × 7d-change score + 20% × volume-intensity score (log₂ of the token's volume/market-cap ratio vs. the universe median). Change scores map +5%/+20%/+40% → 100 and the symmetric drops → 0.

**Risk (0–100)** = volatility (max of |1h|×6, |24h|×1.5, capped 40) + ATH drawdown × 0.3 (capped 25) + small-cap tier (up to 20) + illiquidity from volume/mcap (up to 15).

Verdict rules are threshold logic over the two scores plus hard overrides (e.g. 24h ≤ −15% is always a `BREAKDOWN ALERT`; 24h ≥ +25% with risk ≥ 60 is always `OVERHEATED`). All of it is in `scoring.py` — a judge can re-derive every number in every report from the cited inputs.

## How CoinGecko API is used

CoinGecko data is the agent's only market-data source and drives every score and decision:

| Endpoint | Use |
|---|---|
| `GET /coins/markets?category=solana-ecosystem&price_change_percentage=1h,24h,7d` | The universe: price, changes, volume, market cap, ATH distance for scoring |
| `GET /search/trending` | Cross-signal: watchlist tokens that are also trending get flagged in their reasoning |
| `GET /coins/{id}` | Resolves each top mover's Solana mint address (`platforms.solana`) for on-chain verification |
| `GET /onchain/networks/solana/trending_pools` | Optional enrichment when an API key is present (onchain endpoints require a key; the agent degrades gracefully without one) |

The agent runs **keyless by default** on the public API (with 429 backoff), and automatically uses `COINGECKO_API_KEY` when provided — `COINGECKO_KEY_TYPE=demo` for a free Demo key, `pro` for a Pro/Analyst key. Market data is attributed to CoinGecko in every report, per CoinGecko's attribution guide.

## How Solana is used

- **Solana is the watched ecosystem**: the universe, the watchlist and every decision are about Solana tokens (CoinGecko's `solana-ecosystem` category — DeFi, memecoins, DePIN, tokenized stocks and more).
- **Live Solana mainnet reads**: for each cycle's top movers, the agent calls Solana JSON-RPC `getTokenSupply` on the token's mint and records the slot — a real on-chain verification step that catches stale or wrong supply figures and labels multi-chain tokens correctly (Solana-side vs. global supply).
- **Configurable RPC**: `SOLANA_RPC_URL` lets any user point the agent at their own Solana RPC endpoint.

## How this maps to the judging criteria

- **Usefulness** — a specific user (Solana long-tail holders/traders) gets a tireless watcher that turns 100 noisy tokens into a 25-line decision sheet with alerts only when verdicts change.
- **CoinGecko data at work** — the API is not decoration: it is the scoring input, the trending cross-signal, and the mint-resolution source for on-chain checks.
- **Execution** — zero dependencies, runs end-to-end from this README (`--once`, `--watch`, `--offline`), proven by the bundled real run logs and reports in `output/`.
- **Solana integration** — Solana-ecosystem focus plus live mainnet supply verification via Solana RPC, slot-stamped in every report.
- **Design & demo** — the console table + Markdown report are the UX: scannable in seconds, auditable in depth.
- **This track's lens** — it acts on its own (watch loop + state diffing + alert log), and every answer is grounded: each number in each report traces to a CoinGecko field or a Solana RPC response at a named slot.

## Project structure

```
agent.py        main loop: fetch -> score -> decide -> verify -> report
coingecko.py    CoinGecko REST client (keyless + demo/pro keys, backoff)
solana_rpc.py   minimal Solana JSON-RPC client (getTokenSupply, getSlot)
scoring.py      momentum/risk scoring + verdict engine (all formulas)
config.json     universe size, watchlist size, thresholds, cycle interval
.env.example    optional API key / RPC configuration (no real keys)
data/           bundled real CoinGecko snapshot for --offline replay
output/         generated reports, alerts.jsonl, state.json, demo logs
```

## Screenshots

Live cycle, 10 Dec 2026 (`python3 agent.py --once`, keyless CoinGecko):

![Live cycle](screenshots/01-live-cycle.png)

Watchlist tail, verdict changes and alerts from the same cycle:

![Watchlist and alerts](screenshots/02-watchlist-alerts.png)

Grounded reasoning in the generated report — every figure traces to a
CoinGecko field:

![Report reasoning](screenshots/03-report-reasoning.png)

## Limitations & roadmap

- Keyless mode inherits public-API rate limits (~15-min cycles are comfortable; the complimentary Analyst key removes this and unlocks CoinGecko onchain pool data, which the agent already consumes when a key exists).
- Scoring is deliberately transparent heuristics, not ML — every figure is auditable, which the track's "grounded" lens rewards.
- Roadmap: Telegram/Discord alert delivery, per-user watchlists, CoinGecko onchain new-pool screening (mint-authority/liquidity risk flags), and historical verdict-accuracy tracking.

---

*Market data: [CoinGecko API](https://www.coingecko.com/en/api). On-chain data: Solana mainnet JSON-RPC. TailSentinel is a monitoring/reporting tool — not financial advice.*
