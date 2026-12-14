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
  for (let i = 0; i < 25; i++) { await page.keyboard.press("Tab"); order.push(await page.evaluate(() => document.activeElement.id || document.activeElement.tagName)); }
  const precisa = ["undo", "redo", "openImg", "open", "save", "synthetic", "split", "ev", "power", "sat", "intensity", "reset"];
  // Botões desabilitados (ex.: Refazer sem ramo) ficam fora da tabulação, como devem.
  const ativos = [];
  for (const id of precisa) if (!(await page.locator("#" + id).isDisabled())) ativos.push(id);
  check("todos_os_controles_ativos_por_tab", ativos.every(id => order.includes(id)), { ativos, ordem: order.slice(0, 16) });

  // Receita v4 (curvas + secundárias): visualização exata, controles travados, download sem perda.
  const v4 = path.join(ROOT, "examples/v4-secundaria.json");
  n = await rendered();
  await page.setInputFiles("#file", v4); await waitRender(n);
  const p4 = compare(await pixels(), "v4-secundaria");
  check("receita_v4_igual_ao_python", p4.canais_diferentes === 0, { ...p4, status: await text("status") });
  check("receita_v4_trava_controles", (await page.locator("#ev").isDisabled()) && !(await page.locator("#viewing").isHidden()),
        await text("viewing"));
  const [dl] = await Promise.all([page.waitForEvent("download"), page.click("#save")]);
  const baixada = fs.readFileSync(await dl.path(), "utf8");
  const R = require(path.join(ROOT, "dashboard/receita.js"));
  check("download_v4_mesmo_hash", R.hash(R.parse(baixada)) === R.hash(R.parse(fs.readFileSync(v4, "utf8"))));
  n = await rendered();
  await page.keyboard.press("Control+z"); await waitRender(n);
  check("desfazer_sai_da_visualizacao", !(await page.locator("#ev").isDisabled()) && (await text("intensityVal")) === "50%");
  n = await rendered();
  await page.keyboard.press("Control+y"); await waitRender(n);
  check("refazer_volta_a_v4", await page.locator("#ev").isDisabled());
  n = await rendered();
  await page.click("#reset"); await waitRender(n);
  check("zerar_destrava", !(await page.locator("#ev").isDisabled()) && await page.locator("#viewing").isHidden());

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
