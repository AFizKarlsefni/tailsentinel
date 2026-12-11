"""Minimal Solana JSON-RPC client (public mainnet RPC, no key needed).

Used by TailSentinel to verify, directly on-chain, the token supply that
CoinGecko reports — every cross-checked figure in the report is traceable
to a live Solana RPC response at a specific slot.
"""
import http.client
import json
import urllib.request
import urllib.error

DEFAULT_RPC = "https://api.mainnet-beta.solana.com"


class SolanaRPCError(Exception):
    pass


class SolanaRPC:
    def __init__(self, endpoint=None):
        import os

        self.endpoint = endpoint or os.environ.get("SOLANA_RPC_URL") or DEFAULT_RPC
        self._id = 0

    def _call(self, method, params):
        self._id += 1
        body = json.dumps({"jsonrpc": "2.0", "id": self._id, "method": method, "params": params}).encode()
        req = urllib.request.Request(
            self.endpoint,
            data=body,
            headers={"Content-Type": "application/json", "User-Agent": "TailSentinel/1.0"},
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, http.client.HTTPException, ConnectionError, OSError) as e:
            raise SolanaRPCError(f"RPC call {method} failed: {e}") from e
        if "error" in data:
            raise SolanaRPCError(f"RPC error for {method}: {data['error']}")
        return data["result"]

    def get_slot(self):
        return self._call("getSlot", [])

    def get_token_supply(self, mint_address):
        """Returns dict with uiAmount (float), amount (str), decimals, slot."""
        result = self._call("getTokenSupply", [mint_address])
        value = result["value"]
        return {
            "ui_amount": value.get("uiAmount"),
            "amount": value.get("amount"),
            "decimals": value.get("decimals"),
            "slot": result.get("context", {}).get("slot"),
        }
