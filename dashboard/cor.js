// SPDX-License-Identifier: Apache-2.0
// Renderização da prévia: sinal de 8 bits (sRGB ou BT.1886) -> RGB linear BT.709 -> receita (v1 a v5) -> sinal de 8 bits.
// Mesma cadeia de vangogh.espacos + vangogh.receita, conferida pixel a pixel por
// vetores/pixels-srgb8.json e vetores/pixels-bt1886-8.json. Sem dependências; roda no navegador e no Node.
(function (root) {
  "use strict";
  const R = typeof module === "object" && module.exports ? require("./receita.js") : root.VanGoghReceita;
  const W = [0.2126, 0.7152, 0.0722];

  // Transferência da imagem exibida: "srgb" (imagens, cena sintética) ou "bt1886" (quadros de
  // vídeo Rec.709 no estúdio: potência 2,4, como vangogh.transferencia). Os scopes leem o sinal
  // exibido, então em "bt1886" medem códigos Rec.709 de faixa completa.
  const CURVES = {
    srgb: {
      decode: s => { const a = Math.abs(s);
        return Math.sign(s) * (a <= 0.04045 ? a / 12.92 : ((a + 0.055) / 1.055) ** 2.4); },
      encode: v => { const a = Math.abs(v);
        return Math.sign(v) * (a <= 0.0031308 ? 12.92 * a : 1.055 * a ** (1 / 2.4) - 0.055); },
    },
    bt1886: {
      decode: s => Math.sign(s) * Math.abs(s) ** 2.4,
      encode: v => Math.sign(v) * Math.abs(v) ** (1 / 2.4),
    },
  };
  let curve = "srgb", cur = CURVES.srgb, LIN = null;
  const decode = s => cur.decode(s);
  const encode = v => cur.encode(v);
  function setTransfer(name) {
    if (!CURVES[name]) throw new Error("transferência desconhecida: " + name);
    curve = name; cur = CURVES[name];
    LIN = Float64Array.from({ length: 256 }, (_, i) => cur.decode(i / 255));
  }
  setTransfer("srgb");
  const transfer = () => curve;
  // Saída: limita a [0, 1] na luz linear e arredonda floor(255·v + 0,5), como o gerador Python.
  const to8 = v => Math.floor(255 * encode(v < 0 ? 0 : v > 1 ? 1 : v) + 0.5);

  // Caminho rápido quando a receita é "operações por canal, depois no máximo uma saturação":
  // uma tabela de 256 entradas por canal (balanço, CDL e curvas por canal diferem entre R, G e B).
  // Curvas de matiz e secundárias misturam canais: aí a receita é aplicada por pixel.
  function plan(recipe) {
    const ops = recipe.operations.filter(o => o.enabled);
    const satAt = ops.findIndex(o => o.op === "saturation");
    if (satAt !== -1 && satAt !== ops.length - 1) return null;
    const head = satAt === -1 ? ops : ops.slice(0, -1);
    if (!head.every(o => R.PER_CHANNEL.includes(o.op))) return null;
    const perChannel = { ...recipe, intensity: 1, operations: head };
    const t = [new Float64Array(256), new Float64Array(256), new Float64Array(256)];
    LIN.forEach((c, i) => { const v = R.apply([c, c, c], perChannel); t[0][i] = v[0]; t[1][i] = v[1]; t[2][i] = v[2]; });
    return { table: t, sat: satAt === -1 ? null : ops[satAt].amount, k: recipe.intensity };
  }

  function render(src, dst, recipe, opts = {}) {
    // opts.fn: função cor linear -> cor linear no lugar da receita (ex.: máscara da chave).
    const p = opts.generic || opts.fn ? null : plan(recipe);
    const hist = [new Uint32Array(256), new Uint32Array(256), new Uint32Array(256)];
    let outside = 0;
    const out = [0, 0, 0];
    for (let i = 0; i < src.length; i += 4) {
      const a0 = LIN[src[i]], a1 = LIN[src[i + 1]], a2 = LIN[src[i + 2]];
      if (p) {
        let x0 = p.table[0][src[i]], x1 = p.table[1][src[i + 1]], x2 = p.table[2][src[i + 2]];
        if (p.sat !== null) {
          const y = W[0] * x0 + W[1] * x1 + W[2] * x2;
          x0 = y + p.sat * (x0 - y); x1 = y + p.sat * (x1 - y); x2 = y + p.sat * (x2 - y);
        }
        if (p.k === 0) { x0 = a0; x1 = a1; x2 = a2; }
        else if (p.k !== 1) { x0 = a0 + p.k * (x0 - a0); x1 = a1 + p.k * (x1 - a1); x2 = a2 + p.k * (x2 - a2); }
        out[0] = x0; out[1] = x1; out[2] = x2;
      } else {
        const x = opts.fn ? opts.fn([a0, a1, a2]) : R.apply([a0, a1, a2], recipe);
        out[0] = x[0]; out[1] = x[1]; out[2] = x[2];
      }
      let fora = false;
      for (let k = 0; k < 3; k++) {
        if (out[k] < -1e-10 || out[k] > 1 + 1e-10) fora = true;
        const c = to8(out[k]);
        dst[i + k] = c; hist[k][c]++;
      }
      dst[i + 3] = 255;
      if (fora) outside++;
    }
    return { outside, hist, fast: Boolean(p) };
  }

  const api = { decode, encode, to8, plan, render, setTransfer, transfer, TRANSFERS: Object.keys(CURVES) };
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.VanGoghCor = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
