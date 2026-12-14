// SPDX-License-Identifier: Apache-2.0
// Scopes do painel, sem interface: waveform (luma), parade RGB e vectorscope.
// Leem o sinal exibido (sRGB de 8 bits, como o colorista vê) e o tratam como Y'CbCr BT.709 de
// faixa completa: Y' = 0,2126 R' + 0,7152 G' + 0,0722 B'; Cb = (B' − Y') / 1,8556;
// Cr = (R' − Y') / 1,5748 (ITU-R BT.709-6, item 3). 0 % = código 0 e 100 % = código 255.
(function (root) {
  "use strict";
  const KR = 0.2126, KG = 0.7152, KB = 0.0722, DB = 1.8556, DR = 1.5748;
  const LEVELS = 256;

  function ycbcr(r, g, b) {  // r, g, b em 0..1 (sinal)
    const y = KR * r + KG * g + KB * b;
    return [y, (b - y) / DB, (r - y) / DR];
  }

  // Waveform e parade: para cada coluna da imagem (agrupada em `cols` colunas do scope),
  // quantos pixels têm cada código 0..255. Devolve { y, r, g, b }, cada um Uint32Array(cols·256),
  // índice = (255 − código) · cols + coluna (100 % em cima, pronto para desenhar). `step` pula linhas e colunas (1 = todos os pixels).
  function waveform(px, w, h, cols = 256, step = 1) {
    const out = { y: new Uint32Array(cols * LEVELS), r: new Uint32Array(cols * LEVELS),
      g: new Uint32Array(cols * LEVELS), b: new Uint32Array(cols * LEVELS) };
    const colOf = new Uint16Array(w);
    for (let x = 0; x < w; x++) colOf[x] = Math.min(cols - 1, Math.floor(x * cols / w));
    for (let yy = 0; yy < h; yy += step) {
      let o = 4 * yy * w;
      for (let x = 0; x < w; x += step, o += 4 * step) {
        const c = colOf[x], r = px[o], g = px[o + 1], b = px[o + 2];
        out.r[(255 - r) * cols + c]++; out.g[(255 - g) * cols + c]++; out.b[(255 - b) * cols + c]++;
        out.y[(255 - Math.round(KR * r + KG * g + KB * b)) * cols + c]++;
      }
    }
    return out;
  }

  // Vectorscope: densidade em (Cb, Cr). Cb para a direita, Cr para cima; |Cb|, |Cr| = 0,5 no
  // raio `0,5 · scale · size`. Devolve Uint32Array(size·size), linha 0 em cima.
  const SCALE = 0.9;
  function toPlot(cb, cr, size) {
    const k = SCALE * size;
    return [size / 2 + cb * k, size / 2 - cr * k];
  }
  function vectorscope(px, w, h, size = 256, step = 1) {
    const out = new Uint32Array(size * size);
    for (let yy = 0; yy < h; yy += step) {
      let o = 4 * yy * w;
      for (let x = 0; x < w; x += step, o += 4 * step) {
        const [, cb, cr] = ycbcr(px[o] / 255, px[o + 1] / 255, px[o + 2] / 255);
        const [u, v] = toPlot(cb, cr, size);
        // +1e-9: cinzas dão Cb e Cr de ±1e-17 (arredondamento de Y'); sem isso cairiam na célula vizinha.
        const i = Math.min(size - 1, Math.max(0, Math.floor(u + 1e-9))), j = Math.min(size - 1, Math.max(0, Math.floor(v + 1e-9)));
        out[j * size + i]++;
      }
    }
    return out;
  }

  // Alvos das barras de cor (75 % e 100 %) e linha de pele, em coordenadas do vectorscope.
  const BARS = { R: [1, 0, 0], Mg: [1, 0, 1], B: [0, 0, 1], Cy: [0, 1, 1], G: [0, 1, 0], Yl: [1, 1, 0] };
  function targets(size = 256) {
    const t = {};
    for (const [k, c] of Object.entries(BARS)) {
      const [, cb100, cr100] = ycbcr(...c), [, cb75, cr75] = ycbcr(...c.map(v => 0.75 * v));
      t[k] = { p100: toPlot(cb100, cr100, size), p75: toPlot(cb75, cr75, size) };
    }
    // Linha de pele: o eixo "I" do NTSC, a 123° de +Cb no sentido anti-horário. Tons de pele de
    // todas as etnias caem perto dela quando o balanço está certo.
    const a = 123 * Math.PI / 180;
    t.skin = [toPlot(0, 0, size), toPlot(0.5 * Math.cos(a), 0.5 * Math.sin(a), size)];
    return t;
  }

  // Contagens -> pixels RGBA. Brilho pela raiz da densidade relativa a um quarto do pico, como o
  // fósforo de um scope analógico: um pixel isolado aparece fraco, e a massa principal não
  // apaga a forma. `color` = [r, g, b] de 0 a 255.
  function paint(counts, image, color, { add = false } = {}) {
    let peak = 0;
    for (let i = 0; i < counts.length; i++) if (counts[i] > peak) peak = counts[i];
    const ref = peak ? 4 / peak : 0, d = image.data;
    for (let i = 0; i < counts.length; i++) {
      const n = counts[i];
      const o = 4 * i;
      if (!add) { d[o] = d[o + 1] = d[o + 2] = 0; d[o + 3] = 255; }
      if (!n) continue;
      const k = Math.min(1, 0.12 + 0.88 * Math.sqrt(n * ref));
      d[o] = Math.min(255, d[o] + color[0] * k); d[o + 1] = Math.min(255, d[o + 1] + color[1] * k);
      d[o + 2] = Math.min(255, d[o + 2] + color[2] * k); d[o + 3] = 255;
    }
    return image;
  }

  const api = { ycbcr, waveform, vectorscope, targets, paint, toPlot, SCALE, LEVELS };
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.VanGoghScopes = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
