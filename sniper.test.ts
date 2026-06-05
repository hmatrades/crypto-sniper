/**
 * Pure-logic tests — no RPC, no funds. Run: npm test
 * Covers the weighted safety score and the exit-discipline state machine.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  cfg,
  computeScore,
  riskBand,
  openPosition,
  onPrice,
  positions,
  paperExecutor,
  type SellExecutor,
} from "./sniper.ts";

// ── weighted safety score ──────────────────────────────────
test("a clean token (mint+freeze revoked, good holders, liquid, sellable) passes", () => {
  const { score, riskLevel } = computeScore({
    mintRevoked: true,
    freezeRevoked: true,
    topHolderOk: true,
    liquidityOk: true,
    lpLocked: null, // unverified — no points, caps at 85
    honeypotOk: true,
  });
  assert.equal(score, 85); // 20+15+15+20+0+15
  assert.ok(score >= cfg.minSafetyScore);
  assert.equal(riskLevel, "LOW");
});

test("LP-burned clean token scores a perfect 100 / VERY_LOW", () => {
  const { score, riskLevel } = computeScore({
    mintRevoked: true,
    freezeRevoked: true,
    topHolderOk: true,
    liquidityOk: true,
    lpLocked: true,
    honeypotOk: true,
  });
  assert.equal(score, 100);
  assert.equal(riskLevel, "VERY_LOW");
});

test("un-revoked mint authority drops a token below the pass threshold", () => {
  const { score } = computeScore({
    mintRevoked: false, // -20
    freezeRevoked: true,
    topHolderOk: true,
    liquidityOk: true,
    lpLocked: false,
    honeypotOk: true,
  });
  assert.equal(score, 65);
  assert.ok(score < 70);
});

test("honeypot zeroes its component and tanks the score", () => {
  const { score } = computeScore({
    mintRevoked: true,
    freezeRevoked: true,
    topHolderOk: true,
    liquidityOk: false, // honeypots usually pair thin liquidity too
    lpLocked: false,
    honeypotOk: false,
  });
  assert.equal(score, 50); // 20+15+15
  assert.ok(score < 70);
});

test("risk bands match the ported thresholds", () => {
  assert.equal(riskBand(95), "VERY_LOW");
  assert.equal(riskBand(70), "LOW");
  assert.equal(riskBand(50), "MEDIUM");
  assert.equal(riskBand(30), "HIGH");
  assert.equal(riskBand(10), "VERY_HIGH");
});

// ── exit discipline ────────────────────────────────────────
// Force deterministic config for the math below.
cfg.snipeSol = 1;
cfg.tpMultiple = 2;
cfg.tpSellFraction = 0.5;
cfg.trailPct = 0.3;
cfg.stopPct = 0.5;

test("take-profit sells half at the multiple, then trailing stop closes the rest", async () => {
  const mint = "TPTRAIL";
  openPosition(mint, 1.0);

  assert.equal(await onPrice(mint, 1.5, paperExecutor), null); // below TP
  assert.equal(await onPrice(mint, 2.0, paperExecutor), "TP"); // sell 0.5 @ 2x
  let pos = positions.get(mint)!;
  assert.equal(pos.soldFraction, 0.5);
  assert.equal(pos.realizedSol, 1.0); // 1 * 0.5 * 2

  assert.equal(await onPrice(mint, 4.0, paperExecutor), null); // new peak, no exit
  // drop 30% from peak (4.0 -> 2.8) triggers the trail on the remaining half
  const acted = await onPrice(mint, 2.8, paperExecutor);
  assert.equal(acted, "TRAIL");
  pos = positions.get(mint)!;
  assert.equal(pos.status, "closed");
  assert.equal(pos.realizedSol, 1.0 + 1.0 * 0.5 * 2.8); // 2.4 SOL total
  assert.ok(pos.realizedSol - pos.entrySol > 0); // net profit
});

test("hard stop closes the whole position on a deep drop", async () => {
  const mint = "STOPME";
  openPosition(mint, 1.0);
  assert.equal(await onPrice(mint, 0.5, paperExecutor), "STOP"); // -50%
  const pos = positions.get(mint)!;
  assert.equal(pos.status, "closed");
  assert.equal(pos.realizedSol, 0.5); // 1 * 1.0 * 0.5
  assert.ok(pos.realizedSol - pos.entrySol < 0); // realized loss
});

test("a custom (live-style) executor receives the sell fractions", async () => {
  const calls: { fraction: number; price: number }[] = [];
  const spy: SellExecutor = {
    async sellFraction(_pos, fraction, price) {
      calls.push({ fraction, price });
      return fraction * 10; // arbitrary proceeds
    },
  };
  const mint = "SPYEXEC";
  openPosition(mint, 1.0);
  await onPrice(mint, 2.0, spy); // TP → fraction 0.5
  await onPrice(mint, 0.4, spy); // STOP → remaining 0.5
  assert.deepEqual(
    calls.map((c) => c.fraction),
    [0.5, 0.5]
  );
});
