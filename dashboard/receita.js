// SPDX-License-Identifier: Apache-2.0
// Leitor das receitas v1 a v4 para o painel. Espelha vangogh/receita.py e vangogh/curvas.py.
// Curvas e chave de secundária: porte do FilmCraft (MIT); ver THIRD_PARTY_NOTICES.md.
// A referência numérica e o hash canônico continuam sendo os do Python. Núcleo sem interface:
// serve ao painel, ao executável e aos futuros plugins.
(function (root) {
  "use strict";
  const SCHEMA = "vangogh.recipe/1";
  const SCHEMAS = ["vangogh.recipe/1", "vangogh.recipe/2", "vangogh.recipe/3", "vangogh.recipe/4", "vangogh.recipe/5"];
  const PREVIEW = "vangogh.preview/0";
  const DOMAIN = { model: "rgb", primaries: "bt709", white: "d65", transfer: "linear" };
  const OPS = {
    contrast: { power: [1e-3, 4], pivot: [1e-3, 1] },
    exposure: { ev: [-10, 10] },
    saturation: { amount: [0, 4] },
  };
  const OPS_V2 = { ...OPS, white_balance: { gains: [0.25, 4] }, cdl: { slope: [0, 8], offset: [-1, 1], power: [0.1, 4] } };
  const VECTOR_OPS = ["white_balance", "cdl"];
  const MAX_POINTS = 16;
  // [faixa de x, faixa de y, mínimo de pontos, neutro de y (null = identidade)]
  const TONE_CURVES = Object.fromEntries(["master", "red", "green", "blue"].map(k => [k, [[0, 1], [0, 1.1], 2, null]]));
  const HUE_CURVES = { hue_vs_hue: [[0, 0.999999], [-0.5, 0.5], 1, 0], hue_vs_sat: [[0, 0.999999], [0, 4], 1, 1],
    hue_vs_luma: [[0, 0.999999], [-0.5, 0.5], 1, 0], luma_vs_sat: [[0, 1], [0, 4], 1, 1] };
  const CURVE_OPS = { curves: TONE_CURVES, hue_curves: HUE_CURVES };
  const OPS_V3 = { ...OPS_V2, ...CURVE_OPS };
  const MAX_LAYERS = 8;
  const LAYER_FIELDS = { hue: [0, 0.999999], hue_width: [0, 1], sat_min: [0, 1], luma_min: [0, 1], luma_max: [0, 1],
    softness: [0.001, 0.5], hue_shift: [-0.5, 0.5], sat_gain: [0, 4], luma_offset: [-0.5, 0.5], gains: [0.25, 4] };
  const OPS_V4 = { ...OPS_V3, secondary: { layers: null } };
  // v5: adaptação cromática de Bradford (docs/receita-v5.md); o branco da cena em xy.
  const WHITE_RANGE = [[0.2, 0.6], [0.2, 0.5]];
  const ADAPT_METHODS = ["bradford"];
  const OPS_V5 = { ...OPS_V4, chromatic_adaptation: { source_white: null, method: null } };
  const TABLES = { "vangogh.recipe/1": OPS, "vangogh.recipe/2": OPS_V2, "vangogh.recipe/3": OPS_V3, "vangogh.recipe/4": OPS_V4,
    "vangogh.recipe/5": OPS_V5 };
  const MIGRATIONS = [PREVIEW, "vangogh.recipe/1", "vangogh.recipe/2", "vangogh.recipe/3", "vangogh.recipe/4"];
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

  function points(v, path, [xlo, xhi], fy, min, errors) {
    if (!(Array.isArray(v) && v.length >= min && v.length <= MAX_POINTS)) {
      errors.push(`${path}: esperada lista de ${min} a ${MAX_POINTS} pontos [x, y]`); return null;
    }
    const out = [];
    for (let i = 0; i < v.length; i++) {
      const p = v[i];
      if (!(Array.isArray(p) && p.length === 2)) { errors.push(`${path}[${i}]: esperado ponto [x, y]`); return null; }
      const x = num(p[0], `${path}[${i}][0]`, [xlo, xhi], errors), y = num(p[1], `${path}[${i}][1]`, fy, errors);
      if (x === null || y === null) return null;
      if (out.length && x <= out[out.length - 1][0]) { errors.push(`${path}[${i}][0]: x deve ser estritamente crescente`); return null; }
      out.push([x, y]);
    }
    return out;
  }

  function enabledOf(op, p, errors) {
    const en = "enabled" in op ? op.enabled : true;
    if (typeof en !== "boolean") errors.push(`${p}.enabled: esperado booleano`);
    return en !== false;
  }

  function curveOp(op, p, spec, errors) {
    const out = { op: op.op };
    for (const k of keys(op)) if (!own(spec, k) && k !== "op" && k !== "enabled") errors.push(`${p}.${k}: curva desconhecida para '${op.op}'`);
    const present = Object.keys(spec).filter(k => own(op, k));
    if (!present.length) errors.push(`${p}: informe ao menos uma curva (${Object.keys(spec).join(", ")})`);
    for (const k of present) { const [fx, fy, min] = spec[k]; out[k] = points(op[k], `${p}.${k}`, fx, fy, min, errors); }
    out.enabled = enabledOf(op, p, errors);
    return out;
  }

  function secondaryOp(op, p, errors) {
    const out = { op: "secondary" };
    for (const k of keys(op)) if (!["op", "enabled", "layers"].includes(k)) errors.push(`${p}.${k}: parâmetro desconhecido para 'secondary'`);
    const layers = op.layers, list = [];
    if (!(Array.isArray(layers) && layers.length >= 1 && layers.length <= MAX_LAYERS))
      errors.push(`${p}.layers: esperada lista de 1 a ${MAX_LAYERS} camadas`);
    else layers.forEach((cam, i) => {
      const q = `${p}.layers[${i}]`;
      if (!isObj(cam)) { errors.push(`${q}: esperado objeto`); return; }
      for (const k of keys(cam)) if (!own(LAYER_FIELDS, k)) errors.push(`${q}.${k}: campo desconhecido`);
      const o = {};
      for (const [k, r] of Object.entries(LAYER_FIELDS)) {
        if (!own(cam, k)) errors.push(`${q}.${k}: campo obrigatório ausente`);
        else if (k === "gains") {
          const v = cam[k];
          if (!(Array.isArray(v) && v.length === 3)) errors.push(`${q}.gains: esperada lista [R, G, B]`);
          else o[k] = v.map((c, j) => num(c, `${q}.gains[${j}]`, r, errors));
        } else o[k] = num(cam[k], `${q}.${k}`, r, errors);
      }
      if (typeof o.luma_min === "number" && typeof o.luma_max === "number" && o.luma_min > o.luma_max)
        errors.push(`${q}.luma_min: maior que luma_max`);
      list.push(o);
    });
    out.layers = list;
    out.enabled = enabledOf(op, p, errors);
    return out;
  }

  function adaptationOp(op, p, errors) {
    const out = { op: "chromatic_adaptation" };
    for (const k of keys(op)) if (!["op", "enabled", "source_white", "method"].includes(k))
      errors.push(`${p}.${k}: parâmetro desconhecido para 'chromatic_adaptation'`);
    if (!own(op, "method")) errors.push(`${p}.method: parâmetro obrigatório ausente`);
    else if (!ADAPT_METHODS.includes(op.method)) errors.push(`${p}.method: '${op.method}' não suportado (use ${ADAPT_METHODS.join(", ")})`);
    out.method = op.method;
    const v = op.source_white;
    if (!own(op, "source_white")) { errors.push(`${p}.source_white: parâmetro obrigatório ausente`); out.source_white = null; }
    else if (!(Array.isArray(v) && v.length === 2)) { errors.push(`${p}.source_white: esperada lista [x, y]`); out.source_white = null; }
    else out.source_white = v.map((c, i) => num(c, `${p}.source_white[${i}]`, WHITE_RANGE[i], errors));
    out.enabled = enabledOf(op, p, errors);
    return out;
  }

  function validate(doc) {
    if (!isObj(doc)) throw new InvalidRecipe(["$: esperado objeto JSON"]);
    const schema = doc.schema;
    if (schema === PREVIEW) throw new InvalidRecipe([`$.schema: ${PREVIEW} exige migração explícita (migratePreview0)`]);
    if (typeof schema !== "string" || !schema.startsWith("vangogh.recipe/")) throw new InvalidRecipe([`$.schema: esquema desconhecido '${schema}'`]);
    if (!SCHEMAS.includes(schema)) throw new InvalidRecipe([`$.schema: versão não suportada '${schema}'; este leitor aceita ${SCHEMAS.join(", ")}`]);
    const table = TABLES[schema];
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
          if (typeof op.op !== "string" || !own(table, op.op)) {
            const later = SCHEMAS.find(sc => own(TABLES[sc], op.op));
            errors.push(`${p}.op: operação desconhecida '${op.op}'` + (later ? ` (só existe em ${later} e posteriores)` : ""));
            return;
          }
          const spec = table[op.op];
          if (seen.has(op.op)) errors.push(`${p}.op: '${op.op}' repetida; cada operação aparece uma vez`);
          seen.add(op.op);
          if (own(CURVE_OPS, op.op)) { ops.push(curveOp(op, p, spec, errors)); return; }
          if (op.op === "secondary") { ops.push(secondaryOp(op, p, errors)); return; }
          if (op.op === "chromatic_adaptation") { ops.push(adaptationOp(op, p, errors)); return; }
          const out = { op: op.op };
          for (const k of keys(op)) if (!own(spec, k) && k !== "op" && k !== "enabled") errors.push(`${p}.${k}: parâmetro desconhecido para '${op.op}'`);
          for (const k of Object.keys(spec)) {
            if (!own(op, k)) errors.push(`${p}.${k}: parâmetro obrigatório ausente`);
            else if (VECTOR_OPS.includes(op.op)) {
              const v = op[k];
              if (!(Array.isArray(v) && v.length === 3)) { errors.push(`${p}.${k}: esperada lista [R, G, B]`); out[k] = null; }
              else out[k] = v.map((c, j) => num(c, `${p}.${k}[${j}]`, spec[k], errors));
            } else out[k] = num(op[k], `${p}.${k}`, spec[k], errors);
          }
          out.enabled = enabledOf(op, p, errors);
          ops.push(out);
        });
      }
    }
    const intensity = num("intensity" in doc ? doc.intensity : 1, "$.intensity", [0, 1], errors);
    const out = { schema, id: doc.id, name: n, revision: r,
      domain: { input: { ...DOMAIN }, output: { ...DOMAIN } }, operations: ops, intensity };
    if ("provenance" in doc) {
      const p = doc.provenance;
      if (!isObj(p)) errors.push("$.provenance: esperado objeto");
      else {
        for (const k of keys(p)) if (k !== "generator" && k !== "migrated_from") errors.push(`$.provenance.${k}: campo desconhecido`);
        if ("generator" in p && !(typeof p.generator === "string" && RE_GEN.test(p.generator)))
          errors.push("$.provenance.generator: 1 a 80 caracteres A-Z, a-z, 0-9, espaço, ponto, + ou -; sem caminhos");
        if ("migrated_from" in p && !MIGRATIONS.includes(p.migrated_from)) errors.push(`$.provenance.migrated_from: valor não reconhecido '${p.migrated_from}'`);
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
  const balance = (rgb, g) => rgb.map((c, i) => c * g[i]);
  function cdl(rgb, slope, offset, power) {
    return rgb.map((c, i) => { const x = c * slope[i] + offset[i]; return x > 0 ? x ** power[i] : x; });
  }

  // --- Curvas e secundárias (vangogh/curvas.py; interpolação portada do FilmCraft, MIT) ---
  const GAMMA = 2.4, KR = 0.2126, KB = 0.0722, KG = 1 - KR - KB;
  const SCB = 2 * (1 - KB), SCR = 2 * (1 - KR), GREY_RADIUS = 0.025, TAU = 2 * Math.PI;
  const enc = v => (v < 0 ? -1 : 1) * Math.abs(v) ** (1 / GAMMA);
  const dec = s => (s < 0 ? -1 : 1) * Math.abs(s) ** GAMMA;
  function tangents(p) {
    const m = p.length, d = [], t = new Array(m).fill(0);
    for (let i = 0; i < m - 1; i++) d.push((p[i + 1][1] - p[i][1]) / (p[i + 1][0] - p[i][0]));
    t[0] = d[0]; t[m - 1] = d[m - 2];
    for (let i = 1; i < m - 1; i++) t[i] = d[i - 1] * d[i] <= 0 ? 0 : (d[i - 1] + d[i]) / 2;
    for (let i = 0; i < m - 1; i++) {
      if (d[i] === 0) { t[i] = 0; t[i + 1] = 0; continue; }
      const a = t[i] / d[i], b = t[i + 1] / d[i], h = a * a + b * b;
      if (h > 9) { const k = 3 / h ** 0.5; t[i] = k * a * d[i]; t[i + 1] = k * b * d[i]; }
    }
    return t;
  }
  function curve(pts) {
    const p = pts.map(([x, y]) => [x, y]), t = p.length > 1 ? tangents(p) : [0];
    function inner(x) {
      if (x <= p[0][0]) return p[0][1];
      if (x >= p[p.length - 1][0]) return p[p.length - 1][1];
      let lo = 0, hi = p.length - 1;
      while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (p[mid][0] <= x) lo = mid; else hi = mid; }
      const [x0, y0] = p[lo], [x1, y1] = p[hi], h = x1 - x0, u = (x - x0) / h, u2 = u * u, u3 = u * u * u;
      return (2 * u3 - 3 * u2 + 1) * y0 + (u3 - 2 * u2 + u) * h * t[lo] + (-2 * u3 + 3 * u2) * y1 + (u3 - u2) * h * t[hi];
    }
    const f = s => s < 0 ? inner(0) + s : s > 1 ? inner(1) + (s - 1) : inner(s);
    f.inner = inner;
    return f;
  }
  function periodic(pts) {
    const sorted = pts.map(([x, y]) => [x, y]).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    if (sorted.length === 1) { const c = sorted[0][1]; return () => c; }
    const ext = [];
    for (const k of [-1, 0, 1]) for (const [x, y] of sorted) ext.push([x + k, y]);
    const c = curve(ext);
    return h => c.inner(((h % 1) + 1) % 1);
  }
  const ycbcr = v => { const y = KR * v[0] + KG * v[1] + KB * v[2]; return [y, (v[2] - y) / SCB, (v[0] - y) / SCR]; };
  const fromYcc = (y, cb, cr) => { const r = y + SCR * cr, b = y + SCB * cb; return [r, (y - KR * r - KB * b) / KG, b]; };
  const RED = ycbcr([1, 0, 0]), YEL = ycbcr([1, 1, 0]);
  const RED_ANGLE = Math.atan2(RED[2], RED[1]);
  const SENSE = (((Math.atan2(YEL[2], YEL[1]) - RED_ANGLE) % TAU) + TAU) % TAU < Math.PI ? 1 : -1;
  const hueOf = (cb, cr) => ((((SENSE * (Math.atan2(cr, cb) - RED_ANGLE)) / TAU) % 1) + 1) % 1;
  const curveCache = new WeakMap();
  function curvesOf(op, spec) {
    let c = curveCache.get(op);
    if (!c) {
      c = {};
      for (const k of Object.keys(spec)) if (own(op, k)) c[k] = k.startsWith("hue_") ? periodic(op[k]) : curve(op[k]);
      curveCache.set(op, c);
    }
    return c;
  }
  function toneCurves(rgb, c) {
    let v = rgb.map(enc);
    if (c.master) v = v.map(c.master);
    ["red", "green", "blue"].forEach((k, i) => { if (c[k]) v[i] = c[k](v[i]); });
    return v.map(dec);
  }
  function rotate(cb, cr, turns) {
    const a = SENSE * TAU * turns, ca = Math.cos(a), sa = Math.sin(a);
    return [cb * ca - cr * sa, cb * sa + cr * ca];
  }
  function hueCurves(rgb, c) {
    let [y, cb, cr] = ycbcr(rgb.map(enc));
    const radius = Math.hypot(cb, cr), h0 = radius === 0 ? 0 : hueOf(cb, cr);
    let gain = 1;
    if (c.hue_vs_sat) gain *= c.hue_vs_sat(h0);
    if (c.luma_vs_sat) gain *= c.luma_vs_sat.inner(y);
    cb *= gain; cr *= gain;
    if (c.hue_vs_hue) [cb, cr] = rotate(cb, cr, c.hue_vs_hue(h0));
    if (c.hue_vs_luma) y += c.hue_vs_luma(h0) * Math.min(1, radius / GREY_RADIUS);
    return fromYcc(y, cb, cr).map(dec);
  }
  const clamp01 = x => Math.min(1, Math.max(0, x));
  function satOf(v) { const m = Math.max(...v); return m <= 0 ? 0 : clamp01((m - Math.min(...v)) / m); }
  function key(v, L) {
    const [y, cb, cr] = ycbcr(v), soft = L.softness;
    let mh = 1;
    if (L.hue_width < 1) {
      const radius = Math.hypot(cb, cr), h = radius > 0 ? hueOf(cb, cr) : 0;
      let dh = Math.abs(h - L.hue); dh = Math.min(dh, 1 - dh);
      mh = (1 - clamp01((dh - L.hue_width / 2) / soft)) * Math.min(1, radius / GREY_RADIUS);
    }
    const ms = L.sat_min <= 0 ? 1 : clamp01((satOf(v) - L.sat_min) / soft);
    const above = L.luma_min <= 0 ? 1 : clamp01((y - L.luma_min) / soft);
    const below = L.luma_max >= 1 ? 1 : clamp01((L.luma_max - y) / soft);
    return mh * ms * Math.min(above, below);
  }
  function secondary(rgb, layers) {
    let v = rgb.map(enc);
    for (const L of layers) {
      const k = key(v, L);
      if (k === 0) continue;
      let [y, cb, cr] = ycbcr(v);
      cb *= L.sat_gain; cr *= L.sat_gain;
      if (L.hue_shift !== 0) [cb, cr] = rotate(cb, cr, L.hue_shift);
      y += L.luma_offset;
      const c = fromYcc(y, cb, cr).map((s, i) => s * L.gains[i]);
      v = v.map((a, i) => a + k * (c[i] - a));
    }
    return v.map(dec);
  }

  // Adaptação cromática: mesma aritmética de vangogh/espacos.py e vangogh/adaptacao.py.
  const D65 = [0.3127, 0.3290];
  const P709 = [[0.640, 0.330], [0.300, 0.600], [0.150, 0.060]];
  const BRADFORD = [[0.8951, 0.2664, -0.1614], [-0.7502, 1.7135, 0.0367], [0.0389, -0.0685, 1.0296]];
  const xyz1 = ([x, y]) => [x / y, 1.0, (1 - x - y) / y];
  function inv3(m) {
    const [[a, b, c], [d, e, f], [g, h, i]] = m;
    const det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g);
    return [[(e * i - f * h) / det, -(b * i - c * h) / det, (b * f - c * e) / det],
            [-(d * i - f * g) / det, (a * i - c * g) / det, -(a * f - c * d) / det],
            [(d * h - e * g) / det, -(a * h - b * g) / det, (a * e - b * d) / det]];
  }
  const mul3 = (a, b) => [0, 1, 2].map(i => [0, 1, 2].map(j => a[i][0] * b[0][j] + a[i][1] * b[1][j] + a[i][2] * b[2][j]));
  const mulv = (m, v) => [0, 1, 2].map(i => m[i][0] * v[0] + m[i][1] * v[1] + m[i][2] * v[2]);
  const RGB_XYZ = (() => {
    const cols = P709.map(xyz1);
    const p = [0, 1, 2].map(i => [0, 1, 2].map(j => cols[j][i]));
    const s = mulv(inv3(p), xyz1(D65));
    return p.map(row => row.map((v, j) => v * s[j]));
  })();
  const XYZ_RGB = inv3(RGB_XYZ);
  function adaptationMatrix(white) {
    const o = mulv(BRADFORD, xyz1(white)), d = mulv(BRADFORD, xyz1(D65));
    const scale = [0, 1, 2].map(i => d[i] / o[i]);
    const cat = mul3(inv3(BRADFORD), BRADFORD.map((row, i) => row.map(v => v * scale[i])));
    return mul3(XYZ_RGB, mul3(cat, RGB_XYZ));
  }
  const matrixCache = new Map();
  function adapt(rgb, white) {
    if (white[0] === D65[0] && white[1] === D65[1]) return rgb;
    const k = white.join();
    if (!matrixCache.has(k)) { if (matrixCache.size > 64) matrixCache.clear(); matrixCache.set(k, adaptationMatrix(white)); }
    return mulv(matrixCache.get(k), rgb);
  }
  // Temperatura e tint da interface -> branco xy (Krystek 1985 em uv CIE 1960; ver vangogh/adaptacao.py).
  const T_NEUTRAL = 6504;
  function planckUv(t) {
    return [(0.860117757 + 1.54118254e-4 * t + 1.28641212e-7 * t * t) / (1 + 8.42420235e-4 * t + 7.08145163e-7 * t * t),
            (0.317398726 + 4.22806245e-5 * t + 4.20481691e-8 * t * t) / (1 - 2.89741816e-5 * t + 1.61456053e-7 * t * t)];
  }
  function normalUv(t) {
    const h = t * 1e-4, [u1, v1] = planckUv(t - h), [u2, v2] = planckUv(t + h);
    const du = u2 - u1, dv = v2 - v1, n = Math.hypot(du, dv);
    return [dv / n, -du / n];
  }
  const uvToXy = (u, v) => { const d = 2 * u - 8 * v + 4; return [3 * u / d, 2 * v / d]; };
  const xyToUv = (x, y) => { const d = -2 * x + 12 * y + 3; return [4 * x / d, 6 * y / d]; };
  function whiteFromTemperature(t, tint = 0) {
    if (t === T_NEUTRAL && tint === 0) return D65.slice();
    const [u0, v0] = planckUv(T_NEUTRAL), [ud, vd] = xyToUv(D65[0], D65[1]);
    const [u, v] = planckUv(t), [nu, nv] = normalUv(t), duv = -tint / 1000;
    return uvToXy(u + duv * nu + (ud - u0), v + duv * nv + (vd - v0));
  }
  // Inverso (só para mostrar os controles): Newton 2D em (1/T, tint) com jacobiana numérica.
  function temperatureFromWhite(xy) {
    if (xy[0] === D65[0] && xy[1] === D65[1]) return [T_NEUTRAL, 0];
    const target = xyToUv(xy[0], xy[1]);
    let m = 1e6 / T_NEUTRAL, tint = 0;
    const f = (m, tint) => { const [x, y] = whiteFromTemperature(1e6 / m, tint); const [u, v] = xyToUv(x, y); return [u - target[0], v - target[1]]; };
    for (let it = 0; it < 30; it++) {
      const r = f(m, tint);
      if (Math.hypot(r[0], r[1]) < 1e-13) break;
      const a = f(m + 1e-3, tint), b = f(m, tint + 1e-3);
      const j = [[(a[0] - r[0]) / 1e-3, (b[0] - r[0]) / 1e-3], [(a[1] - r[1]) / 1e-3, (b[1] - r[1]) / 1e-3]];
      const det = j[0][0] * j[1][1] - j[0][1] * j[1][0];
      m -= (j[1][1] * r[0] - j[0][1] * r[1]) / det;
      tint -= (-j[1][0] * r[0] + j[0][0] * r[1]) / det;
      m = Math.min(1e6 / 1000, Math.max(1e6 / 25000, m));
    }
    return [1e6 / m, tint];
  }
  // Cromaticidade xy de uma cor RGB linear BT.709 (conta-gotas de branco).
  function whiteOf(rgb) {
    const [X, Y, Z] = mulv(RGB_XYZ, rgb), s = X + Y + Z;
    return s > 0 ? [X / s, Y / s] : D65.slice();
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
      else if (op.op === "white_balance") x = balance(x, op.gains);
      else if (op.op === "cdl") x = cdl(x, op.slope, op.offset, op.power);
      else if (op.op === "curves") x = toneCurves(x, curvesOf(op, TONE_CURVES));
      else if (op.op === "hue_curves") x = hueCurves(x, curvesOf(op, HUE_CURVES));
      else if (op.op === "secondary") x = secondary(x, op.layers);
      else if (op.op === "chromatic_adaptation") x = adapt(x, op.source_white);
      else throw new Error("operação sem implementação: " + op.op);
    }
    const k = recipe.intensity;
    if (k === 0) return rgb.slice();
    if (k === 1) return x;
    return rgb.map((a, i) => a + k * (x[i] - a));
  }

  // Operações que agem em cada canal sem olhar os outros (o painel tabela essas por canal).
  const PER_CHANNEL = ["contrast", "exposure", "white_balance", "cdl", "curves"];

  // Utilitários de cor para editores (desenho de curvas, conta-gotas e máscara da chave).
  const signal = { encode: enc, decode: dec, ycbcr, hueOf: v => { const [, cb, cr] = ycbcr(v); return Math.hypot(cb, cr) ? hueOf(cb, cr) : 0; },
    // Cor (sinal) de matiz h na escala da receita, com luma y e raio de croma r (para desenhar a faixa de matiz).
    colorAtHue: (h, y = 0.55, r = 0.18) => { const a = RED_ANGLE + SENSE * TAU * h; return fromYcc(y, r * Math.cos(a), r * Math.sin(a)); },
    curve, periodic, key, LAYER_FIELDS, HUE_CURVES, TONE_CURVES, MAX_POINTS, MAX_LAYERS };

  const adaptation = { D65, T_NEUTRAL, WHITE_RANGE, matrix: adaptationMatrix, planckUv, whiteFromTemperature, temperatureFromWhite,
    whiteOf, xyToUv, uvToXy };

  const api = { SCHEMA, SCHEMAS, PER_CHANNEL, PREVIEW, signal, adaptation, DOMAIN, InvalidRecipe, parseStrict, validate, parse, migratePreview0, serialize, apply,
    canonical, hash, sha256Hex, pyFloat };
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.VanGoghReceita = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
