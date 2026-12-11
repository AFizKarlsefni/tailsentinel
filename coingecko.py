"""CoinGecko API client for TailSentinel.

Works keyless against the public CoinGecko API (rate-limited, fine for a
watch agent on a 15-minute cycle). If COINGECKO_API_KEY is set in the
environment it is used automatically:

  - COINGECKO_KEY_TYPE=demo  -> header x-cg-demo-api-key, public base URL
  - COINGECKO_KEY_TYPE=pro   -> header x-cg-pro-api-key,  pro base URL
    (the hackathon's complimentary Analyst key is a Pro-style key)

Onchain endpoints (/onchain/...) require a key; without one they are
skipped gracefully and the agent falls back to market data + Solana RPC.
"""
import http.client
import json
import os
import time
import urllib.request
import urllib.error
import urllib.parse

PUBLIC_BASE = "https://api.coingecko.com/api/v3"
PRO_BASE = "https://pro-api.coingecko.com/api/v3"


class CoinGeckoError(Exception):
    pass


class CoinGecko:
    def __init__(self, api_key=None, key_type=None):
        self.api_key = api_key or os.environ.get("COINGECKO_API_KEY") or None
        self.key_type = (key_type or os.environ.get("COINGECKO_KEY_TYPE") or "demo").lower()
        if self.api_key and self.key_type == "pro":
            self.base = PRO_BASE
            self._header = ("x-cg-pro-api-key", self.api_key)
        elif self.api_key:
            self.base = PUBLIC_BASE
            self._header = ("x-cg-demo-api-key", self.api_key)
        else:
            self.base = PUBLIC_BASE
            self._header = None

    @property
    def has_key(self):
        return bool(self.api_key)

    def _get(self, path, params=None, retries=3):
        url = self.base + path
        if params:
            qs = "&".join(f"{k}={urllib.parse.quote(str(v), safe=',')}" for k, v in params.items())
            url = url + "?" + qs
        headers = {"accept": "application/json", "User-Agent": "TailSentinel/1.0 (Long Tail Hackathon)"}
        if self._header:
            headers[self._header[0]] = self._header[1]
        last_err = None
        for attempt in range(retries):
            try:
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=30) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                last_err = e
                if e.code == 429 and attempt < retries - 1:
                    time.sleep(20 * (attempt + 1))  # public API rate limit backoff
                    continue
                if e.code == 401:
                    raise CoinGeckoError(
                        f"401 Unauthorized for {path} (this endpoint needs an API key)"
                    ) from e
                raise CoinGeckoError(f"HTTP {e.code} for {path}") from e
            except (urllib.error.URLError, TimeoutError, http.client.HTTPException, ConnectionError, OSError) as e:
                last_err = e
                if attempt < retries - 1:
                    time.sleep(5)
                    continue
                raise CoinGeckoError(f"Network error for {path}: {e}") from e
        raise CoinGeckoError(f"Failed after retries: {path} ({last_err})")

    def ping(self):
        return self._get("/ping")

    def solana_ecosystem_markets(self, per_page=100):
        """Top Solana-ecosystem tokens by market cap, with 1h/24h/7d changes."""
        return self._get(
            "/coins/markets",
            {
                "vs_currency": "usd",
                "category": "solana-ecosystem",
                "order": "market_cap_desc",
                "per_page": per_page,
                "page": 1,
                "price_change_percentage": "1h,24h,7d",
                "sparkline": "false",
            },
        )

    def trending(self):
        return self._get("/search/trending")

    def coin_detail(self, coin_id):
        """Full coin detail incl. Solana mint address under platforms.solana."""
        return self._get(
            f"/coins/{coin_id}",
            {
                "localization": "false",
                "tickers": "false",
                "market_data": "true",
                "community_data": "false",
                "developer_data": "false",
            },
        )

    def solana_trending_pools(self):
        """Onchain trending Solana pools. Requires an API key (401 keyless)."""
        return self._get("/onchain/networks/solana/trending_pools", {"page": 1})
