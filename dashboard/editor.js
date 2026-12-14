// SPDX-License-Identifier: Apache-2.0
// Modelo do painel, sem interface: estado completo dos controles <-> receita.
// O painel edita, nesta ordem fixa: adaptação cromática (temperatura e tint) -> balanço de branco -> contraste -> exposição -> saturação ->
// curvas -> curvas de matiz -> secundárias. A receita gravada usa o menor esquema que a
// representa (v1 quando só há os três ajustes globais), para continuar legível pelos leitores antigos.
(function (root) {
  "use strict";
  const R = typeof module === "object" && module.exports ? require("./receita.js") : root.VanGoghReceita;
  const ORDER = ["chromatic_adaptation", "white_balance", "contrast", "exposure", "saturation", "curves", "hue_curves", "secondary"];
  const RANGES = { ev: [-2, 2], power: [0.5, 1.5], sat: [0, 2], intensity: [0, 1], gain: [0.5, 2],
    temperature: [2000, 15000], tint: [-30, 30] };
  const TONE = ["master", "red", "green", "blue"];
  const HUE = ["hue_vs_hue", "hue_vs_sat", "hue_vs_luma", "luma_vs_sat"];
  const NEUTRAL_Y = { hue_vs_hue: 0, hue_vs_sat: 1, hue_vs_luma: 0, luma_vs_sat: 1 };
  // Faixa de y que o editor mostra (a receita aceita mais; valores de fora são preservados).
  const HUE_VIEW = { hue_vs_hue: [-0.25, 0.25], hue_vs_sat: [0, 2], hue_vs_luma: [-0.25, 0.25], luma_vs_sat: [0, 2] };
  const MIN_GAP = 0.01;
  const DOMAIN = { input: { ...R.DOMAIN }, output: { ...R.DOMAIN } };

  const identity = () => [[0, 0], [1, 1]];
  const copy = v => JSON.parse(JSON.stringify(v));

  function newLayer(hue = 0) {
    return { hue, hue_width: 0.12, sat_min: 0.1, luma_min: 0, luma_max: 1, softness: 0.05,
      hue_shift: 0, sat_gain: 1, luma_offset: 0, gains: [1, 1, 1] };
  }

  function emptyState() {
    // white: branco da cena em xy (null = D65, sem adaptação). Temperatura e tint só o exibem.
    return { white: null, gains: [1, 1, 1], power: 1, ev: 0, sat: 1, intensity: 1,
      curves: Object.fromEntries(TONE.map(k => [k, identity()])),
      hue: Object.fromEntries(HUE.map(k => [k, []])), layers: [] };
  }

  const isIdentity = pts => pts.every(([x, y]) => x === y);
  const isNeutral = (k, pts) => pts.every(([, y]) => y === NEUTRAL_Y[k]);
  const slug = text => (text.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase()
    .replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 64) || "painel");

  function toRecipe(state, name = "Ajuste do painel") {
    const ops = [];
    let level = 1;
    const w = state.white;
    if (w && !(w[0] === R.adaptation.D65[0] && w[1] === R.adaptation.D65[1])) {
      ops.push({ op: "chromatic_adaptation", method: "bradford", source_white: w.slice() }); level = 5;
    }
    if (state.gains.some(g => g !== 1)) { ops.push({ op: "white_balance", gains: state.gains.slice() }); level = Math.max(level, 2); }
    ops.push({ op: "contrast", power: state.power, pivot: 0.18 }, { op: "exposure", ev: state.ev },
             { op: "saturation", amount: state.sat });
    const curves = {};
    for (const k of TONE) if (!isIdentity(state.curves[k])) curves[k] = copy(state.curves[k]);
    if (Object.keys(curves).length) { ops.push({ op: "curves", ...curves }); level = Math.max(level, 3); }
    const hue = {};
    for (const k of HUE) if (state.hue[k].length && !isNeutral(k, state.hue[k])) hue[k] = copy(state.hue[k]);
    if (Object.keys(hue).length) { ops.push({ op: "hue_curves", ...hue }); level = Math.max(level, 3); }
    // Camadas sem correção também ficam: guardam a chave que o colorista montou (desfazer e salvar não a perdem).
    if (state.layers.length) { ops.push({ op: "secondary", layers: state.layers.map(L => copy(L)) }); level = Math.max(level, 4); }
    return R.validate({ schema: R.SCHEMAS[level - 1], id: slug(name), name, revision: 1, domain: copy(DOMAIN),
      operations: ops, intensity: state.intensity, provenance: { generator: "vangogh painel" } });
  }

  // Receita -> estado. Devolve problemas quando os controles não a representam sem perda
  // (o painel então mostra a receita em visualização exata, sem editar).
  function fromRecipe(rec) {
    const st = emptyState(), problems = [];
    st.intensity = rec.intensity;
    const used = rec.operations.map(o => o.op);
    const inOrder = ORDER.filter(o => used.includes(o));
    if (used.join() !== inOrder.join()) problems.push("ordem " + used.join(" → ") + " difere da ordem do painel");
    for (const op of rec.operations) {
      if (!op.enabled) { problems.push(op.op + " desligada"); continue; }
      switch (op.op) {
        case "chromatic_adaptation": st.white = op.source_white.slice(); break;
        case "white_balance": st.gains = op.gains.slice(); break;
        case "contrast": if (op.pivot !== 0.18) problems.push("pivô " + op.pivot); st.power = op.power; break;
        case "exposure": st.ev = op.ev; break;
        case "saturation": st.sat = op.amount; break;
        case "curves": for (const k of TONE) if (op[k]) {
          st.curves[k] = copy(op[k]);
          const p = op[k];
          if (p[0][0] !== 0 || p[p.length - 1][0] !== 1) problems.push(`curva ${k} sem pontos em 0 e 1`);
        } break;
        case "hue_curves": for (const k of HUE) if (op[k]) st.hue[k] = copy(op[k]); break;
        case "secondary": st.layers = copy(op.layers); break;
        default: problems.push(op.op + " não tem controle no painel");
      }
    }
    for (const k of ["ev", "power", "sat"]) {
      const [lo, hi] = RANGES[k];
      if (st[k] < lo || st[k] > hi) problems.push(`${k} = ${st[k]} fora de [${lo}, ${hi}]`);
    }
    st.gains.forEach((g, i) => { if (g < RANGES.gain[0] || g > RANGES.gain[1]) problems.push(`ganho ${"RGB"[i]} = ${g} fora de [0.5, 2]`); });
    return { state: st, problems };
  }

  // --- Edição de pontos (x estritamente crescente, no máximo 16 pontos) ---
  const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
  const round = v => Math.round(v * 1e4) / 1e4;  // receitas legíveis; 1e-4 do sinal = 0,09 código de 10 bits

  // Curva de tom: pontas fixas em x = 0 e x = 1. Devolve o índice do ponto novo ou -1.
  function addPoint(pts, x, y, { yRange = [0, 1.1], periodic = false } = {}) {
    if (pts.length >= R.signal.MAX_POINTS) return -1;
    x = round(clamp(x, 0, periodic ? 0.9999 : 1)); y = round(clamp(y, ...yRange));
    if (pts.some(p => Math.abs(p[0] - x) < MIN_GAP)) return -1;
    let i = pts.findIndex(p => p[0] > x);
    if (i === -1) i = pts.length;
    pts.splice(i, 0, [x, y]);
    return i;
  }

  function movePoint(pts, i, x, y, { yRange = [0, 1.1], periodic = false, fixedEnds = true } = {}) {
    const last = pts.length - 1;
    let lo = i > 0 ? pts[i - 1][0] + MIN_GAP : 0, hi = i < last ? pts[i + 1][0] - MIN_GAP : (periodic ? 0.9999 : 1);
    if (fixedEnds && !periodic && (i === 0 || i === last)) lo = hi = pts[i][0];
    pts[i] = [round(clamp(x, lo, hi)), round(clamp(y, ...yRange))];
  }

  function removePoint(pts, i, { fixedEnds = true, periodic = false } = {}) {
    if (fixedEnds && !periodic && (i === 0 || i === pts.length - 1)) return false;
    pts.splice(i, 1);
    return true;
  }

  // Ponto mais próximo de (x, y) dentro de `raio` (unidades normalizadas do editor).
  function nearest(pts, x, y, toView, raio = 0.04) {
    let best = -1, d = raio;
    pts.forEach((p, i) => { const [px, py] = toView(p); const e = Math.hypot(px - x, py - y); if (e <= d) { d = e; best = i; } });
    return best;
  }

  // Temperatura e tint mostrados para o branco do estado; branco do estado para temperatura e tint.
  const temperatureOf = state => state.white ? R.adaptation.temperatureFromWhite(state.white) : [R.adaptation.T_NEUTRAL, 0];
  function setTemperature(state, t, tint) {
    const w = R.adaptation.whiteFromTemperature(t, tint);
    state.white = (w[0] === R.adaptation.D65[0] && w[1] === R.adaptation.D65[1]) ? null : w;
  }
  // Conta-gotas de branco: o pixel (RGB linear antes de qualquer ajuste) passa a ser o branco da cena.
  // Devolve false se a cor está longe demais de um branco (fora da faixa da receita).
  function setWhiteFromPixel(state, rgb) {
    const w = R.adaptation.whiteOf(rgb), [[x0, x1], [y0, y1]] = R.adaptation.WHITE_RANGE;
    if (!(w[0] >= x0 && w[0] <= x1 && w[1] >= y0 && w[1] <= y1)) return false;
    state.white = w;
    return true;
  }

  const api = { ORDER, temperatureOf, setTemperature, setWhiteFromPixel, RANGES, TONE, HUE, HUE_VIEW, NEUTRAL_Y, emptyState, newLayer, toRecipe, fromRecipe,
    addPoint, movePoint, removePoint, nearest, isIdentity, slug };
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.VanGoghEditor = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
