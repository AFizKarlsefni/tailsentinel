# TailSentinel — submission pack (Long Tail Hackathon, AI Agents track)

**Deadline: 15 Dec 2026, 23:59:59 UTC = 16 Dec 2026, 06:59:59 WIB.** Submit on the
track listing: https://superteam.fun/earn/listing/long-tail-ai-agents-with-coingecko-data
Results: 22 Dec 2026. Prizes in this track: 1st $3,000 USDC · 2nd $2,000 USDC ·
3rd $1,250 USDC (each + a 1-year CoinGecko API Lite plan); 4th–5th get a 1-year
Analyst plan only (no cash). USDC is paid by Superteam through Earn.

Everything below is prepared. The steps marked **[THORFIN]** need his own
accounts — Fiz cannot create accounts, push to GitHub, or submit for him.

---

## A. What Thorfin must do himself (in order)

1. **[THORFIN] Superteam Earn account** — sign in / sign up at superteam.fun
   (needed to submit; no separate pre-registration is required to *build*).
2. **[THORFIN] (Recommended, time-sensitive) Claim the complimentary CoinGecko
   Analyst key** — fill the access form linked from the hackathon page
   ("claim it here") **by 12 Dec 2026, 23:59 UTC (13 Dec, 06:59 WIB)**.
   CoinGecko emails a key with Analyst access (500k calls, 500 RPM) free until
   31 Dec. The agent works keyless without it — the key only raises limits and
   unlocks CoinGecko onchain endpoints. Put it in `.env` as
   `COINGECKO_API_KEY=...` + `COINGECKO_KEY_TYPE=pro`. **Never commit the key.**
3. **[THORFIN] Create the public GitHub repo and push this folder:**

   ```bash
   cd longtail-agent
   git init && git add -A && git commit -m "TailSentinel — Solana long-tail watch agent"
   git branch -M main
   git remote add origin https://github.com/<his-username>/tailsentinel.git
   git push -u origin main
   ```
   (Create the empty repo first on github.com. Make sure `.env` is NOT in the
   repo — only `.env.example`. Screenshots are already in `screenshots/` and embedded in the README.)
4. **[THORFIN] Record the demo video (max 3 minutes)** — YouTube, Loom or X,
   viewable by anyone with the link. Script in section C below.
5. **[THORFIN] Submit the form** on the AI Agents track listing before the
   deadline, using the paste-ready answers in section B.

## B. Paste-ready submission answers

**1. Public GitHub repository** → the repo URL from step A3.

**2. Demo video** → the video URL from step A4.

**3. Project name and one-line pitch**

> TailSentinel — an autonomous agent that watches Solana's long-tail tokens on live CoinGecko data, scores momentum vs. risk with fully traceable reasoning, verifies supply on Solana mainnet, and issues its own alerts every cycle.

**4. What role does CoinGecko API play in your project?**

> CoinGecko API is TailSentinel's only market-data source and drives every decision. Each cycle the agent pulls the top 100 Solana-ecosystem tokens from /coins/markets (price, 1h/24h/7d changes, volume, market cap, ATH distance), cross-signals them against /search/trending, and uses /coins/{id} to resolve each top mover's Solana mint address for on-chain supply verification. Scores, verdicts and every figure quoted in the agent's reasoning are computed from these CoinGecko fields — nothing is hard-coded or invented. With an API key present it also consumes CoinGecko's onchain trending Solana pools; keyless, it degrades gracefully to the public rate limits.

**5. How does your project use Solana?**

> Solana is both the subject and a live data source. The watched universe is the Solana ecosystem (CoinGecko's solana-ecosystem category: DeFi, memecoins, DePIN, tokenized stocks). On top of that, every cycle the agent verifies the top movers directly on Solana mainnet: it takes each token's mint address, calls Solana JSON-RPC getTokenSupply, and compares the live on-chain supply (stamped with the slot it was read at) against CoinGecko's circulating supply — catching stale figures and correctly labelling multi-chain tokens whose Solana-side supply differs from their global supply.

**6. Team members' X handles**

> @BabyGuacSolana (solo builder)

**7. Any feedback on building with CoinGecko API? (optional)**

> The keyless public API made it possible to prototype instantly, and the category + price-change-percentage parameters on /coins/markets are exactly what a watch agent needs. Two frictions: onchain endpoints return 401 without a key with no limited free tier to prototype against, and the solana-ecosystem category mixes in multi-chain tokens whose global circulating supply can mislead Solana-specific checks unless you cross-verify on-chain (which is why we built the RPC verification step).

## C. Demo video script (≤ 3 minutes)

- **0:00–0:25 — Problem.** "Solana's long tail has hundreds of tokens. They pump and break down while you sleep. TailSentinel is an autonomous agent that watches all of them for you."
- **0:25–1:10 — Run it live.** Terminal: `python3 agent.py --once`. Show the fetch line, the scoring line, the watchlist table forming. "Zero dependencies, keyless CoinGecko API, runs anywhere."
- **1:10–1:50 — A decision, grounded.** Open the generated `output/report-*.md`. Pick the top verdict and read its reasoning: every number (1h/24h/7d, volume/mcap vs median, ATH distance) is quoted next to the call.
- **1:50–2:25 — On-chain verification.** Scroll to "On-chain verification": mint address, live supply, slot number, VERIFIED / multi-chain explanation. "The agent doesn't just trust the API — it checks Solana itself."
- **2:25–2:50 — It runs on its own.** Show `--watch` mode + `output/alerts.jsonl` + a verdict-change line. "Every 15 minutes, alerting only when verdicts change."
- **2:50–3:00 — Close.** "TailSentinel — grounded alerts for Solana's long tail. Repo link below. Data: CoinGecko API."

## D. Pre-submit checklist

- [ ] Repo public, README renders, `.env` absent, `.env.example` present
- [x] Screenshots added to README (3, from a fresh live run on 10 Dec 2026; in `screenshots/`)
- [ ] `python3 agent.py --once` runs fresh from a clean clone
- [ ] Video ≤ 3 min, link publicly viewable
- [ ] Form answers pasted from section B; track = **AI Agents** (one project, one track)
- [ ] Submitted before **15 Dec 2026 23:59 UTC**
- [ ] (Optional) Build-in-public post on X tagging @coingecko_api and @superteam
