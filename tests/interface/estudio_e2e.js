// SPDX-License-Identifier: Apache-2.0
// Ensaio do estúdio local no Chromium (Playwright): o painel servido por
// `python -m vangogh estudio` lista os vídeos, abre um quadro com os mesmos pixels do PNG
// da API, encontra os planos, abre um plano, fixa a referência ao lado, exporta a LUT do
// plano para a pasta do filme, guarda uma receita por plano, reabre a receita ao trocar de
// plano, exporta as LUTs em lote, iguala a cena a um plano e um plano por ponto, grava os pacotes do Resolve e do Premiere (D.1), renderiza o filme inteiro e só
// fala com o próprio servidor.
// Uso: node tests/interface/estudio_e2e.js [saida.json] [captura.png]
"use strict";
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const zlib = require("node:zlib");
const { spawn, execFileSync } = require("node:child_process");
const { chromium } = require("playwright");

const ROOT = path.resolve(__dirname, "..", "..");
const PY = process.env.PYTHON || (process.platform === "win32" ? "python" : "python3");

function decodePng(buf) { // RGB 8 bits, filtro 0 (como vangogh.png.gravar)
  let i = 8, w, h; const idat = [];
  while (i < buf.length) {
    const n = buf.readUInt32BE(i), t = buf.toString("latin1", i + 4, i + 8), d = buf.subarray(i + 8, i + 8 + n);
    if (t === "IHDR") { w = d.readUInt32BE(0); h = d.readUInt32BE(4); }
    if (t === "IDAT") idat.push(d);
    i += 12 + n;
  }
  const raw = zlib.inflateSync(Buffer.concat(idat)), out = Buffer.alloc(w * h * 3);
  for (let y = 0; y < h; y++) raw.copy(out, y * w * 3, y * (w * 3 + 1) + 1, (y + 1) * (w * 3 + 1));
  return { w, h, rgb: out };
}

(async () => {
  const out = process.argv[2], shot = process.argv[3];
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "vg-estudio-e2e-"));
  const pasta = path.join(tmp, "filme"); fs.mkdirSync(pasta);
  execFileSync("ffmpeg", ["-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=480x270:r=24:d=1", "-f", "lavfi",
    "-i", "color=c=0x3060a0:s=480x270:r=24:d=1", "-filter_complex",
    "[0][1]concat=n=2:v=1,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv,format=yuv422p10le",
    "-c:v", "ffv1", "-level", "3", path.join(pasta, "plano.mkv")]);
  // Dois planos da mesma cena em degradê; o segundo com 60 % da luz. Nome depois de plano.mkv na lista.
  const rampa = k => "nullsrc=s=160x90:r=24:d=1,format=gbrp,geq=" + [["r", .3], ["g", .22], ["b", .15]].map(([c, v]) =>
    c + "='255*pow(" + v * k + "*(0.3+X/W)*(0.5+Y/H)\\,1/2.4)'").join(":");
  execFileSync("ffmpeg", ["-v", "error", "-y", "-f", "lavfi", "-i", rampa(1), "-f", "lavfi", "-i", rampa(.6), "-filter_complex",
    "[0][1]concat=n=2:v=1,zscale=matrixin=gbr:matrix=709:rangein=full:range=limited,format=yuv444p10le,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv",
    "-c:v", "ffv1", path.join(pasta, "z-cena.mkv")]);
  const srv = spawn(PY, ["-m", "vangogh", "estudio", "--pasta", pasta, "--porta", "0", "--sem-navegador"],
    { cwd: ROOT, env: { ...process.env, PYTHONIOENCODING: "utf-8" } });
  const url = await new Promise((ok, fail) => {
    let txt = ""; srv.stdout.on("data", d => { txt += d; const m = txt.match(/http:\/\/127\.0\.0\.1:\d+\//); if (m) ok(m[0]); });
    srv.on("exit", c => fail(new Error("servidor saiu com " + c)));
  });
  const res = { url, checks: {} };
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ viewport: { width: 1360, height: 1000 }, deviceScaleFactor: shot ? 2 : 1 });
    const errors = [], foreign = [];
    page.on("pageerror", e => errors.push(String(e)));
    page.on("console", m => { if (m.type() === "error") errors.push(m.text()); });
    page.on("request", r => { if (!r.url().startsWith(url)) foreign.push(r.url()); });
    await page.goto(url);
    await page.waitForFunction(() => /quadro 0/.test(document.getElementById("scene").textContent), null, { timeout: 60000 });
    res.checks.secao_filme_visivel = await page.isVisible("#film");
    res.checks.midias = await page.$$eval("#media option", o => o.map(x => x.value));
    const api = decodePng(Buffer.from(await (await fetch(url + "api/quadro?arquivo=plano.mkv&n=0&largura=1600&exibicao=bt1886")).arrayBuffer()));
    const canvas = await page.evaluate(() => { const c = document.getElementById("source");
      return { w: c.width, h: c.height, d: Array.from(c.getContext("2d").getImageData(0, 0, c.width, c.height).data) }; });
    let dif = 0;
    for (let i = 0, j = 0; i < api.rgb.length; i += 3, j += 4)
      for (let k = 0; k < 3; k++) dif = Math.max(dif, Math.abs(api.rgb[i + k] - canvas.d[j + k]));
    res.checks.quadro_igual_api = canvas.w === api.w && canvas.h === api.h && dif === 0;
    res.checks.exibicao_padrao_rec709 = await page.evaluate(() => VanGoghCor.transfer()) === "bt1886" &&
      /Rec\.709 BT\.1886 com códigos de 10 bits/.test(await page.textContent("#scopeInfo")) &&
      await page.evaluate(() => scopeVideo) === true;
    res.checks.dif_max_codigos = dif;
    await page.click("#findShots");
    await page.waitForFunction(() => document.querySelectorAll("#shots button").length > 0, null, { timeout: 60000 });
    res.checks.planos = await page.$$eval("#shots button", b => b.map(x => x.textContent));
    await page.click("#shots button:nth-child(2)");
    await page.waitForFunction(() => /quadro 35/.test(document.getElementById("scene").textContent), null, { timeout: 60000 });
    res.checks.plano_2_abre_quadro_do_meio = true;
    res.checks.plano_marcado = await page.textContent("#exportLut");
    await page.click("#pinRef");
    res.checks.referencia_ao_lado = await page.isVisible("#refFig") &&
      await page.$eval("#viewer", v => v.classList.contains("withRef"));
    await page.click("#exportLut");
    await page.waitForFunction(() => /LUT (gravada|recusada)/.test(document.getElementById("status").textContent), null, { timeout: 120000 });
    res.checks.lut_status = await page.textContent("#status");
    const lut = (await page.$$eval("#lutOut code", c => c.map(x => x.textContent)))[0] || "";
    res.checks.lut_arquivo = lut;
    res.checks.lut_gravada_no_plano = /^vangogh\/plano\/plano-000024-000047\/[0-9a-f]{12}\/.+\.cube$/.test(lut) &&
      fs.existsSync(path.join(pasta, lut));
    const status = () => page.textContent("#status");
    await page.selectOption("#display", "srgb");
    await page.waitForFunction(() => /exibido em sRGB/.test(document.getElementById("status").textContent), null, { timeout: 60000 });
    res.checks.troca_para_srgb = await page.evaluate(() => VanGoghCor.transfer()) === "srgb";
    await page.selectOption("#display", "bt1886");
    await page.waitForFunction(() => /exibido em Rec\.709/.test(document.getElementById("status").textContent), null, { timeout: 60000 });
    await page.click("#synthetic");
    res.checks.cena_sintetica_volta_a_srgb = await page.evaluate(() => VanGoghCor.transfer()) === "srgb";
    await page.click("#shots button:nth-child(2)");
    await page.waitForFunction(() => /exibido em Rec\.709/.test(document.getElementById("status").textContent), null, { timeout: 60000 });
    const esperar = re => page.waitForFunction(r => new RegExp(r).test(document.getElementById("status").textContent), re.source, { timeout: 60000 });
    await page.click("#saveShot"); await esperar(/guardada no plano 2/);
    await page.fill("#frameNo", "7"); await page.press("#frameNo", "Enter");
    await page.waitForFunction(() => /quadro 7$/.test(document.getElementById("scene").textContent), null, { timeout: 60000 });
    res.checks.quadro_por_teclado = true;
    res.checks.plano_1_sem_receita = /Plano 1 sem receita guardada/.test(await status());
    await page.click("#presets button:nth-child(1)");
    const lookPlano1 = await page.evaluate(() => lookName);
    await page.click("#saveShot"); await esperar(/guardada no plano 1/);
    await page.click("#shots button:nth-child(2)"); await esperar(/Receita do plano 2 reaberta: Sol de trigo/);
    await page.click("#shots button:nth-child(1)"); await esperar(/Receita do plano 1 reaberta/);
    res.checks.receita_lembrada_por_plano = (await status()).includes(lookPlano1);
    res.checks.planos_marcados = await page.$$eval("#shots button", b => b.map(x => x.textContent));
    await page.click("#exportAll"); await esperar(/LUTs (gravadas|recusadas)/);
    res.checks.luts_lote = await page.$$eval("#lutOut code", c => c.map(x => x.textContent));
    res.checks.projeto_gravado = fs.existsSync(path.join(pasta, "vangogh", "projeto.json"));
    const refs = ["0x806040", "0x304058"].map((c, i) => {
      const f = path.join(tmp, "ref" + i + ".png");
      execFileSync("ffmpeg", ["-v", "error", "-y", "-f", "lavfi", "-i", "gradients=s=320x180:c0=black:c1=" + c + ":x0=0:y0=0:x1=319:y1=179:d=1", "-frames:v", "1", f]);
      return f;
    });
    await page.setInputFiles("#cloneImgs", refs); await esperar(/Look estimado|Clonagem recusada/);
    res.checks.clonar_status = await status();
    res.checks.clonar_abre_receita_com_curvas = /Look estimado: 2 imagens de referência, 2 quadros/.test(res.checks.clonar_status) &&
      await page.evaluate(() => { const r = currentRecipe(); return r.schema === "vangogh.recipe/3" && r.operations.some(o => o.op === "curves"); });
    await page.click("#packResolve"); await esperar(/Pacote (para o Resolve gravado|recusado)/);
    const pr = await page.$$eval("#lutOut code", c => c.map(x => x.textContent));
    res.checks.pacote_resolve = pr;
    res.checks.pacote_resolve_ok = /2 planos/.test(await status()) && pr.length === 2 &&
      fs.existsSync(path.join(pasta, pr[0], "pacote.json")) && fs.existsSync(path.join(pasta, pr[0], "aplicar_no_resolve.py"));
    await page.click("#packPremiere"); await esperar(/Pacote (para o Premiere gravado|recusado)/);
    const pp = await page.$$eval("#lutOut code", c => c.map(x => x.textContent));
    res.checks.pacote_premiere_ok = pp.length === 1 && fs.existsSync(path.join(pasta, pp[0], "LEIA-ME.txt"));
    // Igualar: guarda o look no plano 1, também no 2 (à mão), e iguala; o plano à mão só muda com "refazer".
    await page.selectOption("#media", "z-cena.mkv");
    await page.waitForFunction(() => /z-cena.*quadro 0/.test(document.getElementById("scene").textContent), null, { timeout: 60000 });
    await page.click("#findShots"); await esperar(/2 planos por cortes secos/);
    await page.click("#presets button:nth-child(2)");
    await page.click("#applyRest"); await esperar(/guardada em 2 planos/);
    await page.click("#matchScene"); await esperar(/Diga de que plano a que plano/);
    await page.fill("#sceneFrom", "1"); await page.fill("#sceneTo", "2");
    await page.click("#matchScene"); await esperar(/0 planos igualados ao plano 1, 1 mantido como/);
    await page.check("#sceneRedo"); await page.click("#matchScene"); await esperar(/1 plano igualado ao plano 1/);
    res.checks.igualar_status = await status();
    res.checks.igualar_planos = await page.$$eval("#shots button", b => b.map(x => x.textContent));
    res.checks.igualar_lista = await page.textContent("#lutOut");
    await page.click("#pinRef");
    await page.click("#shots button:nth-child(2)"); await esperar(/Receita do plano 2 reaberta/);
    res.checks.igualar_ok = /✓$/.test(res.checks.igualar_planos[0]) && /≈/.test(res.checks.igualar_planos[1]) &&
      /Plano 2: \+0,[4-9]/.test(res.checks.igualar_lista) &&
      /Igualado: /.test(await page.textContent("#shotInfo")) && await page.evaluate(() => opened === null);
    // Por ponto: o plano 2 tem 60 % da luz do 1; o mesmo ponto nos dois pede 1/0,6 = +0,74 stop.
    const centro = async sel => { const b = await page.locator(sel).boundingBox(); return { x: b.width / 2, y: b.height / 2 }; };
    const ponto = async () => {
      await page.click("#matchPoint"); await esperar(/clique nela na imagem de referência/);
      await page.click("#ref", { position: await centro("#ref") }); await esperar(/Agora clique/);
      await page.click("#frame", { position: await centro("#frame") }); await esperar(/Igualado por|Ponto recusado/);
      return status();
    };
    res.checks.ponto_1 = await ponto();
    if (shot) await page.screenshot({ path: shot, fullPage: false });
    res.checks.ponto_2 = await ponto();
    res.checks.ponto_ok = /Igualado por 1 ponto: \+0,7[2-6] stop, R (1,0[01]|0,99), B (1,0[01]|0,99)/.test(res.checks.ponto_1) &&
      /Igualado por 2 pontos: \+0,7[2-6] stop/.test(res.checks.ponto_2) && await page.evaluate(() => opened === null);
    await page.click("#saveShot"); await esperar(/guardada no plano 2/);
    res.checks.ponto_guardado = /✓$/.test((await page.$$eval("#shots button", b => b.map(x => x.textContent)))[1]);
    // Filme inteiro: cancelar não deixa nada; renderizar grava um arquivo com os quadros do original.
    const filmes = path.join(pasta, "vangogh", "filmes");
    await page.selectOption("#codec", "ffv1");
    await page.click("#renderFilm"); await page.click("#stopFilm"); await esperar(/Render cancelado|Filme renderizado/);
    res.checks.render_cancelado = /cancelado/.test(await status()) && fs.readdirSync(filmes).length === 0;
    await page.click("#renderFilm"); await esperar(/Filme renderizado|Render recusado/);
    res.checks.filme_status = await status();
    res.checks.filme_arquivos = fs.readdirSync(filmes).map(n => n.replace(/-[0-9a-f]{12}-/, "-HASH-")).sort();
    res.checks.filme_ok = /Filme renderizado em .*: 48 quadros/.test(res.checks.filme_status) && res.checks.filme_arquivos.length === 2 &&
      await page.evaluate(() => document.getElementById("stopFilm").hidden && !document.getElementById("renderFilm").disabled);
    const antes = errors.length; // a recusa responde 400, e o Chromium registra isso no console
    await page.click("#renderFilm"); await esperar(/já foi renderizado com estas receitas/);
    res.checks.filme_repetido_recusado = errors.splice(antes).every(e => /status of 400/.test(e));
    if (shot) { await page.click("#shots button:nth-child(1)"); await esperar(/Receita do plano 1 reaberta/); await page.screenshot({ path: shot.replace(/\.png$/, "-filme.png") }); }
    await page.click("#refClear"); await page.click("#matchPoint"); await esperar(/Primeiro abra o plano de referência/);
    res.checks.erros_console = errors;
    res.checks.requisicoes_fora_do_servidor = foreign;
    const ok = res.checks.clonar_abre_receita_com_curvas && res.checks.secao_filme_visivel && res.checks.quadro_igual_api && res.checks.planos.length === 2 &&
      res.checks.referencia_ao_lado && res.checks.exibicao_padrao_rec709 && res.checks.troca_para_srgb &&
      res.checks.cena_sintetica_volta_a_srgb && res.checks.lut_gravada_no_plano && res.checks.plano_1_sem_receita &&
      res.checks.receita_lembrada_por_plano && res.checks.luts_lote.length === 2 && res.checks.projeto_gravado &&
      res.checks.igualar_ok && res.checks.ponto_ok && res.checks.ponto_guardado && res.checks.render_cancelado && res.checks.filme_ok && res.checks.pacote_resolve_ok && res.checks.pacote_premiere_ok &&
      !errors.length && !foreign.length;
    res.resultado = ok ? "aprovado" : "reprovado";
  } finally {
    await browser.close(); srv.kill(); fs.rmSync(tmp, { recursive: true, force: true });
  }
  const txt = JSON.stringify(res, null, 1);
  if (out) fs.writeFileSync(out, txt + "\n"); else console.log(txt);
  process.exit(res.resultado === "aprovado" ? 0 : 1);
})().catch(e => { console.error(e); process.exit(1); });
