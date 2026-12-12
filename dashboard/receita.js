// SPDX-License-Identifier: Apache-2.0
// Leitor da receita v1 para o painel. Espelha vangogh/receita.py.
// A referência numérica e o hash canônico continuam sendo os do Python.
(function (root) {
  "use strict";
  const SCHEMA = "vangogh.recipe/1";
  const PREVIEW = "vangogh.preview/0";
  const DOMAIN = { model: "rgb", primaries: "bt709", white: "d65", transfer: "linear" };
  const OPS = {
    contrast: { power: [1e-3, 4], pivot: [1e-3, 1] },
    exposure: { ev: [-10, 10] },
    saturation: { amount: [0, 4] },
  };
  const ROOT_KEYS = ["schema", "id", "name", "revision", "domain", "operations", "intensity", "provenance"];
  const REQUIRED = ["schema", "id", "name", "revision", "domain", "operations"];
  const RE_ID = /^[a-z0-9][a-z0-9-]{0,63}$/;
  const RE_GEN = /^[A-Za-z0-9][A-Za-z0-9 ._+-]{0,79}$/;
  const WEIGHTS = [0.2126, 0.7152, 0.0722];

  class InvalidRecipe extends Error {
    constructor(errors) { super(errors.join("; ")); this.errors = errors; }
  }
  const own = (o, k) => Object.prototype.hasOwnProperty.call(o, k);
  const isObj = v => v !== null && typeof v === "object" && !Array.isArray(v);
  const keys = o => Object.keys(o).sort();

  // JSON estrito: JSON.parse aceita chaves duplicadas e fica com a última.
  // Este analisador recusa duplicatas e delega números e textos ao JSON.parse.
  function parseStrict(text) {
    let i = 0;
    const fail = msg => { throw new InvalidRecipe([`JSON inválido: ${msg} na posição ${i}`]); };
    const ws = () => { while (" \t\n\r".includes(text[i]) && i < text.length) i++; };
    function value() {
      ws();
      const c = text[i];
      if (c === "{") {
        i++; const obj = {}; ws();
        if (text[i] === "}") { i++; return obj; }
        for (;;) {
          ws(); if (text[i] !== '"') fail("esperada chave");
          const k = string();
          if (Object.prototype.hasOwnProperty.call(obj, k)) throw new InvalidRecipe([`chave duplicada '${k}'`]);
          ws(); if (text[i++] !== ":") fail("esperado ':'");
          Object.defineProperty(obj, k, { value: value(), enumerable: true, writable: true, configurable: true });
          ws(); const d = text[i++];
          if (d === "}") return obj;
          if (d !== ",") fail("esperado ',' ou '}'");
        }
      }
      if (c === "[") {
        i++; const arr = []; ws();
        if (text[i] === "]") { i++; return arr; }
        for (;;) {
          arr.push(value()); ws(); const d = text[i++];
          if (d === "]") return arr;
          if (d !== ",") fail("esperado ',' ou ']'");
        }
      }
      if (c === '"') return string();
      const m = /^(?:-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?|true|false|null)/.exec(text.slice(i));
      if (!m) {
        if (/^-?(NaN|Infinity)/.test(text.slice(i))) throw new InvalidRecipe([`valor não finito ${text.slice(i).match(/NaN|Infinity/)[0]} no JSON`]);
        fail("valor inesperado");
      }
      i += m[0].length;
      return JSON.parse(m[0]);
    }
    function string() {
      const m = /^"(?:[^"\\\u0000-\u001f]|\\(?:["\\/bfnrt]|u[0-9a-fA-F]{4}))*"/.exec(text.slice(i));
      if (!m) fail("texto mal formado");
      i += m[0].length;
      return JSON.parse(m[0]);
    }
    const v = value(); ws();
    if (i !== text.length) fail("conteúdo após o fim");
    return v;
  }

  function num(v, path, [lo, hi], errors) {
    if (typeof v !== "number") { errors.push(`${path}: esperado número`); return null; }
    if (!Number.isFinite(v)) { errors.push(`${path}: valor não finito`); return null; }
    if (v < lo || v > hi) { errors.push(`${path}: ${v} fora de [${lo}, ${hi}]`); return null; }
    return v === 0 ? 0 : v;
  }

  function checkDomain(d, path, errors) {
    if (!isObj(d)) { errors.push(`${path}: esperado objeto`); return; }
    for (const k of keys(d)) if (!own(DOMAIN, k)) errors.push(`${path}.${k}: campo desconhecido`);
    for (const k of keys(DOMAIN)) {
      if (!own(d, k)) errors.push(`${path}.${k}: campo obrigatório ausente`);
      else if (d[k] !== DOMAIN[k]) errors.push(`${path}.${k}: '${d[k]}' não suportado em v1 (esperado '${DOMAIN[k]}')`);
    }
  }

  function validate(doc) {
    if (!isObj(doc)) throw new InvalidRecipe(["$: esperado objeto JSON"]);
    const schema = doc.schema;
    if (schema === PREVIEW) throw new InvalidRecipe([`$.schema: ${PREVIEW} exige migração explícita (migratePreview0)`]);
    if (typeof schema !== "string" || !schema.startsWith("vangogh.recipe/")) throw new InvalidRecipe([`$.schema: esquema desconhecido '${schema}'`]);
    if (schema !== SCHEMA) throw new InvalidRecipe([`$.schema: versão não suportada '${schema}'; este leitor aceita ${SCHEMA}`]);
    const errors = [];
    for (const k of keys(doc)) if (!ROOT_KEYS.includes(k)) errors.push(`$.${k}: campo desconhecido`);
    for (const k of REQUIRED) if (!(k in doc)) errors.push(`$.${k}: campo obrigatório ausente`);
    if ("id" in doc && !(typeof doc.id === "string" && RE_ID.test(doc.id)))
      errors.push("$.id: use 1 a 64 caracteres a-z, 0-9 e hífen, iniciando por letra ou dígito");
    const n = doc.name;
    if ("name" in doc && !(typeof n === "string" && n.trim() && n.length <= 120 && n === n.trim()))
      errors.push("$.name: texto de 1 a 120 caracteres, sem espaços nas pontas");
    const r = doc.revision;
    if ("revision" in doc && !(Number.isInteger(r) && r >= 1 && r <= 2 ** 53)) errors.push("$.revision: inteiro positivo");
    if ("domain" in doc) {
      const d = doc.domain;
      if (!isObj(d) || keys(d).join() !== "input,output") errors.push("$.domain: esperado objeto com exatamente input e output");
      else { checkDomain(d.input, "$.domain.input", errors); checkDomain(d.output, "$.domain.output", errors); }
    }
    const ops = [];
    if ("operations" in doc) {
      if (!Array.isArray(doc.operations)) errors.push("$.operations: esperado lista ordenada");
      else {
        const seen = new Set();
        doc.operations.forEach((op, idx) => {
          const p = `$.operations[${idx}]`;
          if (!isObj(op)) { errors.push(`${p}: esperado objeto`); return; }
          const spec = OPS[op.op];
          if (!own(OPS, op.op)) { errors.push(`${p}.op: operação desconhecida '${op.op}'`); return; }
          if (seen.has(op.op)) errors.push(`${p}.op: '${op.op}' repetida; v1 aceita cada operação uma vez`);
          seen.add(op.op);
          const out = { op: op.op };
          for (const k of keys(op)) if (!own(spec, k) && k !== "op" && k !== "enabled") errors.push(`${p}.${k}: parâmetro desconhecido para '${op.op}'`);
          for (const k of Object.keys(spec)) {
            if (!own(op, k)) errors.push(`${p}.${k}: parâmetro obrigatório ausente`);
            else out[k] = num(op[k], `${p}.${k}`, spec[k], errors);
          }
          const en = "enabled" in op ? op.enabled : true;
          if (typeof en !== "boolean") errors.push(`${p}.enabled: esperado booleano`);
          out.enabled = en !== false;
          ops.push(out);
        });
      }
    }
    const intensity = num("intensity" in doc ? doc.intensity : 1, "$.intensity", [0, 1], errors);
    const out = { schema: SCHEMA, id: doc.id, name: n, revision: r,
      domain: { input: { ...DOMAIN }, output: { ...DOMAIN } }, operations: ops, intensity };
    if ("provenance" in doc) {
      const p = doc.provenance;
      if (!isObj(p)) errors.push("$.provenance: esperado objeto");
      else {
        for (const k of keys(p)) if (k !== "generator" && k !== "migrated_from") errors.push(`$.provenance.${k}: campo desconhecido`);
        if ("generator" in p && !(typeof p.generator === "string" && RE_GEN.test(p.generator)))
          errors.push("$.provenance.generator: 1 a 80 caracteres A-Z, a-z, 0-9, espaço, ponto, + ou -; sem caminhos");
        if ("migrated_from" in p && p.migrated_from !== PREVIEW) errors.push(`$.provenance.migrated_from: valor não reconhecido '${p.migrated_from}'`);
        out.provenance = Object.fromEntries(keys(p).map(k => [k, p[k]]));
      }
    }
    if (errors.length) throw new InvalidRecipe(errors);
    return out;
  }

  function parse(text) { return validate(parseStrict(text)); }

  function migratePreview0(doc, id = "preview", name = "Receita do painel") {
    if (typeof doc === "string") doc = parseStrict(doc);
    if (!isObj(doc)) throw new InvalidRecipe(["$: esperado objeto JSON"]);
    if (doc.schema !== PREVIEW) throw new InvalidRecipe([`$.schema: esperado ${PREVIEW}`]);
    const expected = ["contrast", "domain", "ev", "pivot", "saturation", "schema"];
    const errors = [];
    for (const k of keys(doc)) if (!expected.includes(k)) errors.push(`$.${k}: campo desconhecido em ${PREVIEW}`);
    for (const k of expected) if (!(k in doc)) errors.push(`$.${k}: campo obrigatório ausente`);
    if ("domain" in doc && doc.domain !== "linear-srgb") errors.push(`$.domain: '${doc.domain}' não tem migração definida`);
    if (errors.length) throw new InvalidRecipe(errors);
    return validate({ schema: SCHEMA, id, name, revision: 1,
      domain: { input: { ...DOMAIN }, output: { ...DOMAIN } },
      operations: [
        { op: "contrast", power: doc.contrast, pivot: doc.pivot },
        { op: "exposure", ev: doc.ev },
        { op: "saturation", amount: doc.saturation },
      ],
      provenance: { generator: "vangogh painel", migrated_from: PREVIEW } });
  }

  function sortKeys(v) {
    if (Array.isArray(v)) return v.map(sortKeys);
    if (isObj(v)) return Object.fromEntries(keys(v).map(k => [k, sortKeys(v[k])]));
    return v;
  }
  function serialize(recipe) { return JSON.stringify(sortKeys(validate(recipe)), null, 2) + "\n"; }

  // Número como o repr() do Python: mesmos dígitos mínimos do JavaScript, mas notação
  // científica fora de 1e-4 <= |x| < 1e16, expoente com 2 dígitos e ".0" em inteiros.
  function pyFloat(x) {
    if (!Number.isFinite(x)) throw new Error("número não finito");
    if (x === 0) return Object.is(x, -0) ? "-0.0" : "0.0";
    const [mant, e] = x.toExponential().split("e");     // dígitos mínimos, ex. "5e-5", "1.12e+0"
    const exp = Number(e), neg = mant[0] === "-";
    const digs = mant.replace("-", "").replace(".", "");
    if (exp < -4 || exp >= 16) {
      const m = digs.length > 1 ? digs[0] + "." + digs.slice(1) : digs;
      return (neg ? "-" : "") + m + "e" + (exp < 0 ? "-" : "+") + String(Math.abs(exp)).padStart(2, "0");
    }
    let out;
    if (exp < 0) out = "0." + "0".repeat(-exp - 1) + digs;
    else if (digs.length <= exp + 1) out = digs + "0".repeat(exp + 1 - digs.length) + ".0";
    else out = digs.slice(0, exp + 1) + "." + digs.slice(exp + 1);
    return (neg ? "-" : "") + out;
  }
  // Forma canônica idêntica a vangogh.receita.canonico: chaves ordenadas, sem espaços,
  // revisão inteira e demais números como float do Python.
  function canonical(recipe) {
    const enc = (v, key) => {
      if (Array.isArray(v)) return "[" + v.map(x => enc(x, null)).join(",") + "]";
      if (isObj(v)) return "{" + keys(v).sort().map(k => JSON.stringify(k) + ":" + enc(v[k], k)).join(",") + "}";
      if (typeof v === "number") return key === "revision" ? String(v) : pyFloat(v);
      return JSON.stringify(v);
    };
    return enc(validate(recipe), null);
  }
  // SHA-256 próprio (FIPS 180-4): funciona em file:// e no Node, sem depender de crypto.subtle.
  const K = Uint32Array.from([0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
    0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,0xe49b69c1,0xefbe4786,
    0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,
    0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,
    0x81c2c92e,0x92722c85,0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
    0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,0x748f82ee,0x78a5636f,
    0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2]);
  function sha256Hex(text) {
    const msg = new TextEncoder().encode(text), len = msg.length;
    const total = Math.ceil((len + 9) / 64) * 64, buf = new Uint8Array(total);
    buf.set(msg); buf[len] = 0x80;
    const view = new DataView(buf.buffer);
    view.setUint32(total - 8, Math.floor(len / 0x20000000)); view.setUint32(total - 4, (len * 8) >>> 0);
    const h = Uint32Array.from([0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19]);
    const w = new Uint32Array(64), rot = (x, n) => (x >>> n) | (x << (32 - n));
    for (let o = 0; o < total; o += 64) {
      for (let i = 0; i < 16; i++) w[i] = view.getUint32(o + 4 * i);
      for (let i = 16; i < 64; i++) {
        const s0 = rot(w[i-15], 7) ^ rot(w[i-15], 18) ^ (w[i-15] >>> 3), s1 = rot(w[i-2], 17) ^ rot(w[i-2], 19) ^ (w[i-2] >>> 10);
        w[i] = (w[i-16] + s0 + w[i-7] + s1) >>> 0;
      }
      let [a, b, c, d, e, f, g, hh] = h;
      for (let i = 0; i < 64; i++) {
        const t1 = (hh + (rot(e, 6) ^ rot(e, 11) ^ rot(e, 25)) + ((e & f) ^ (~e & g)) + K[i] + w[i]) >>> 0;
        const t2 = ((rot(a, 2) ^ rot(a, 13) ^ rot(a, 22)) + ((a & b) ^ (a & c) ^ (b & c))) >>> 0;
        hh = g; g = f; f = e; e = (d + t1) >>> 0; d = c; c = b; b = a; a = (t1 + t2) >>> 0;
      }
      [a, b, c, d, e, f, g, hh].forEach((v, i) => { h[i] = (h[i] + v) >>> 0; });
    }
    return Array.from(h, v => v.toString(16).padStart(8, "0")).join("");
  }
  const hash = recipe => "sha256:" + sha256Hex(canonical(recipe));

  const contrast = (rgb, p, pivot) => rgb.map(c => Math.sign(c) * pivot * (Math.abs(c) / pivot) ** p || 0);
  const exposure = (rgb, ev) => { const g = 2 ** ev; return rgb.map(c => c * g); };
  function saturation(rgb, s) {
    const y = WEIGHTS[0] * rgb[0] + WEIGHTS[1] * rgb[1] + WEIGHTS[2] * rgb[2];
    return rgb.map(c => y + s * (c - y));
  }
  function apply(rgb, recipe) {
    if (!Array.isArray(rgb) || rgb.length !== 3 || !rgb.every(c => typeof c === "number" && Number.isFinite(c)))
      throw new Error("Esperada cor RGB com três valores finitos");
    let x = rgb.slice();
    for (const op of recipe.operations) {
      if (!op.enabled) continue;
      if (op.op === "contrast") x = contrast(x, op.power, op.pivot);
      else if (op.op === "exposure") x = exposure(x, op.ev);
      else if (op.op === "saturation") x = saturation(x, op.amount);
    }
    const k = recipe.intensity;
    if (k === 0) return rgb.slice();
    if (k === 1) return x;
    return rgb.map((a, i) => a + k * (x[i] - a));
  }

  const api = { SCHEMA, PREVIEW, DOMAIN, InvalidRecipe, parseStrict, validate, parse, migratePreview0, serialize, apply,
    canonical, hash, sha256Hex, pyFloat };
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.VanGoghReceita = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
