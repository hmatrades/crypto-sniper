/**
 * sol-sniper — unified single-file build
 * Filter-first Solana new-pool sniper. PAPER MODE by default (no real money).
 *
 * The edge here is NOT speed — it's the weighted safety gauntlet (ported from
 * the project's earlier BSC scanner) plus exit discipline (auto take-profit,
 * trailing stop, hard stop). Treat every snipe as money already gone.
 *
 * Run:
 *   npm install
 *   cp .env.example .env   # then fill in a PAID RPC_URL / RPC_WSS
 *   npm start              # MODE=paper by default
 *
 * The Jupiter sell-simulation honeypot check IS implemented (simulateSell) and
 * gates every entry in both paper and live. Live trading additionally requires
 * WALLET_SECRET_KEY and CONFIRM_LIVE=true — see the live safety gate in main().
 */
import "dotenv/config";
import {
  Connection,
  PublicKey,
  Keypair,
  VersionedTransaction,
} from "@solana/web3.js";
import { getMint } from "@solana/spl-token";
import bs58 from "bs58";
import { appendFileSync, mkdirSync } from "node:fs";
import { fileURLToPath } from "node:url";


// ============================================================
// CONFIG
// ============================================================
const bool = (v: string | undefined, d = false) =>
  v == null ? d : ["1", "true", "yes", "y"].includes(v.toLowerCase());

const WSOL = "So11111111111111111111111111111111111111112";

export const cfg = {
  mode: (process.env.MODE ?? "paper") as "paper" | "live",
  rpcUrl: process.env.RPC_URL ?? "https://api.mainnet-beta.solana.com",
  rpcWss: process.env.RPC_WSS ?? "wss://api.mainnet-beta.solana.com",

  // Jupiter swap API (lite tier is keyless; pro tier = api.jup.ag + key)
  jupiterBase: process.env.JUPITER_API ?? "https://lite-api.jup.ag/swap/v1",
  jupiterApiKey: process.env.JUPITER_API_KEY ?? "",

  snipeSol: Number(process.env.SNIPE_SOL ?? 0.05),
  tpMultiple: Number(process.env.TP_MULTIPLE ?? 2),
  tpSellFraction: Number(process.env.TP_SELL_FRACTION ?? 0.5),
  trailPct: Number(process.env.TRAIL_PCT ?? 0.3),
  stopPct: Number(process.env.STOP_PCT ?? 0.5),

  // safety gauntlet
  maxTopHolderPct: Number(process.env.MAX_TOP_HOLDER_PCT ?? 0.3),
  minLiquiditySol: Number(process.env.MIN_LIQUIDITY_SOL ?? 15),
  requireMintRevoked: bool(process.env.REQUIRE_MINT_REVOKED, true),
  requireFreezeRevoked: bool(process.env.REQUIRE_FREEZE_REVOKED, true),
  minSafetyScore: Number(process.env.MIN_SAFETY_SCORE ?? 70), // ported from safety.py
  // honeypot sell-sim: reject if a round-trip retains less than (1 - this)
  maxRoundtripLossPct: Number(process.env.MAX_ROUNDTRIP_LOSS ?? 0.35),

  // execution
  slippageBps: Number(process.env.SLIPPAGE_BPS ?? 1500), // 15%, matches old config
  priorityFeeLamports: process.env.PRIORITY_FEE_LAMPORTS ?? "auto",
  pricePollMs: Number(process.env.PRICE_POLL_MS ?? 5000),
  maxPositions: Number(process.env.MAX_POSITIONS ?? 5),

  walletSecret: process.env.WALLET_SECRET_KEY ?? "",
  confirmLive: bool(process.env.CONFIRM_LIVE, false),
};


// ============================================================
// WALLET (live mode only)
// ============================================================
let _wallet: Keypair | null = null;

export function getWallet(): Keypair {
  if (_wallet) return _wallet;
  const sk = cfg.walletSecret.trim();
  if (!sk) throw new Error("WALLET_SECRET_KEY is empty");
  const bytes = sk.startsWith("[")
    ? Uint8Array.from(JSON.parse(sk) as number[]) // JSON uint8 array
    : bs58.decode(sk); // base58 string
  _wallet = Keypair.fromSecretKey(bytes);
  return _wallet;
}


// ============================================================
// JUPITER CLIENT — quotes + swap execution
// ============================================================
export interface JupQuote {
  inputMint: string;
  inAmount: string;
  outputMint: string;
  outAmount: string;
  otherAmountThreshold: string;
  priceImpactPct: string;
  routePlan: unknown[];
  contextSlot?: number;
  [k: string]: unknown;
}

function jupHeaders(): Record<string, string> {
  return cfg.jupiterApiKey ? { "x-api-key": cfg.jupiterApiKey } : {};
}

async function fetchWithTimeout(
  url: string,
  init: RequestInit = {},
  timeoutMs = 8000
): Promise<Response> {
  const ac = new AbortController();
  const t = setTimeout(() => ac.abort(), timeoutMs);
  try {
    return await fetch(url, { ...init, signal: ac.signal });
  } finally {
    clearTimeout(t);
  }
}

/** GET /quote. Returns null when no route exists (or on error). */
export async function jupQuote(
  inputMint: string,
  outputMint: string,
  amount: string | number,
  slippageBps = cfg.slippageBps
): Promise<JupQuote | null> {
  const url =
    `${cfg.jupiterBase}/quote?inputMint=${inputMint}&outputMint=${outputMint}` +
    `&amount=${amount}&slippageBps=${slippageBps}&restrictIntermediateTokens=true`;
  try {
    const res = await fetchWithTimeout(url, { headers: jupHeaders() });
    if (!res.ok) return null;
    const j = (await res.json()) as JupQuote & { error?: string };
    if (!j || j.error || !j.outAmount) return null;
    return j;
  } catch {
    return null;
  }
}

/** POST /swap → base64 VersionedTransaction + lastValidBlockHeight. */
async function jupSwapTx(
  quote: JupQuote,
  userPublicKey: string
): Promise<{ swapTransaction: string; lastValidBlockHeight: number }> {
  const res = await fetchWithTimeout(`${cfg.jupiterBase}/swap`, {
    method: "POST",
    headers: { ...jupHeaders(), "Content-Type": "application/json" },
    body: JSON.stringify({
      quoteResponse: quote,
      userPublicKey,
      wrapAndUnwrapSol: true,
      dynamicComputeUnitLimit: true,
      prioritizationFeeLamports: cfg.priorityFeeLamports,
    }),
  });
  if (!res.ok) throw new Error(`Jupiter /swap returned ${res.status}`);
  return (await res.json()) as {
    swapTransaction: string;
    lastValidBlockHeight: number;
  };
}

/** Sign + send + confirm the swap. Returns the tx signature. */
async function executeSwap(quote: JupQuote): Promise<string> {
  const wallet = getWallet();
  const { swapTransaction, lastValidBlockHeight } = await jupSwapTx(
    quote,
    wallet.publicKey.toBase58()
  );
  const tx = VersionedTransaction.deserialize(
    Buffer.from(swapTransaction, "base64")
  );
  tx.sign([wallet]);
  const sig = await conn.sendRawTransaction(tx.serialize(), {
    skipPreflight: false,
    maxRetries: 3,
  });
  const { blockhash } = await conn.getLatestBlockhash();
  await conn.confirmTransaction(
    { signature: sig, blockhash, lastValidBlockHeight },
    "confirmed"
  );
  return sig;
}


// ============================================================
// HONEYPOT SELL-SIMULATION — the #1 check (gates every entry)
// ============================================================
export interface SellSim {
  ok: boolean;
  honeypot: boolean;
  retention: number | null; // fraction of SOL recovered on a round-trip
  rawTokensOut: string | null; // tokens a snipeSol buy would yield
  reason: string;
}

/**
 * Quote-based round-trip simulation. We don't hold the token pre-buy, so an
 * on-chain simulateTransaction of a real sell isn't possible; instead we quote
 * SOL→token then token→SOL and measure how much SOL survives the round-trip.
 *   - no buy route  → reject (can't even enter)
 *   - no sell route → HONEYPOT (can buy, can't sell)
 *   - retention below 1 - maxRoundtripLossPct → reject (sell tax / thin exit)
 */
export async function simulateSell(
  mint: string,
  _decimals: number
): Promise<SellSim> {
  const lamports = Math.floor(cfg.snipeSol * 1e9).toString();
  const buyQ = await jupQuote(WSOL, mint, lamports);
  if (!buyQ)
    return {
      ok: false,
      honeypot: false,
      retention: null,
      rawTokensOut: null,
      reason: "no buy route on Jupiter",
    };

  const sellQ = await jupQuote(mint, WSOL, buyQ.outAmount);
  if (!sellQ)
    return {
      ok: false,
      honeypot: true,
      retention: null,
      rawTokensOut: buyQ.outAmount,
      reason: "no sell route (HONEYPOT — buy-only token)",
    };

  const solBack = Number(sellQ.outAmount) / 1e9;
  const retention = solBack / cfg.snipeSol;
  if (retention < 1 - cfg.maxRoundtripLossPct)
    return {
      ok: false,
      honeypot: true,
      retention,
      rawTokensOut: buyQ.outAmount,
      reason: `round-trip retains ${(retention * 100).toFixed(
        0
      )}% < ${((1 - cfg.maxRoundtripLossPct) * 100).toFixed(
        0
      )}% (sell tax / thin liquidity)`,
    };

  return {
    ok: true,
    honeypot: false,
    retention,
    rawTokensOut: buyQ.outAmount,
    reason: `sellable, round-trip retains ${(retention * 100).toFixed(0)}%`,
  };
}


// ============================================================
// SAFETY GAUNTLET — weighted score ported from the BSC scanner
// ============================================================
// Weights sum to 100; pass threshold defaults to 70 (was SAFETY_SCORE_THRESHOLD).
const WEIGHTS = {
  mintRevoked: 20, // dev can't print supply  (≈ owner_renounced)
  freezeRevoked: 15, // dev can't freeze your tokens (Solana-specific)
  topHolder: 15, // holder_distribution
  liquidity: 20, // liquidity_adequate
  lpLocked: 15, // liquidity_locked (best-effort on Solana)
  honeypot: 15, // no_honeypot (sell-sim)
} as const;

export interface ScoreSignals {
  mintRevoked: boolean;
  freezeRevoked: boolean;
  topHolderOk: boolean;
  liquidityOk: boolean;
  lpLocked: boolean | null; // null = unverified (best-effort), no points
  honeypotOk: boolean;
}

export type RiskLevel =
  | "VERY_LOW"
  | "LOW"
  | "MEDIUM"
  | "HIGH"
  | "VERY_HIGH";

export function riskBand(score: number): RiskLevel {
  if (score >= 90) return "VERY_LOW";
  if (score >= 70) return "LOW";
  if (score >= 50) return "MEDIUM";
  if (score >= 30) return "HIGH";
  return "VERY_HIGH";
}

/** Pure, testable: signals → weighted score + breakdown. */
export function computeScore(s: ScoreSignals): {
  score: number;
  riskLevel: RiskLevel;
  breakdown: Record<string, number>;
} {
  const breakdown: Record<string, number> = {
    mintRevoked: s.mintRevoked ? WEIGHTS.mintRevoked : 0,
    freezeRevoked: s.freezeRevoked ? WEIGHTS.freezeRevoked : 0,
    topHolder: s.topHolderOk ? WEIGHTS.topHolder : 0,
    liquidity: s.liquidityOk ? WEIGHTS.liquidity : 0,
    lpLocked: s.lpLocked === true ? WEIGHTS.lpLocked : 0,
    honeypot: s.honeypotOk ? WEIGHTS.honeypot : 0,
  };
  const score = Object.values(breakdown).reduce((a, b) => a + b, 0);
  return { score, riskLevel: riskBand(score), breakdown };
}

export interface GauntletResult {
  pass: boolean;
  score: number;
  riskLevel: RiskLevel;
  reasons: string[];
  breakdown: Record<string, number>;
  topHolderPct: number | null;
  liquiditySol: number | null;
  mintRevoked: boolean;
  freezeRevoked: boolean;
  honeypot: boolean;
  decimals: number;
}

/**
 * Runs all Solana-portable safety checks against a freshly-detected pool and
 * returns a weighted score. A token must clear every HARD gate AND score >=
 * MIN_SAFETY_SCORE before we'd ever buy. Honeypot is always an instant reject.
 */
export async function runGauntlet(
  conn: Connection,
  pool: PoolInfo
): Promise<GauntletResult> {
  const mint = pool.baseMint;
  const reasons: string[] = [];

  let mintRevoked = false;
  let freezeRevoked = false;
  let topHolderPct: number | null = null;
  let decimals = pool.baseDecimals;
  const liquiditySol = pool.quoteLiquiditySol;

  // 1 + 2: mint & freeze authority must be renounced
  try {
    const info = await getMint(conn, mint);
    mintRevoked = info.mintAuthority === null;
    freezeRevoked = info.freezeAuthority === null;
    decimals = info.decimals;
    if (cfg.requireMintRevoked && !mintRevoked)
      reasons.push("mint authority NOT revoked (dev can print supply)");
    if (cfg.requireFreezeRevoked && !freezeRevoked)
      reasons.push("freeze authority NOT revoked (dev can freeze your tokens)");
  } catch (e) {
    reasons.push(`could not read mint: ${(e as Error).message}`);
  }

  // 3: top-holder concentration (skip the largest — usually the LP vault)
  try {
    const largest = await conn.getTokenLargestAccounts(mint);
    const supply = Number((await conn.getTokenSupply(mint)).value.amount);
    if (supply > 0 && largest.value.length) {
      const holders = largest.value
        .map((a) => Number(a.amount))
        .sort((a, b) => b - a);
      const candidate = holders[1] ?? holders[0];
      topHolderPct = candidate / supply;
      if (topHolderPct > cfg.maxTopHolderPct)
        reasons.push(
          `top holder ${(topHolderPct * 100).toFixed(1)}% > max ${(
            cfg.maxTopHolderPct * 100
          ).toFixed(0)}% (you'd be exit liquidity)`
        );
    }
  } catch (e) {
    reasons.push(`could not read holders: ${(e as Error).message}`);
  }

  // 4: liquidity — WSOL vault must hold at least MIN_LIQUIDITY_SOL
  if (liquiditySol == null) {
    reasons.push("could not read pool liquidity");
  } else if (liquiditySol < cfg.minLiquiditySol) {
    reasons.push(
      `liquidity ${liquiditySol.toFixed(1)} SOL < min ${cfg.minLiquiditySol} SOL`
    );
  }

  // 5: LP lock/burn — best-effort, never a hard gate (hard to verify in-window)
  const lpLocked = pool.lpBurned;

  // 6: honeypot sell-simulation (HARD gate — runs in paper + live)
  const sim = await simulateSell(mint.toBase58(), decimals);
  if (!sim.ok) reasons.push(`honeypot check: ${sim.reason}`);

  const { score, riskLevel, breakdown } = computeScore({
    mintRevoked,
    freezeRevoked,
    topHolderOk: topHolderPct == null ? false : topHolderPct <= cfg.maxTopHolderPct,
    liquidityOk: liquiditySol != null && liquiditySol >= cfg.minLiquiditySol,
    lpLocked,
    honeypotOk: sim.ok,
  });

  if (score < cfg.minSafetyScore)
    reasons.push(
      `safety score ${score}/100 (${riskLevel}) < min ${cfg.minSafetyScore}`
    );

  return {
    pass: reasons.length === 0,
    score,
    riskLevel,
    reasons,
    breakdown,
    topHolderPct,
    liquiditySol,
    mintRevoked,
    freezeRevoked,
    honeypot: sim.honeypot,
    decimals,
  };
}


// ============================================================
// POOL DECODER (Raydium initialize2)
// ============================================================
const RAYDIUM_AMM_V4 = new PublicKey(
  "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8"
);
// addresses where burned LP tends to land
const BURN_ADDRESSES = new Set([
  "1nc1nerator11111111111111111111111111111111",
  "11111111111111111111111111111111",
]);

export interface PoolInfo {
  baseMint: PublicKey;
  quoteMint: PublicKey;
  baseDecimals: number;
  quoteLiquiditySol: number | null; // WSOL vault balance
  lpBurned: boolean | null; // best-effort
  signature: string;
}

/**
 * Layouts drift between Raydium forks, so rather than trust a hard index we
 * pull ALL account keys from the initialize2 instruction and classify each:
 * SPL mints (the snipe target = non-WSOL) and WSOL token accounts (the pool
 * quote vault = largest WSOL balance, our liquidity read). Robust to reorder.
 */
export async function decodeInitialize2(
  conn: Connection,
  signature: string,
  ammProgram: PublicKey
): Promise<PoolInfo | null> {
  const tx = await conn.getParsedTransaction(signature, {
    maxSupportedTransactionVersion: 0,
    commitment: "confirmed",
  });
  if (!tx) return null;

  const ix = tx.transaction.message.instructions.find(
    (i) => "programId" in i && i.programId.equals(ammProgram)
  );
  if (!ix || !("accounts" in ix)) return null;
  const keys = (ix.accounts as PublicKey[]).map((k) => new PublicKey(k));

  const mints: { pk: PublicKey; decimals: number }[] = [];
  const wsolVaults: number[] = [];
  for (const k of keys) {
    try {
      const info = await conn.getParsedAccountInfo(k);
      const data = info.value?.data as
        | { program?: string; parsed?: { type?: string; info?: any } }
        | undefined;
      if (data?.program !== "spl-token") continue;
      if (data.parsed?.type === "mint") {
        mints.push({ pk: k, decimals: data.parsed.info.decimals });
      } else if (
        data.parsed?.type === "account" &&
        data.parsed.info?.mint === WSOL
      ) {
        wsolVaults.push(data.parsed.info.tokenAmount?.uiAmount ?? 0);
      }
    } catch {
      /* skip unreadable */
    }
  }
  if (mints.length < 1) return null;

  const baseEntry = mints.find((m) => m.pk.toBase58() !== WSOL) ?? mints[0];
  const quote =
    mints.find((m) => m.pk.toBase58() === WSOL)?.pk ??
    mints.find((m) => !m.pk.equals(baseEntry.pk))?.pk ??
    baseEntry.pk;

  return {
    baseMint: baseEntry.pk,
    quoteMint: quote,
    baseDecimals: baseEntry.decimals,
    quoteLiquiditySol: wsolVaults.length ? Math.max(...wsolVaults) : null,
    lpBurned: await lpBurnedBestEffort(conn, mints, baseEntry.pk),
    signature,
  };
}

/**
 * Best-effort: a Raydium LP mint typically has its authority set to the AMM
 * authority. If we can find an LP-looking mint and most of its supply sits in a
 * burn address, treat LP as locked. Returns null when we can't tell (no points,
 * but never a hard reject — LP is often burned a few blocks after launch).
 */
async function lpBurnedBestEffort(
  conn: Connection,
  mints: { pk: PublicKey; decimals: number }[],
  base: PublicKey
): Promise<boolean | null> {
  const lp = mints.find(
    (m) => !m.pk.equals(base) && m.pk.toBase58() !== WSOL
  );
  if (!lp) return null;
  try {
    const supply = Number((await conn.getTokenSupply(lp.pk)).value.amount);
    if (supply <= 0) return null;
    const largest = await conn.getTokenLargestAccounts(lp.pk);
    for (const acc of largest.value) {
      const owner = (
        (await conn.getParsedAccountInfo(acc.address)).value?.data as any
      )?.parsed?.info?.owner;
      if (owner && BURN_ADDRESSES.has(owner) && Number(acc.amount) / supply > 0.9)
        return true;
    }
    return false;
  } catch {
    return null;
  }
}


// ============================================================
// POSITION MANAGER — exit discipline baked in
// ============================================================
mkdirSync("data", { recursive: true });
const LEDGER = "data/paper-ledger.jsonl";

export interface Position {
  mint: string;
  entrySol: number;
  entryPrice: number; // SOL per token at entry
  peakPrice: number;
  openedAt: number;
  soldFraction: number;
  realizedSol: number;
  status: "open" | "closed";
  // live-only bookkeeping
  rawTokensInitial?: string;
  rawTokensRemaining?: string;
  decimals?: number;
}

export const positions = new Map<string, Position>();

export function openPosition(
  mint: string,
  entryPrice: number,
  live?: { rawTokens: string; decimals: number }
) {
  const pos: Position = {
    mint,
    entrySol: cfg.snipeSol,
    entryPrice,
    peakPrice: entryPrice,
    openedAt: Date.now(),
    soldFraction: 0,
    realizedSol: 0,
    status: "open",
    rawTokensInitial: live?.rawTokens,
    rawTokensRemaining: live?.rawTokens,
    decimals: live?.decimals,
  };
  positions.set(mint, pos);
  log("BUY", pos, entryPrice);
}

/**
 * A SellExecutor turns a "sell fraction f of the original position" decision
 * into realized SOL. Paper uses simulated math; live actually swaps on Jupiter.
 * Keeping it abstract lets the exit logic stay pure and unit-testable.
 */
export interface SellExecutor {
  sellFraction(pos: Position, fraction: number, price: number): Promise<number>;
}

export const paperExecutor: SellExecutor = {
  async sellFraction(pos, fraction, price) {
    return pos.entrySol * fraction * (price / pos.entryPrice);
  },
};

const liveExecutor: SellExecutor = {
  async sellFraction(pos, fraction, _price) {
    const rawSell = Math.floor(Number(pos.rawTokensInitial) * fraction);
    const proceeds = await sellViaJupiter(
      pos.mint,
      rawSell.toString(),
      pos.decimals!
    );
    pos.rawTokensRemaining = Math.max(
      0,
      Number(pos.rawTokensRemaining) - rawSell
    ).toString();
    return proceeds;
  },
};

/**
 * Feed live prices here. Returns an action string if it acted.
 * Exit rules, decided sober, executed without emotion:
 *   - at TP_MULTIPLE: sell TP_SELL_FRACTION (recover principal)
 *   - trail the remainder by TRAIL_PCT from peak
 *   - hard stop at STOP_PCT loss
 */
export async function onPrice(
  mint: string,
  price: number,
  exec: SellExecutor = paperExecutor
): Promise<string | null> {
  const pos = positions.get(mint);
  if (!pos || pos.status === "closed") return null;
  pos.peakPrice = Math.max(pos.peakPrice, price);
  const mult = price / pos.entryPrice;

  // hard stop
  if (mult <= 1 - cfg.stopPct) {
    return close(pos, price, "STOP", exec);
  }
  // take partial profit
  if (pos.soldFraction === 0 && mult >= cfg.tpMultiple) {
    pos.realizedSol += await exec.sellFraction(pos, cfg.tpSellFraction, price);
    pos.soldFraction = cfg.tpSellFraction;
    log("TP", pos, price);
    return "TP";
  }
  // trail the rest
  if (pos.soldFraction > 0) {
    const drawdown = 1 - price / pos.peakPrice;
    if (drawdown >= cfg.trailPct) return close(pos, price, "TRAIL", exec);
  }
  return null;
}

async function close(
  pos: Position,
  price: number,
  why: string,
  exec: SellExecutor
): Promise<string> {
  const remaining = 1 - pos.soldFraction;
  pos.realizedSol += await exec.sellFraction(pos, remaining, price);
  pos.soldFraction = 1;
  pos.status = "closed";
  log(`SELL_${why}`, pos, price);
  return why;
}

function log(action: string, pos: Position, price: number) {
  const pnl = pos.realizedSol - pos.entrySol;
  const row = {
    ts: new Date().toISOString(),
    mode: cfg.mode,
    action,
    mint: pos.mint,
    price,
    entryPrice: pos.entryPrice,
    mult: +(price / pos.entryPrice).toFixed(4),
    realizedSol: +pos.realizedSol.toFixed(6),
    pnlSol: +pnl.toFixed(6),
    status: pos.status,
  };
  appendFileSync(LEDGER, JSON.stringify(row) + "\n");
  console.log(
    `[${action}] ${pos.mint.slice(0, 6)}… ${row.mult}x  pnl=${row.pnlSol} SOL`
  );
}


// ============================================================
// LIVE EXECUTION — buy / sell / price feed
// ============================================================
/** Buy snipeSol worth of `mint`. Returns entry price (SOL per token). */
async function buyViaJupiter(
  mint: string,
  decimals: number
): Promise<{ entryPrice: number; rawTokens: string }> {
  const lamports = Math.floor(cfg.snipeSol * 1e9).toString();
  const q = await jupQuote(WSOL, mint, lamports);
  if (!q) throw new Error("no buy route at execution time");
  await executeSwap(q);
  const tokens = Number(q.outAmount) / 10 ** decimals;
  return { entryPrice: cfg.snipeSol / tokens, rawTokens: q.outAmount };
}

/** Sell `rawAmount` of `mint` back to SOL. Returns SOL proceeds. */
async function sellViaJupiter(
  mint: string,
  rawAmount: string,
  _decimals: number
): Promise<number> {
  const q = await jupQuote(mint, WSOL, rawAmount);
  if (!q) throw new Error("no sell route at execution time");
  await executeSwap(q);
  return Number(q.outAmount) / 1e9;
}

/** Poll Jupiter for the live SOL/token price and drive the exit logic. */
function livePricePoll(mint: string) {
  let busy = false;
  const timer = setInterval(async () => {
    if (busy) return;
    busy = true;
    try {
      const pos = positions.get(mint);
      if (!pos || pos.status === "closed") {
        clearInterval(timer);
        return;
      }
      const raw = pos.rawTokensRemaining ?? pos.rawTokensInitial!;
      if (Number(raw) <= 0) {
        clearInterval(timer);
        return;
      }
      const q = await jupQuote(mint, WSOL, raw);
      if (!q) return; // skip this tick
      const solOut = Number(q.outAmount) / 1e9;
      const tokens = Number(raw) / 10 ** pos.decimals!;
      const acted = await onPrice(mint, solOut / tokens, liveExecutor);
      if (acted === "STOP" || acted === "TRAIL") clearInterval(timer);
    } catch (e) {
      console.error("price poll error:", (e as Error).message);
    } finally {
      busy = false;
    }
  }, cfg.pricePollMs);
}


// ============================================================
// MAIN — listener wiring it all together
// ============================================================
const seen = new Set<string>(); // de-dupe: don't process the same pool twice

const conn = new Connection(cfg.rpcUrl, {
  wsEndpoint: cfg.rpcWss,
  commitment: "confirmed",
});

async function handleCandidate(pool: PoolInfo) {
  const mint = pool.baseMint;
  console.log(`\n→ candidate ${mint.toBase58()}`);
  const g = await runGauntlet(conn, pool);
  if (!g.pass) {
    console.log(
      `  ✗ REJECTED [${g.score}/100 ${g.riskLevel}]: ${g.reasons.join(" | ")}`
    );
    return;
  }
  console.log(
    `  ✓ passed gauntlet [${g.score}/100 ${g.riskLevel}]  ` +
      `top=${g.topHolderPct != null ? (g.topHolderPct * 100).toFixed(1) + "%" : "n/a"} ` +
      `liq=${g.liquiditySol != null ? g.liquiditySol.toFixed(1) + " SOL" : "n/a"}`
  );

  if (cfg.mode === "paper") {
    // paper: enter at price 1.0 and let the mock walk drive the exit logic
    openPosition(mint.toBase58(), 1.0);
    mockPriceWalk(mint.toBase58());
    return;
  }

  // ---- LIVE ----
  const openCount = [...positions.values()].filter(
    (p) => p.status === "open"
  ).length;
  if (openCount >= cfg.maxPositions) {
    console.log(`  · skipped: ${openCount}/${cfg.maxPositions} positions open`);
    return;
  }
  try {
    const { entryPrice, rawTokens } = await buyViaJupiter(
      mint.toBase58(),
      g.decimals
    );
    openPosition(mint.toBase58(), entryPrice, {
      rawTokens,
      decimals: g.decimals,
    });
    livePricePoll(mint.toBase58());
  } catch (e) {
    console.error(`  ✗ live buy failed: ${(e as Error).message}`);
  }
}

// paper-mode price simulator so you can watch exit logic fire end-to-end
function mockPriceWalk(mint: string) {
  let p = 1.0;
  const t = setInterval(async () => {
    p *= 1 + (Math.random() - 0.45) * 0.25; // slight upward drift + noise
    const acted = await onPrice(mint, p);
    if (acted === "STOP" || acted === "TRAIL") clearInterval(t);
  }, 1500);
}

async function main() {
  // ---- live safety gate ----
  if (cfg.mode === "live") {
    if (!cfg.walletSecret)
      throw new Error("MODE=live but WALLET_SECRET_KEY is empty. Refusing to start.");
    if (!cfg.confirmLive)
      throw new Error(
        "MODE=live but CONFIRM_LIVE is not true. Set CONFIRM_LIVE=true to trade real funds (burner wallet only)."
      );
    getWallet(); // fail fast if the key is malformed
  }

  console.log(`
┌──────────────────────────────────────────┐
│  sol-sniper  ·  MODE = ${cfg.mode.toUpperCase().padEnd(6)}            │
│  ${
    cfg.mode === "paper"
      ? "no real money at risk — proving logic"
      : "⚠ LIVE — real funds on a burner wallet"
  }  │
│  size=${cfg.snipeSol} SOL  tp=${cfg.tpMultiple}x  stop=-${cfg.stopPct * 100}%      │
└──────────────────────────────────────────┘
`);

  console.log("listening for new Raydium pools…");
  conn.onLogs(
    RAYDIUM_AMM_V4,
    async ({ logs, err, signature }) => {
      if (err) return;
      if (!logs.some((l) => l.includes("initialize2"))) return;
      if (seen.has(signature)) return;
      seen.add(signature);

      const pool = await decodeInitialize2(
        conn,
        signature,
        RAYDIUM_AMM_V4
      ).catch(() => null);
      if (pool) await handleCandidate(pool).catch(console.error);
    },
    "confirmed"
  );
}

// Only auto-run when executed directly (so tests can import this file safely).
const isEntrypoint =
  process.argv[1] != null &&
  fileURLToPath(import.meta.url) === process.argv[1];
if (isEntrypoint) {
  main().catch((e) => {
    console.error("fatal:", e);
    process.exit(1);
  });
}
