// SPDX-License-Identifier: Apache-2.0
// Modelo do painel (editor.js): estado <-> receita e edição de pontos. Rode: node --test dashboard/
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const R = require("./receita.js");
const E = require("./editor.js");
const G = require("./gpu.js");
const C = require("./cor.js");

const ROOT = path.join(__dirname, "..");
const read = p => fs.readFileSync(path.join(ROOT, p), "utf8");
const sample = [[0.18, 0.18, 0.18], [0.6, 0.1, 0.05], [0.05, 0.1, 0.6], [0.2, 0.5, 0.1], [1.05, 0.9, 0.8], [0.01, 0.0, 0.02]];

test("só os ajustes globais gravam receita v1 com os mesmos bytes de antes", () => {
  const st = E.emptyState(); Object.assign(st, { ev: -0.45, power: 1.12, sat: 0.97 });
  const r = E.toRecipe(st, "Sol de trigo");
  assert.equal(r.schema, "vangogh.recipe/1");
  assert.deepEqual(r.operations, R.parse(read("examples/wheat.json")).operations);
});

test("menor esquema que representa o estado", () => {
  const st = E.emptyState();
  st.gains = [1.1, 1, 0.9]; assert.equal(E.toRecipe(st).schema, "vangogh.recipe/2");
  st.curves.red = [[0, 0], [0.5, 0.55], [1, 1]]; assert.equal(E.toRecipe(st).schema, "vangogh.recipe/3");
  st.layers.push(E.newLayer(0.7)); assert.equal(E.toRecipe(st).schema, "vangogh.recipe/4");
  let ops = E.toRecipe(st).operations.map(o => o.op);
  assert.deepEqual(ops, ["white_balance", "contrast", "exposure", "saturation", "curves", "secondary"]);
  E.setTemperature(st, 3200, 0); assert.equal(E.toRecipe(st).schema, "vangogh.recipe/5");
  ops = E.toRecipe(st).operations.map(o => o.op);
  assert.equal(ops[0], "chromatic_adaptation");
  E.setTemperature(st, 6504, 0); assert.equal(st.white, null);
  const apenas = E.emptyState(); E.setTemperature(apenas, 5000, 4);
  assert.equal(E.toRecipe(apenas).schema, "vangogh.recipe/5");
});

test("exemplos v3 e v4 abrem editáveis e voltam com o mesmo efeito", () => {
  for (const f of ["v3-curvas", "v4-secundaria", "v5-adaptacao"]) {
    const rec = R.parse(read(`examples/${f}.json`));
    const { state, problems } = E.fromRecipe(rec);
    assert.deepEqual(problems, [], f);
    const back = E.toRecipe(state, rec.name);
    for (const x of sample) R.apply(x, back).forEach((v, k) => assert.ok(Math.abs(v - R.apply(x, rec)[k]) < 1e-12, `${f} ${x}`));
  }
});

test("o que os controles não representam é apontado, nunca ajustado", () => {
  const { problems } = E.fromRecipe(R.parse(read("examples/v2-balanco-cdl.json")));
  assert.ok(problems.some(p => p.includes("cdl")), problems.join("; "));
  const doc = JSON.parse(read("examples/wheat.json")); doc.operations[0].pivot = 0.2;
  assert.ok(E.fromRecipe(R.validate(doc)).problems.some(p => p.includes("pivô")));
});

test("pontos: x estritamente crescente, pontas fixas, no máximo 16", () => {
  const pts = [[0, 0], [1, 1]];
  assert.equal(E.addPoint(pts, 0.5, 0.6), 1);
  assert.equal(E.addPoint(pts, 0.505, 0.6), -1, "perto demais de outro ponto");
  E.movePoint(pts, 1, 2, 2);                 // x preso antes da ponta, y no máximo da faixa
  assert.deepEqual(pts[1], [0.99, 1.1]);
  E.movePoint(pts, 0, 0.3, 0.1);             // ponta: x fixo
  assert.deepEqual(pts[0], [0, 0.1]);
  assert.equal(E.removePoint(pts, 0), false);
  for (let i = 1; i < 30; i++) E.addPoint(pts, i / 31, 0.5);
  assert.equal(pts.length, 16);
  for (let i = 1; i < pts.length; i++) assert.ok(pts[i][0] > pts[i - 1][0]);
  const st = E.emptyState(); st.curves.master = pts;
  assert.doesNotThrow(() => E.toRecipe(st));
});

test("prévia: LUT 33³ da receita perto do exato nas cores dos vetores", () => {
  const vec = JSON.parse(read("vetores/pixels-srgb8.json"));
  for (const nome of ["wheat", "v3-curvas"]) {
    const rec = R.validate(vec.casos[nome].receita), lut = G.bakeRecipe(rec, 33);
    let pior = 0;
    vec.entradas.forEach((c, i) => G.sample(lut, 33, c.map(v => v / 255)).forEach((v, k) => {
      pior = Math.max(pior, Math.abs(Math.floor(255 * v + 0.5) - vec.casos[nome].saidas[i][k]));
    }));
    assert.ok(pior <= 5, `${nome}: ${pior} códigos`);
  }
  // identidade: a LUT devolve a entrada
  const id = G.bake(c => c, 17);
  for (const s of [[0.1, 0.5, 0.9], [0.33, 0.66, 0.01]]) G.sample(id, 17, s).forEach((v, k) => assert.ok(Math.abs(v - s[k]) < 3e-3));
  void C;
});

test("temperatura e tint: ida e volta e conta-gotas de branco", () => {
  const st = E.emptyState();
  E.setTemperature(st, 3200, 6);
  const [t, tint] = E.temperatureOf(st);
  assert.ok(Math.abs(t - 3200) < 1e-6 && Math.abs(tint - 6) < 1e-6, `${t} ${tint}`);
  assert.deepEqual(E.temperatureOf(E.emptyState()), [6504, 0]);
  const cinzaQuente = [0.5, 0.38, 0.22];
  assert.ok(E.setWhiteFromPixel(st, cinzaQuente));
  const out = R.apply(cinzaQuente, E.toRecipe(st));
  assert.ok(Math.max(...out) - Math.min(...out) < 1e-12, String(out));
  assert.equal(E.setWhiteFromPixel(st, [0.0, 0.0, 0.9]), false);  // azul puro não é branco
});
