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

test("receitas v2 a v4 batem com o Python a 1e-12", () => {
  const v = JSON.parse(read("vetores/receitas-v2-v4.json"));
  for (const [name, c] of Object.entries(v.casos)) {
    const rec = R.parse(read(c.arquivo));
    v.entradas.forEach((x, i) => R.apply(x, rec).forEach((y, k) => {
      assert.ok(Math.abs(y - c.saidas[i][k]) <= v.tolerancia_absoluta, `${name} ${x} canal ${k}: ${y} vs ${c.saidas[i][k]}`);
    }));
  }
});

test("v2 a v4: mesmas recusas do Python", () => {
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
  for (const f of ["identity", "wheat", "piloto-alvo", "v2-balanco-cdl", "v3-curvas", "v4-secundaria"]) {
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
