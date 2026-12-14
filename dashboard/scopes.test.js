// SPDX-License-Identifier: Apache-2.0
// Scopes (scopes.js): posições conferidas contra a BT.709 e as barras de cor.
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const S = require("./scopes.js");

const image = (w, h, f) => { const px = new Uint8ClampedArray(w * h * 4);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) px.set([...f(x, y), 255], 4 * (y * w + x)); return px; };

test("waveform de uma rampa de cinza é a diagonal, igual nos quatro traços", () => {
  const w = S.waveform(image(256, 3, x => [x, x, x]), 256, 3, 256);
  for (const k of ["y", "r", "g", "b"]) {
    for (let c = 0; c < 256; c++) for (let code = 0; code < 256; code++)
      assert.equal(w[k][(255 - code) * 256 + c], code === c ? 3 : 0, `${k} coluna ${c} código ${code}`);
  }
});

test("waveform: luma BT.709 e parade separam os canais", () => {
  const w = S.waveform(image(4, 1, () => [255, 0, 0]), 4, 1, 4);
  const row = code => (255 - code) * 4;
  assert.equal(w.r[row(255)], 1); assert.equal(w.g[row(0)], 1); assert.equal(w.b[row(0)], 1);
  assert.equal(w.y[row(54)], 1);  // 0,2126 · 255 = 54,2
});

test("vectorscope: cinzas no centro, vermelho a 103° e barras nos alvos", () => {
  const size = 256, t = S.targets(size);
  const v = S.vectorscope(image(8, 8, (x, y) => [x * 30, x * 30, x * 30]), 8, 8, size);
  assert.equal(v[128 * size + 128], 64);
  for (const n of [64, 255, 256]) {  // todos os 256 cinzas no centro, em qualquer tamanho
    const g = S.vectorscope(image(256, 1, x => [x, x, x]), 256, 1, n);
    assert.equal(g[Math.floor(n / 2) * n + Math.floor(n / 2)], 256, `tamanho ${n}`);
  }
  const [, cb, cr] = S.ycbcr(1, 0, 0);
  assert.ok(Math.abs(cr - 0.5) < 1e-12);
  assert.ok(Math.abs(Math.atan2(cr, cb) * 180 / Math.PI - 103) < 0.5);
  for (const [k, c] of Object.entries({ R: [255, 0, 0], G: [0, 255, 0], B: [0, 0, 255], Yl: [255, 255, 0] })) {
    const one = S.vectorscope(image(1, 1, () => c), 1, 1, size);
    const i = one.findIndex(n => n === 1), [u, vv] = t[k].p100;
    assert.equal(i, Math.floor(vv) * size + Math.floor(u), k);
  }
  // 75 % fica a 3/4 do raio de 100 % (sinal linear em R'G'B').
  const r75 = Math.hypot(t.R.p75[0] - 128, t.R.p75[1] - 128), r100 = Math.hypot(t.R.p100[0] - 128, t.R.p100[1] - 128);
  assert.ok(Math.abs(r75 / r100 - 0.75) < 1e-12);
});

test("custo: quadro 960×540 completo", () => {
  let seed = 7; const rnd = () => (seed = (seed * 1103515245 + 12345) & 0x7fffffff) & 255;
  const px = image(960, 540, () => [rnd(), rnd(), rnd()]);
  const t0 = performance.now();
  S.waveform(px, 960, 540, 512); S.vectorscope(px, 960, 540, 256);
  const ms = performance.now() - t0;
  console.log(`# waveform+vectorscope 960x540: ${ms.toFixed(1)} ms`);
  assert.ok(ms < 400, ms);
});
