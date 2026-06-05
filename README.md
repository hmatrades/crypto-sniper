# sol-sniper (unified single-file build)

Filter-first Solana new-pool sniper. **PAPER MODE by default — no real money at risk.**

The edge here is *not* speed (you can't out-race the Jito/co-located bots). The
edge is the **weighted safety gauntlet** (reject rugs / honeypots / concentrated
supply / thin liquidity) plus **exit discipline** (auto take-profit, trailing
stop, hard stop). Realistically this is a portfolio-of-lottery-tickets, not a
money printer — size every snipe as money already gone.

> This is the TypeScript Solana rebuild of the project. The earlier Python BSC
> monitor has been retired; its weighted safety-scoring model was ported into
> the gauntlet here. Background strategy notes live in [`research/`](research/).

## Setup

```bash
npm install
cp .env.example .env     # then fill in a PAID RPC_URL / RPC_WSS
npm start                # MODE=paper by default
```

Use a **paid RPC** (Helius / QuickNode / Triton). The public endpoint will
rate-limit you instantly.

## How it works

1. Subscribes to Raydium AMM v4 logs and catches `initialize2` (new pool).
2. Decodes the pool from the instruction accounts — robust to layout drift:
   classifies every account, picks the non-WSOL SPL mint as the target and the
   largest WSOL token account as the liquidity vault.
3. Runs the **safety gauntlet** (below). Must clear every hard gate *and* score
   ≥ `MIN_SAFETY_SCORE`.
4. **Paper:** opens a simulated position and a mock price walk drives the exit
   logic end-to-end into `data/paper-ledger.jsonl`.
   **Live:** runs the honeypot sell-sim, buys via Jupiter, then polls Jupiter
   for the live price and executes real take-profit / trail / stop sells.

## Safety gauntlet (weighted score, ported from the BSC scanner)

Each token gets a 0–100 score; pass needs `≥ MIN_SAFETY_SCORE` (default **70**,
the old `SAFETY_SCORE_THRESHOLD`) **and** all hard gates clear.

| Check | Weight | Hard gate? |
|---|---|---|
| Mint authority revoked (dev can't print supply) | 20 | yes, if `REQUIRE_MINT_REVOKED` |
| Freeze authority revoked (dev can't freeze you) | 15 | yes, if `REQUIRE_FREEZE_REVOKED` |
| Top-holder concentration ≤ `MAX_TOP_HOLDER_PCT` | 15 | yes |
| Liquidity (WSOL vault) ≥ `MIN_LIQUIDITY_SOL` | 20 | yes |
| LP burned / locked (best-effort) | 15 | no — informational |
| Honeypot sell-sim passes | 15 | **yes — always** |

Risk bands (for logging): ≥90 `VERY_LOW`, ≥70 `LOW`, ≥50 `MEDIUM`, ≥30 `HIGH`,
else `VERY_HIGH`.

### Honeypot sell-simulation

The single most important check — a bot that can buy but can't sell is a
donation machine. `simulateSell` quotes a `SOL→token` buy then a `token→SOL`
sell of the proceeds against the live pool:

- no buy route → reject (can't even enter)
- no sell route → **honeypot** (buy-only token)
- round-trip retention below `1 − MAX_ROUNDTRIP_LOSS` → reject (sell tax / thin exit)

It runs in **both paper and live**, so paper mode proves the check before any
real money is involved. (We don't hold the token pre-buy, so this is a
quote-based round-trip rather than an on-chain sell simulation.)

## Exit discipline

Rules decided sober, executed without emotion:

- at `TP_MULTIPLE`: sell `TP_SELL_FRACTION` (recover principal)
- trail the remainder by `TRAIL_PCT` from the peak
- hard stop at `STOP_PCT` loss

Paper and live share the exact same exit state machine; only the *executor*
differs (simulated math vs. real Jupiter swaps).

## Going live

Live trading is gated behind **three** locks: `MODE=live`, a `WALLET_SECRET_KEY`,
and `CONFIRM_LIVE=true`. The startup refuses otherwise. Before you flip it:

1. Run paper mode for at least a week.
2. Read `data/paper-ledger.jsonl` — check the real win rate and median multiple.
3. Sanity-check the honeypot sell-sim and gauntlet thresholds against tokens you
   recognize.
4. Fund a **burner** wallet with $20–50, never your main keys. Set
   `WALLET_SECRET_KEY` (base58 or JSON array) and `CONFIRM_LIVE=true`.

## Config

Every knob is documented in [`.env.example`](.env.example) — sizing/exits, the
gauntlet thresholds, Jupiter endpoint + key, slippage, priority fee, poll
interval, and max concurrent positions.

## Tests

```bash
npm test        # pure-logic: weighted score + exit state machine (no RPC, no funds)
npm run typecheck
```

## License

MIT — see [LICENSE](LICENSE).
