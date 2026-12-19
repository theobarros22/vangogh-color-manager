// SPDX-License-Identifier: Apache-2.0
// Paridade de pixels com o Python, caminho rápido contra genérico, histórico e benchmark.
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const R = require("./receita.js");
const C = require("./cor.js");
const { History } = require("./historico.js");

const ROOT = path.join(__dirname, "..");
const read = p => fs.readFileSync(path.join(ROOT, p), "utf8");
const vec = JSON.parse(read("vetores/pixels-srgb8.json"));
const src = new Uint8ClampedArray(vec.entradas.length * 4);
vec.entradas.forEach((c, i) => src.set([...c, 255], 4 * i));

test("pixels sRGB de 8 bits idênticos aos do Python, nos dois caminhos", () => {
  for (const [nome, c] of Object.entries(vec.casos)) {
    for (const generic of [false, true]) {
      const dst = new Uint8ClampedArray(src.length);
      const r = C.render(src, dst, R.validate(c.receita), { generic });
      let dif = 0;
      c.saidas.forEach((s, i) => s.forEach((v, k) => { if (dst[4 * i + k] !== v) dif++; }));
      assert.equal(dif, 0, `${nome} (${generic ? "genérico" : r.fast ? "rápido" : "genérico por necessidade"}): ${dif} canais diferentes`);
    }
  }
});

test("exibição BT.1886 (estúdio): pixels idênticos aos do Python, nos dois caminhos", () => {
  const v = JSON.parse(read("vetores/pixels-bt1886-8.json"));
  const s = new Uint8ClampedArray(v.entradas.length * 4);
  v.entradas.forEach((c, i) => s.set([...c, 255], 4 * i));
  C.setTransfer("bt1886");
  try {
    assert.equal(C.transfer(), "bt1886");
    for (const [nome, c] of Object.entries(v.casos)) {
      for (const generic of [false, true]) {
        const dst = new Uint8ClampedArray(s.length);
        C.render(s, dst, R.validate(c.receita), { generic });
        let dif = 0;
        c.saidas.forEach((o, i) => o.forEach((x, k) => { if (dst[4 * i + k] !== x) dif++; }));
        assert.equal(dif, 0, `${nome} (${generic ? "genérico" : "rápido"}): ${dif} canais diferentes`);
      }
    }
  } finally { C.setTransfer("srgb"); }
  assert.throws(() => C.setTransfer("pq"));
});

test("caminho rápido só quando a saturação é a última operação ativa", () => {
  assert.ok(C.plan(R.validate(vec.casos["wheat"].receita)));
  assert.equal(C.plan(R.validate(vec.casos["ordem-invertida"].receita)), null);
  assert.ok(C.plan(R.validate(vec.casos["desligada"].receita)));
  assert.ok(C.plan(R.validate(vec.casos["v2-por-canal"].receita)), "balanço e curvas por canal usam tabela");
  assert.equal(C.plan(R.validate(vec.casos["v4-secundaria"].receita)), null, "secundária mistura canais");
});

test("histórico segue a regra de vangogh.pilha.Historico", () => {
  const ident = R.parse(read("examples/identity.json")), trigo = R.parse(read("examples/wheat.json"));
  const h = new History(ident);
  assert.equal(h.change(ident), false);                 // mesmo hash: sem revisão
  assert.equal(h.revision, 1);
  assert.ok(h.change(trigo)); assert.equal(h.revision, 2);
  const alvo = R.parse(read("examples/piloto-alvo.json"));
  assert.ok(h.change(alvo)); assert.equal(h.revision, 3);
  assert.equal(h.undo().hash, R.hash(trigo));
  assert.equal(h.undo().hash, R.hash(ident));
  assert.throws(() => h.undo(), RangeError);
  assert.equal(h.redo().hash, R.hash(trigo));
  assert.ok(h.change(ident));                            // descarta o ramo de refazer
  assert.equal(h.canRedo, false); assert.equal(h.revision, 3);
  // Restauração exata: o estado desfeito reproduz os mesmos bytes canônicos.
  h.undo(); assert.equal(R.canonical(h.current.recipe), R.canonical(trigo));
});

test("benchmark 960×540: rápido contra genérico (só registra)", () => {
  const n = 960 * 540, img = new Uint8ClampedArray(4 * n), dst = new Uint8ClampedArray(4 * n);
  let s = 7; for (let i = 0; i < img.length; i++) { s = (1664525 * s + 1013904223) >>> 0; img[i] = s >>> 24; }
  const rec = R.validate(vec.casos["wheat"].receita), t = {};
  for (const generic of [false, true]) {
    C.render(img, dst, rec, { generic });
    const t0 = process.hrtime.bigint();
    for (let r = 0; r < 3; r++) C.render(img, dst, rec, { generic });
    t[generic ? "generico" : "rapido"] = Number(process.hrtime.bigint() - t0) / 3e6;
  }
  console.log(`# render 960x540 Sol de trigo: rápido ${t.rapido.toFixed(1)} ms, genérico ${t.generico.toFixed(1)} ms, ` +
              `ganho ${(t.generico / t.rapido).toFixed(1)}x (Node ${process.version})`);
  assert.ok(t.rapido > 0);
});
