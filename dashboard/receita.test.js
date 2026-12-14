// SPDX-License-Identifier: Apache-2.0
// Paridade do leitor do painel com a referência Python. Rode: node --test dashboard/
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const R = require("./receita.js");

const ROOT = path.join(__dirname, "..");
const read = p => fs.readFileSync(path.join(ROOT, p), "utf8");
const vectors = JSON.parse(read("vetores/receita-v1.json"));
const invalid = JSON.parse(read("vetores/receitas-invalidas.json")).casos;

test("vetores batem com a fórmula independente", () => {
  for (const [name, c] of Object.entries(vectors.casos)) {
    const rec = R.parse(read(c.arquivo));
    vectors.entradas.forEach((x, i) => {
      R.apply(x, rec).forEach((v, k) => {
        assert.ok(Math.abs(v - c.saidas[i][k]) <= vectors.tolerancia_absoluta, `${name} ${x} canal ${k}: ${v} vs ${c.saidas[i][k]}`);
      });
    });
  }
});

test("receitas v2 a v5 batem com o Python a 1e-12", () => {
  const v = JSON.parse(read("vetores/receitas-v2-v5.json"));
  for (const [name, c] of Object.entries(v.casos)) {
    const rec = R.parse(read(c.arquivo));
    v.entradas.forEach((x, i) => R.apply(x, rec).forEach((y, k) => {
      assert.ok(Math.abs(y - c.saidas[i][k]) <= v.tolerancia_absoluta, `${name} ${x} canal ${k}: ${y} vs ${c.saidas[i][k]}`);
    }));
  }
});

test("v2 a v5: mesmas recusas do Python", () => {
  const dom = { input: { ...R.DOMAIN }, output: { ...R.DOMAIN } };
  const base = (schema, ops) => ({ schema, id: "x", name: "X", revision: 1, domain: dom, operations: ops });
  const casos = [
    [base("vangogh.recipe/1", [{ op: "white_balance", gains: [1, 1, 1] }]), "só existe em vangogh.recipe/2"],
    [base("vangogh.recipe/2", [{ op: "curves", master: [[0, 0], [1, 1]] }]), "só existe em vangogh.recipe/3"],
    [base("vangogh.recipe/3", [{ op: "secondary", layers: [] }]), "só existe em vangogh.recipe/4"],
    [base("vangogh.recipe/3", [{ op: "curves", master: [[0.5, 0], [0.2, 1]] }]), "estritamente crescente"],
    [base("vangogh.recipe/3", [{ op: "curves" }]), "ao menos uma curva"],
    [base("vangogh.recipe/2", [{ op: "cdl", slope: [1, 1, 1], offset: [0, 0, 0], power: [1, 0, 1] }]), "power[1]"],
    [base("vangogh.recipe/4", [{ op: "secondary", layers: [{ hue: 0 }] }]), "layers[0].hue_width"],
    [base("vangogh.recipe/4", [{ op: "chromatic_adaptation", method: "bradford", source_white: [0.4, 0.4] }]), "só existe em vangogh.recipe/5"],
    [base("vangogh.recipe/5", [{ op: "chromatic_adaptation", method: "cat02", source_white: [0.4, 0.4] }]), "não suportado"],
    [base("vangogh.recipe/5", [{ op: "chromatic_adaptation", method: "bradford", source_white: [0.7, 0.4] }]), "source_white[0]"],
    [base("vangogh.recipe/5", [{ op: "chromatic_adaptation", method: "bradford", source_white: [0.4] }]), "[x, y]"],
    [base("vangogh.recipe/5", [{ op: "chromatic_adaptation", source_white: [0.4, 0.4] }]), "method: parâmetro obrigatório"],
  ];
  for (const [doc, campo] of casos) assert.throws(() => R.validate(doc), e => e instanceof R.InvalidRecipe && e.message.includes(campo), campo);
});

test("recusa os mesmos documentos que o Python", () => {
  for (const c of invalid) {
    assert.throws(() => R.parse(c.texto), err => err instanceof R.InvalidRecipe && err.message.includes(c.campo), c.caso);
  }
});

test("migração de preview/0 equivale ao Sol de trigo", () => {
  const mig = R.migratePreview0(read("examples/preview0-sol-de-trigo.json"), "sol-de-trigo", "Sol de trigo");
  const wheat = R.parse(read("examples/wheat.json"));
  assert.deepEqual(mig.operations, wheat.operations);
  assert.equal(mig.provenance.migrated_from, "vangogh.preview/0");
});

test("salvar e reabrir conserva a receita", () => {
  for (const f of ["identity", "wheat", "piloto-alvo", "v2-balanco-cdl", "v3-curvas", "v4-secundaria", "v5-adaptacao"]) {
    const rec = R.parse(read(`examples/${f}.json`));
    const again = R.parse(R.serialize(R.parse(R.serialize(rec))));
    assert.deepEqual(again, rec);
  }
});

test("chaves herdadas do protótipo não passam como parâmetro", () => {
  const doc = JSON.parse(read("examples/wheat.json"));
  doc.operations[1].toString = 1;
  assert.throws(() => R.validate(doc), /toString/);
  assert.throws(() => R.parse('{"schema":"vangogh.recipe/1","__proto__":{}}'), /__proto__/);
});

test("forma canônica e hash iguais aos do Python", () => {
  for (const c of JSON.parse(read("vetores/canonicos.json"))) {
    assert.equal(R.canonical(c.documento), c.canonico, c.documento.id);
    assert.equal(R.hash(c.documento), c.hash, c.documento.id);
  }
});

test("SHA-256 próprio confere com o do Node", () => {
  const { createHash } = require("node:crypto");
  for (const s of ["", "abc", "a".repeat(55), "a".repeat(56), "a".repeat(64), "ç€😀".repeat(40)])
    assert.equal(R.sha256Hex(s), createHash("sha256").update(s, "utf8").digest("hex"), s.slice(0, 10));
});

test("pyFloat segue o repr do Python", () => {
  const casos = { 1: "1.0", 0.1: "0.1", 5e-5: "5e-05", 1e-4: "0.0001", 1e16: "1e+16", 123.456: "123.456",
    [-0.45]: "-0.45", 1e15: "1000000000000000.0", 1.5e-7: "1.5e-07", 0.30000000000000004: "0.30000000000000004" };
  for (const [x, esperado] of Object.entries(casos)) assert.equal(R.pyFloat(Number(x)), esperado, x);
});

test("adaptação: matriz igual à do colour-science e temperatura igual ao Python", () => {
  const A = R.adaptation;
  // colour-science 0.4.7 (ver tests/receita_v5/test_v5.py)
  const ref = [[0.809900713692461, -0.341122589013053, -0.08211870548306134],
    [0.01582900356053074, 1.1159844314666014, -0.03412265447605513],
    [0.03994292980383888, 0.1496275062674408, 2.711958227765001]];
  A.matrix([0.423919, 0.406238]).forEach((row, i) => row.forEach((v, j) => assert.ok(Math.abs(v - ref[i][j]) < 1e-13)));
  assert.deepEqual(A.whiteFromTemperature(6504, 0), [0.3127, 0.329]);
  const w = A.whiteFromTemperature(3200, 0);  // python -m vangogh branco 3200 -> 0.423919, 0.406238
  assert.ok(Math.abs(w[0] - 0.423919) < 5e-7 && Math.abs(w[1] - 0.406238) < 5e-7, String(w));
  for (const [t, tint] of [[2000, 0], [3200, 12], [5600, -8], [9000, 25], [15000, -30], [6504, 3]]) {
    const [t2, tint2] = A.temperatureFromWhite(A.whiteFromTemperature(t, tint));
    assert.ok(Math.abs(t2 - t) < 1e-6 * t && Math.abs(tint2 - tint) < 1e-6, `${t} ${tint} -> ${t2} ${tint2}`);
  }
  // Conta-gotas: o branco de um pixel o deixa neutro.
  const rec = (white) => R.validate({ schema: "vangogh.recipe/5", id: "x", name: "X", revision: 1,
    domain: { input: { ...R.DOMAIN }, output: { ...R.DOMAIN } }, operations: [{ op: "chromatic_adaptation", method: "bradford", source_white: white }] });
  const px = [0.42, 0.31, 0.17], out = R.apply(px, rec(A.whiteOf(px)));
  assert.ok(Math.max(...out) - Math.min(...out) < 1e-12, String(out));
});
