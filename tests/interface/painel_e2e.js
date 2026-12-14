// SPDX-License-Identifier: Apache-2.0
// Ensaio do painel no Chromium (Playwright): imagem local, paridade de pixels com o Python,
// teclado, desfazer/refazer com restauração exata, receita com intensidade e ausência de rede.
// Uso: node tests/interface/painel_e2e.js [saida.json] [captura.png]
"use strict";
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const zlib = require("node:zlib");
const { chromium } = require("playwright");

const ROOT = path.resolve(__dirname, "..", "..");
const vec = JSON.parse(fs.readFileSync(path.join(ROOT, "vetores/pixels-srgb8.json"), "utf8"));
const [IW, IH] = [32, 24]; // 768 cores do vetor

function png(file) {
  const crcT = Array.from({ length: 256 }, (_, n) => { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; return c >>> 0; });
  const crc = b => { let c = 0xffffffff; for (const x of b) c = crcT[(c ^ x) & 255] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0; };
  const chunk = (t, d) => { const l = Buffer.alloc(4); l.writeUInt32BE(d.length); const td = Buffer.concat([Buffer.from(t), d]);
    const c = Buffer.alloc(4); c.writeUInt32BE(crc(td)); return Buffer.concat([l, td, c]); };
  const ihdr = Buffer.alloc(13); ihdr.writeUInt32BE(IW, 0); ihdr.writeUInt32BE(IH, 4); ihdr.set([8, 2, 0, 0, 0], 8);
  const rows = [];
  for (let y = 0; y < IH; y++) rows.push(Buffer.from([0, ...vec.entradas.slice(y * IW, (y + 1) * IW).flat()]));
  fs.writeFileSync(file, Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), chunk("IHDR", ihdr),
    chunk("IDAT", zlib.deflateSync(Buffer.concat(rows))), chunk("IEND", Buffer.alloc(0))]));
}

(async () => {
  const out = process.argv[2], shot = process.argv[3];
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "vg-e2e-"));
  const img = path.join(tmp, "cores.png"); png(img);
  const half = path.join(tmp, "meia.vangogh.json");
  fs.writeFileSync(half, JSON.stringify(vec.casos["meia-intensidade"].receita));
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1360, height: 900 }, deviceScaleFactor: shot ? 2 : 1 });
  const errors = [], requests = [];
  page.on("pageerror", e => errors.push(String(e)));
  page.on("console", m => { if (m.type() === "error") errors.push(m.text()); });
  page.on("request", r => requests.push(r.url()));
  await page.goto("file://" + path.join(ROOT, "dashboard/index.html"));
  const r = { checks: {} };
  const check = (name, ok, detail) => { r.checks[name] = { ok: Boolean(ok), ...(detail === undefined ? {} : { detail }) }; };
  const text = id => page.locator("#" + id).textContent();
  const rendered = () => page.evaluate(() => Number(document.body.dataset.rendered));
  const waitRender = async n0 => page.waitForFunction(n => Number(document.body.dataset.rendered) > n, n0);
  const pixels = () => page.evaluate(([w, h]) => Array.from(document.getElementById("result").getContext("2d").getImageData(0, 0, w, h).data), [IW, IH]);
  const compare = (data, nome) => { let d = 0, max = 0; vec.casos[nome].saidas.forEach((s, i) => s.forEach((v, k) => {
    const e = Math.abs(data[4 * i + k] - v); if (e) d++; max = Math.max(max, e); })); return { canais_diferentes: d, max_codigos: max }; };

  check("inicio_revisao_1", (await text("rev")).startsWith("Revisão 1 de 1"), await text("rev"));
  check("desfazer_desabilitado_no_inicio", await page.locator("#undo").isDisabled());

  let n = await rendered();
  await page.setInputFiles("#img", img); await waitRender(n);
  check("imagem_local_aberta", (await text("dims")).includes(`${IW} × ${IH}`), await text("status"));
  const p1 = compare(await pixels(), "wheat");
  check("pixels_iguais_ao_python_sol_de_trigo", p1.canais_diferentes === 0, p1);

  n = await rendered();
  await page.focus("#ev"); await page.keyboard.press("ArrowRight"); await waitRender(n);
  check("teclado_altera_exposicao", (await text("evVal")).startsWith("-0,44"), await text("evVal"));
  check("revisao_2_apos_ajuste", (await text("rev")).startsWith("Revisão 2 de 2"), await text("rev"));
  n = await rendered();
  await page.keyboard.press("Control+z"); await waitRender(n);
  const evExato = await page.evaluate(() => document.getElementById("ev").value);
  const p2 = compare(await pixels(), "wheat");
  check("ctrl_z_restaura_exatamente", p2.canais_diferentes === 0 && evExato === "-0.45" && (await text("rev")).startsWith("Revisão 1 de 2"),
        { ...p2, ev: evExato, rev: await text("rev") });
  n = await rendered();
  await page.keyboard.press("Control+y"); await waitRender(n);
  check("ctrl_y_refaz", (await text("rev")).startsWith("Revisão 2 de 2"), await text("rev"));

  n = await rendered();
  await page.setInputFiles("#file", half); await waitRender(n);
  const p3 = compare(await pixels(), "meia-intensidade");
  check("receita_com_intensidade_aberta_e_igual_ao_python", p3.canais_diferentes === 0 && (await text("intensityVal")) === "50%",
        { ...p3, status: await text("status") });
  check("abrir_receita_descarta_refazer", await page.locator("#redo").isDisabled());

  // Ordem de tabulação: todos os controles alcançáveis só pelo teclado.
  await page.evaluate(() => document.activeElement && document.activeElement.blur());
  await page.locator("body").focus();
  const order = [];
  for (let i = 0; i < 70; i++) { await page.keyboard.press("Tab"); order.push(await page.evaluate(() => document.activeElement.id || document.activeElement.tagName)); }
  const precisa = ["undo", "redo", "openImg", "open", "save", "synthetic", "split", "temp", "tint", "whitePick", "gainR", "gainB", "ev", "power", "sat",
                   "intensity", "reset", "curve", "curveReset", "addLayer"];
  // Botões desabilitados (ex.: Refazer sem ramo) ficam fora da tabulação, como devem.
  const ativos = [];
  for (const id of precisa) if (!(await page.locator("#" + id).isDisabled())) ativos.push(id);
  check("todos_os_controles_ativos_por_tab", ativos.every(id => order.includes(id)), { ativos, ordem: order.slice(0, 40) });

  const R = require(path.join(ROOT, "dashboard/receita.js"));
  const C = require(path.join(ROOT, "dashboard/cor.js"));
  const src8 = new Uint8ClampedArray(vec.entradas.length * 4);
  vec.entradas.forEach((c, i) => src8.set([...c, 255], 4 * i));
  // Pixels esperados de uma receita, calculados no Node pelo mesmo núcleo (paridade já provada com o Python).
  const esperado = rec => { const d = new Uint8ClampedArray(src8.length); C.render(src8, d, R.validate(rec)); return d; };
  const comparaCom = (data, d) => { let n = 0, max = 0; for (let i = 0; i < d.length; i++) if (i % 4 !== 3) {
    const e = Math.abs(data[i] - d[i]); if (e) n++; max = Math.max(max, e); } return { canais_diferentes: n, max_codigos: max }; };
  const receitaAtual = () => page.evaluate(() => JSON.parse(VanGoghReceita.serialize(currentRecipe())));

  // Receita v4 (curvas + secundárias): os controles a representam, então ela abre editável.
  const v4 = path.join(ROOT, "examples/v4-secundaria.json");
  n = await rendered();
  await page.setInputFiles("#file", v4); await waitRender(n);
  const p4 = compare(await pixels(), "v4-secundaria");
  check("receita_v4_igual_ao_python", p4.canais_diferentes === 0, { ...p4, status: await text("status") });
  check("receita_v4_editavel", !(await page.locator("#ev").isDisabled()) && (await page.locator("#layers fieldset").count()) === 2,
        await text("status"));
  let [dl] = await Promise.all([page.waitForEvent("download"), page.click("#save")]);
  check("download_v4_mesmo_hash_sem_edicao", R.hash(R.parse(fs.readFileSync(await dl.path(), "utf8"))) === R.hash(R.parse(fs.readFileSync(v4, "utf8"))));

  // Editor de curvas pelo teclado: Mestre, ponto do meio sobe; o resultado exato bate com o núcleo.
  await page.click("#curveTabs button[data-k=master]");
  await page.focus("#curve");
  n = await rendered();
  await page.keyboard.press("ArrowRight"); // seleciona o primeiro ponto
  await page.keyboard.press("n"); await waitRender(n);
  n = await rendered();
  await page.keyboard.press("Shift+ArrowUp"); await waitRender(n);
  const r1 = await receitaAtual();
  const pc = comparaCom(await pixels(), esperado(r1));
  check("curva_editada_pelo_teclado_exata", r1.schema === "vangogh.recipe/4" && r1.operations.find(o => o.op === "curves").master.length === 6
        && pc.canais_diferentes === 0, { ...pc, master: r1.operations.find(o => o.op === "curves").master });

  // Prévia em GPU ao arrastar: aproximação medida contra o exato; ao soltar, o exato volta.
  const gpuOk = await page.evaluate(() => Boolean(gpu));
  check("webgl2_disponivel", gpuOk, await text("gpuInfo"));
  if (gpuOk) {
    const prev0 = await page.evaluate(() => Number(document.body.dataset.previews || 0));
    await page.evaluate(() => { const e = document.getElementById("sat"); e.value = "1.3"; e.dispatchEvent(new Event("input")); });
    await page.waitForFunction(n0 => Number(document.body.dataset.previews || 0) > n0, prev0);
    const rp = await receitaAtual(), pg = comparaCom(await pixels(), esperado(rp));
    // A mesma LUT interpolada no Node (gpu.js sample): a GPU deve dar o mesmo, a menos de 1 código.
    const G = require(path.join(ROOT, "dashboard/gpu.js")), lut = G.bakeRecipe(R.validate(rp), 33), sim = new Uint8ClampedArray(src8.length);
    vec.entradas.forEach((c, i) => G.sample(lut, 33, c.map(v => v / 255)).forEach((v, k) => { sim[4 * i + k] = Math.floor(255 * v + 0.5); }));
    const pgs = comparaCom(await pixels(), sim), simx = comparaCom(sim, esperado(rp));
    check("previa_gpu_igual_a_lut_simulada", pgs.max_codigos <= 1, { gpu_vs_lut: pgs, lut_vs_exato: simx, gpu_vs_exato: pg, modo: await text("mode") });
    check("scopes_na_previa_amostrados", (await text("scopeInfo")).includes("amostra 1/4"), await text("scopeInfo"));
    n = await rendered();
    await page.evaluate(() => document.getElementById("sat").dispatchEvent(new Event("change")));
    await waitRender(n);
    const pe = comparaCom(await pixels(), esperado(await receitaAtual()));
    check("ao_soltar_volta_ao_exato", pe.canais_diferentes === 0 && (await text("mode")) === "Resultado exato", pe);
    check("scopes_no_exato_todos_os_pixels", (await text("scopeInfo")).includes("todos os pixels"), await text("scopeInfo"));
  }

  // Secundárias: ver a chave da camada 1 (máscara) e voltar.
  n = await rendered();
  await page.click('#layers fieldset >> nth=0 >> button[data-role=mask]'); await waitRender(n);
  const masc = await pixels();
  let cinza = true; for (let i = 0; i < masc.length; i += 4) if (masc[i] !== masc[i + 1] || masc[i] !== masc[i + 2]) cinza = false;
  check("ver_chave_mostra_mascara_cinza", cinza && (await text("mode")).startsWith("Chave da camada 1"), await text("mode"));
  n = await rendered();
  await page.click('#layers fieldset >> nth=0 >> button[data-role=mask]'); await waitRender(n);

  // Conta-gotas: nova camada, clique num pixel azul da imagem de teste -> matiz desse pixel.
  await page.click("#addLayer");
  const alvo = vec.entradas.findIndex(c => c[2] > 180 && c[0] < 60 && c[1] < 120);
  await page.locator("#source").scrollIntoViewIfNeeded();
  const box = await page.locator("#source").boundingBox();
  n = await rendered();
  await page.mouse.click(box.x + ((alvo % IW) + 0.5) / IW * box.width, box.y + (Math.floor(alvo / IW) + 0.5) / IH * box.height);
  await waitRender(n);
  const r2 = await receitaAtual(), st = await page.evaluate(() => state.layers[2].hue);
  const antes = { ...r2, operations: r2.operations.filter(o => o.op !== "secondary") };
  const s0 = R.apply(vec.entradas[alvo].map(v => C.decode(v / 255)), R.validate(antes)).map(R.signal.encode);
  check("conta_gotas_pega_o_matiz", Math.abs(st - R.signal.hueOf(s0)) < 1e-3 && st > 0.55 && st < 0.8, { matiz: st, pixel: vec.entradas[alvo] });

  // Receita com CDL: os controles não a representam -> visualização exata, controles travados.
  const cdl = path.join(ROOT, "examples/v2-balanco-cdl.json");
  n = await rendered();
  await page.setInputFiles("#file", cdl); await waitRender(n);
  const pcdl = compare(await pixels(), "v2-balanco-cdl");
  check("receita_cdl_visualizacao_exata", pcdl.canais_diferentes === 0 && (await page.locator("#ev").isDisabled())
        && !(await page.locator("#viewing").isHidden()) && (await page.locator("#addLayer").isDisabled()), { ...pcdl, viewing: await text("viewing") });
  [dl] = await Promise.all([page.waitForEvent("download"), page.click("#save")]);
  check("download_cdl_mesmo_hash", R.hash(R.parse(fs.readFileSync(await dl.path(), "utf8"))) === R.hash(R.parse(fs.readFileSync(cdl, "utf8"))));
  n = await rendered();
  await page.keyboard.press("Control+z"); await waitRender(n);
  check("desfazer_sai_da_visualizacao", !(await page.locator("#ev").isDisabled()) && (await page.locator("#layers fieldset").count()) === 3);
  n = await rendered();
  await page.keyboard.press("Control+y"); await waitRender(n);
  check("refazer_volta_a_cdl", await page.locator("#ev").isDisabled());
  n = await rendered();
  await page.click("#reset"); await waitRender(n);
  check("zerar_destrava", !(await page.locator("#ev").isDisabled()) && await page.locator("#viewing").isHidden());

  // Scopes: o waveform e o vectorscope do painel são os do núcleo aplicados aos pixels exibidos.
  const Sc = require(path.join(ROOT, "dashboard/scopes.js"));
  const exib = Uint8ClampedArray.from(await pixels());
  const doPainel = await page.evaluate(([w, h]) => { const px = document.getElementById("result").getContext("2d").getImageData(0, 0, w, h).data;
    const wf = VanGoghScopes.waveform(px, w, h, 64), v = VanGoghScopes.vectorscope(px, w, h, 64);
    return { y: Array.from(wf.y), r: Array.from(wf.r), v: Array.from(v) }; }, [IW, IH]);
  const wfN = Sc.waveform(exib, IW, IH, 64), vN = Sc.vectorscope(exib, IW, IH, 64);
  const cinzas = exib.reduce((n, _, i) => n + (i % 4 === 0 && exib[i] === exib[i + 1] && exib[i] === exib[i + 2] ? 1 : 0), 0);
  check("scopes_iguais_ao_nucleo", JSON.stringify(doPainel.y) === JSON.stringify(Array.from(wfN.y))
        && JSON.stringify(doPainel.v) === JSON.stringify(Array.from(vN)) && vN[32 * 64 + 32] >= cinzas,
        { centro_do_vectorscope: vN[32 * 64 + 32], pixels_cinza: cinzas });
  await page.click("#scopeTabs button[data-m=parade]");
  check("parade_alterna", (await text("scopeInfo")).startsWith("Parade R, G, B"), await text("scopeInfo"));
  await page.click("#scopeTabs button[data-m=luma]");

  // Receita v5 (adaptação cromática): abre editável, com os mesmos pixels do Python.
  const v5 = path.join(ROOT, "examples/v5-adaptacao.json");
  n = await rendered();
  await page.setInputFiles("#file", v5); await waitRender(n);
  const p5 = compare(await pixels(), "v5-adaptacao");
  check("receita_v5_igual_ao_python", p5.canais_diferentes === 0 && !(await page.locator("#temp").isDisabled())
        && (await text("tempVal")).startsWith("3200"), { ...p5, temp: await text("tempVal"), tint: await text("tintVal") });
  [dl] = await Promise.all([page.waitForEvent("download"), page.click("#save")]);
  check("download_v5_mesmo_hash_sem_edicao", R.hash(R.parse(fs.readFileSync(await dl.path(), "utf8"))) === R.hash(R.parse(fs.readFileSync(v5, "utf8"))));

  // Temperatura pelo teclado a partir do zero: receita v5 e resultado exato.
  n = await rendered(); await page.click("#reset"); await waitRender(n);
  await page.focus("#temp");
  for (let i = 0; i < 19; i++) await page.keyboard.press("ArrowLeft");
  await page.waitForTimeout(500);
  n = await rendered();
  await page.keyboard.press("ArrowLeft"); await waitRender(n);
  const rt = await receitaAtual();
  const pt = comparaCom(await pixels(), esperado(rt));
  check("temperatura_pelo_teclado_exata", rt.schema === "vangogh.recipe/5" && rt.operations[0].op === "chromatic_adaptation"
        && pt.canais_diferentes === 0, { ...pt, temp: await text("tempVal"), branco: rt.operations[0].source_white });

  // Conta-gotas de branco: o branco escolhido neutraliza a média 5×5 em volta do clique.
  n = await rendered(); await page.click("#reset"); await waitRender(n);
  const A = R.adaptation;
  const media = idx => { const x = idx % IW, y = Math.floor(idx / IW), soma = [0, 0, 0]; let k = 0;
    for (let j = Math.max(0, y - 2); j <= Math.min(IH - 1, y + 2); j++) for (let i = Math.max(0, x - 2); i <= Math.min(IW - 1, x + 2); i++) {
      const c = vec.entradas[j * IW + i]; if (!c) continue; c.forEach((v, q) => { soma[q] += C.decode(v / 255); }); k++; }
    return soma.map(v => v / k); };
  const quente = vec.entradas.findIndex((c, idx) => { if (idx < 256) return false; const w = A.whiteOf(media(idx));
    return w[0] > 0.33 && w[0] < 0.45 && w[1] > 0.33 && w[1] < 0.42; });
  await page.click("#whitePick");
  await page.locator("#source").scrollIntoViewIfNeeded();
  const boxW = await page.locator("#source").boundingBox();
  n = await rendered();
  await page.mouse.click(boxW.x + ((quente % IW) + 0.5) / IW * boxW.width, boxW.y + (Math.floor(quente / IW) + 0.5) / IH * boxW.height);
  await waitRender(n);
  const rw = await receitaAtual();
  const neutro = R.apply(media(quente), R.validate(rw));
  check("conta_gotas_de_branco_neutraliza", quente >= 0 && rw.schema === "vangogh.recipe/5" && Math.max(...neutro) - Math.min(...neutro) < 1e-9,
        { pixel: quente, branco: rw.operations[0] && rw.operations[0].source_white, saida: neutro, status: await text("status") });

  check("sem_requisicoes_de_rede", requests.every(u => u.startsWith("file://")), requests.filter(u => !u.startsWith("file://")));
  check("sem_erros_no_console", errors.length === 0, errors);
  if (shot) {
    n = await rendered(); await page.click("#synthetic"); await waitRender(n);
    await page.screenshot({ path: shot });
  }
  r.chromium = browser.version();
  r.ok = Object.values(r.checks).every(c => c.ok);
  await browser.close();
  const json = JSON.stringify(r, null, 1) + "\n";
  if (out) fs.writeFileSync(out, json); else process.stdout.write(json);
  process.exit(r.ok ? 0 : 1);
})().catch(e => { console.error(e); process.exit(2); });
