// SPDX-License-Identifier: Apache-2.0
// Prévia em GPU (WebGL2): a receita é amostrada numa LUT 3D (sinal sRGB -> sinal sRGB, mesma
// cadeia de cor.js) e o shader interpola de forma tetraédrica, com a mesma partição do cubo do
// motor (vangogh/lut.py) e do FFmpeg. É uma aproximação para arrastar controles ao vivo; o
// resultado exato continua sendo o de cor.js, que o painel desenha ao soltar o controle.
(function (root) {
  "use strict";
  const R = typeof module === "object" && module.exports ? require("./receita.js") : root.VanGoghReceita;
  const C = typeof module === "object" && module.exports ? require("./cor.js") : root.VanGoghCor;

  // Amostra `f` (cor linear -> cor linear) nos n³ vértices de [0, 1]³ do sinal sRGB.
  // Saída em sinal sRGB limitado a [0, 1], R variando mais rápido (ordem do .cube e da textura).
  function bake(f, n) {
    const out = new Float32Array(n * n * n * 4), lin = new Float64Array(n);
    for (let i = 0; i < n; i++) lin[i] = C.decode(i / (n - 1));
    let o = 0;
    for (let b = 0; b < n; b++) for (let g = 0; g < n; g++) for (let r = 0; r < n; r++) {
      const v = f([lin[r], lin[g], lin[b]]);
      for (let k = 0; k < 3; k++) { const x = v[k]; out[o++] = C.encode(x < 0 ? 0 : x > 1 ? 1 : x); }
      out[o++] = 1;
    }
    return out;
  }
  const bakeRecipe = (recipe, n) => bake(c => R.apply(c, recipe), n);

  // A mesma interpolação do shader, em JavaScript, para medir o erro da prévia sem GPU.
  function sample(lut, n, s) {
    const p = s.map(v => Math.min(1, Math.max(0, v)) * (n - 1));
    const i0 = p.map(v => Math.min(Math.floor(v), n - 2)), f = p.map((v, k) => v - i0[k]);
    const at = (dr, dg, db) => { const o = 4 * ((i0[2] + db) * n * n + (i0[1] + dg) * n + i0[0] + dr); return [lut[o], lut[o + 1], lut[o + 2]]; };
    const [fr, fg, fb] = f;
    let a, b, w;
    if (fr > fg) {
      if (fg > fb) { a = at(1, 0, 0); b = at(1, 1, 0); w = [1 - fr, fr - fg, fg - fb, fb]; }
      else if (fr > fb) { a = at(1, 0, 0); b = at(1, 0, 1); w = [1 - fr, fr - fb, fb - fg, fg]; }
      else { a = at(0, 0, 1); b = at(1, 0, 1); w = [1 - fb, fb - fr, fr - fg, fg]; }
    } else if (fb > fg) { a = at(0, 0, 1); b = at(0, 1, 1); w = [1 - fb, fb - fg, fg - fr, fr]; }
    else if (fb > fr) { a = at(0, 1, 0); b = at(0, 1, 1); w = [1 - fg, fg - fb, fb - fr, fr]; }
    else { a = at(0, 1, 0); b = at(1, 1, 0); w = [1 - fg, fg - fr, fr - fb, fb]; }
    const c0 = at(0, 0, 0), c1 = at(1, 1, 1);
    return [0, 1, 2].map(k => w[0] * c0[k] + w[1] * a[k] + w[2] * b[k] + w[3] * c1[k]);
  }

  const VS = `#version 300 es
in vec2 p; out vec2 uv;
void main(){ uv = vec2(p.x * .5 + .5, .5 - p.y * .5); gl_Position = vec4(p, 0., 1.); }`;
  const FS = `#version 300 es
precision highp float; precision highp sampler3D;
uniform sampler2D img; uniform sampler3D lut; uniform float n;
in vec2 uv; out vec4 color;
vec3 at(ivec3 i){ return texelFetch(lut, i, 0).rgb; }
void main(){
  vec3 s = texture(img, uv).rgb;
  vec3 p = clamp(s, 0., 1.) * (n - 1.);
  ivec3 i0 = min(ivec3(floor(p)), ivec3(int(n) - 2));
  vec3 f = p - vec3(i0);
  vec3 a, b; vec4 w;
  if (f.r > f.g) {
    if (f.g > f.b) { a = at(i0 + ivec3(1,0,0)); b = at(i0 + ivec3(1,1,0)); w = vec4(1.-f.r, f.r-f.g, f.g-f.b, f.b); }
    else if (f.r > f.b) { a = at(i0 + ivec3(1,0,0)); b = at(i0 + ivec3(1,0,1)); w = vec4(1.-f.r, f.r-f.b, f.b-f.g, f.g); }
    else { a = at(i0 + ivec3(0,0,1)); b = at(i0 + ivec3(1,0,1)); w = vec4(1.-f.b, f.b-f.r, f.r-f.g, f.g); }
  } else if (f.b > f.g) { a = at(i0 + ivec3(0,0,1)); b = at(i0 + ivec3(0,1,1)); w = vec4(1.-f.b, f.b-f.g, f.g-f.r, f.r); }
  else if (f.b > f.r) { a = at(i0 + ivec3(0,1,0)); b = at(i0 + ivec3(0,1,1)); w = vec4(1.-f.g, f.g-f.b, f.b-f.r, f.r); }
  else { a = at(i0 + ivec3(0,1,0)); b = at(i0 + ivec3(1,1,0)); w = vec4(1.-f.g, f.g-f.r, f.r-f.b, f.b); }
  color = vec4(w.x * at(i0) + w.y * a + w.z * b + w.w * at(i0 + ivec3(1)), 1.);
}`;

  class Renderer {
    // `canvas`: canvas próprio da GPU (o painel copia para o canvas visível com drawImage).
    constructor(canvas) {
      const gl = canvas.getContext("webgl2", { preserveDrawingBuffer: true, antialias: false, premultipliedAlpha: false });
      if (!gl) throw new Error("WebGL2 indisponível");
      this.gl = gl; this.canvas = canvas;
      const sh = (t, src) => { const s = gl.createShader(t); gl.shaderSource(s, src); gl.compileShader(s);
        if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s)); return s; };
      const prog = gl.createProgram();
      gl.attachShader(prog, sh(gl.VERTEX_SHADER, VS)); gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, FS));
      gl.linkProgram(prog);
      if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(prog));
      gl.useProgram(prog);
      this.prog = prog;
      const buf = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, buf);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
      const loc = gl.getAttribLocation(prog, "p");
      gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
      this.imgTex = gl.createTexture(); this.lutTex = gl.createTexture();
      gl.uniform1i(gl.getUniformLocation(prog, "img"), 0);
      gl.uniform1i(gl.getUniformLocation(prog, "lut"), 1);
      this.nLoc = gl.getUniformLocation(prog, "n");
    }
    setSource(rgba8, w, h) {
      const gl = this.gl;
      this.canvas.width = w; this.canvas.height = h; this.w = w; this.h = h;
      gl.viewport(0, 0, w, h);
      gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, this.imgTex);
      gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(rgba8.buffer, rgba8.byteOffset, rgba8.length));
      for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.NEAREST], [gl.TEXTURE_MAG_FILTER, gl.NEAREST],
        [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
    }
    setLut(data, n) {
      const gl = this.gl;
      gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_3D, this.lutTex);
      gl.texImage3D(gl.TEXTURE_3D, 0, gl.RGBA32F, n, n, n, 0, gl.RGBA, gl.FLOAT, data);
      for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.NEAREST], [gl.TEXTURE_MAG_FILTER, gl.NEAREST]]) gl.texParameteri(gl.TEXTURE_3D, k, v);
      gl.uniform1f(this.nLoc, n);
    }
    draw() { this.gl.drawArrays(this.gl.TRIANGLE_STRIP, 0, 4); }
    // Pixels RGBA8 do resultado, na ordem de linhas da imagem (para histograma e testes).
    read() {
      const gl = this.gl, { w, h } = this, px = new Uint8Array(w * h * 4);
      gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, px);
      return px;  // o quad desenha a linha 0 da imagem no topo; readPixels lê de baixo para cima
    }
  }

  const api = { bake, bakeRecipe, sample, Renderer };
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.VanGoghGPU = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
