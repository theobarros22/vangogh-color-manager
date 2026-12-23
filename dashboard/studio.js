// SPDX-License-Identifier: Apache-2.0
"use strict";
const el = id => document.getElementById(id);
const Rc = window.VanGoghReceita;
let [W, H] = [960, 540];
const src = el("source").getContext("2d");
const dst = el("result").getContext("2d");
let seed = 101;
function rand() {
  seed = (1664525 * seed + 1013904223) >>> 0;
  return seed / 4294967296;
}
function dab(x, y, w, h, color, angle=0) {
  src.fillStyle = color;
  src.beginPath();
  src.ellipse(x, y, w, h, angle, 0, Math.PI*2);
  src.fill();
}
function landscape() {
  const sky = src.createLinearGradient(0, 0, 0, 335);
  ["#395e79","#91b7c3","#f6d08c","#f28254"].forEach((c,i)=>sky.addColorStop(i/3,c));
  src.fillStyle=sky;
  src.fillRect(0,0,W,H);
  for(let i=0;i<4600;i++){
    const x=rand()*W, y=rand()*310;
    dab(x,y+12*Math.sin(x/92),rand()*22,rand()*2,"#ffe8bc1c",0.12*Math.cos(x/92));
  }
  dab(655,187,78,78,"#ffdf8544");
  dab(655,187,60,60,"#ffe59c66");
  dab(655,187,50,50,"#fff3bd");
  for(let i=0;i<6;i++){
    const x=100+rand()*780, y=90+rand()*150;
    for(let j=0;j<36;j++)dab(x+rand()*185-95,y+rand()*10,rand()*46,1+rand()*3,"#ffda9b42",-.045);
  }
  for(const [idx,color] of ["#967987","#675d75","#344859","#364c40","#b08441","#d19837"].entries()){
    for(let x=0;x<W;x++){
      const h=254+idx*30+Math.cos(x/136+idx)*25+Math.sin(x/53+idx)*10+rand()*3;
      src.fillStyle=color;
      src.fillRect(x,h,1,H-h);
    }
  }
  for(let i=0;i<22;i++){
    const x=420+rand()*225,y=305+rand()*32,w=8+rand()*24;
    src.fillStyle=rand()>.5?"#ecd19b":"#dea46a";
    src.fillRect(x,y,w,17);
    src.fillStyle="#874532";
    src.beginPath();src.moveTo(x-3,y);src.lineTo(x+w/2,y-9);
    src.lineTo(x+w+3,y);src.fill();
    src.fillStyle="#3d3740";src.fillRect(x+w/2,y+6,4,10);
  }
  for(let i=0;i<29000;i++){
    const x=rand()*W,y=354+rand()*193;
    if(y<380+16*Math.sin(x/87))continue;
    const colors=["#433e2f","#b76328","#ebac36","#ffda55","#845923","#ffce67"];
    const col=colors[Math.floor(rand()*colors.length)];
    dab(x,y,1+rand()*5,0.6+rand()*1.8,col,-.45+.3*Math.sin(x/58));
  }
  for(const [x,y,h] of [[105,404,210],[190,425,340],[258,409,197],[797,356,100],[837,367,145],[875,353,88]]){
    dab(x,y-h/2,h*.09,h/2,"#162d31");
    for(let i=0;i<2200;i++){
      const u=rand(), offset=(rand()-.5)*h*.23*Math.sin(u*3.14)**.65;
      dab(x+offset+6*Math.sin(u*7),y-u*h,1.9,rand()*10,
          offset>h*.05?"#5c6838":rand()>.5?"#293d30":"#172e30",offset*.016);
    }
  }
}
landscape();
// ---------------------------------------------------------------------------------------
// Estado: o modelo completo do painel (editor.js). `opened` guarda uma receita que os
// controles não representam: ela é desenhada exatamente e os controles ficam travados.
const Ed = window.VanGoghEditor, G = window.VanGoghGPU, S = Rc.signal;
let input=src.getImageData(0,0,W,H).data;
let frame=dst.createImageData(W,H);
const synthetic={data:input,w:W,h:H};
let state=Ed.emptyState();
let lookName="Ajuste do painel";
let opened=null;
// Receita aberta (arquivo ou histórico) que os controles representam: enquanto nada for editado,
// ela é a receita corrente, com os mesmos bytes canônicos; a primeira edição a substitui.
let pristine=null;
function touched(){ pristine=null; }
const keys=["ev","power","sat","intensity"];
const RANGES={ev:[-2,2],power:[.5,1.5],sat:[0,2],intensity:[0,1]};
const looks=[["Neutro",0,1,1,1],["Sol de trigo",-.45,1.12,.97,1],["Bruma",.31,.8,.64,1],["Prata",-.2,1.21,0,1]];
const NOMES_OP={chromatic_adaptation:"adaptação cromática",contrast:"contraste",exposure:"exposição",saturation:"saturação",white_balance:"balanço de branco",
  cdl:"ASC CDL",curves:"curvas",hue_curves:"curvas de matiz",secondary:"secundárias"};
function currentRecipe(){ return opened||pristine||Ed.toRecipe(state,lookName); }
// Função de pixel do que está na tela: a receita ou, com "Ver chave", a máscara da camada.
let maskLayer=-1;
function pixelFn(){
  const rec=currentRecipe();
  if(opened||maskLayer<0||maskLayer>=state.layers.length)return null;
  const before={...rec,intensity:1,operations:rec.operations.filter(o=>o.op!=="secondary")};
  const layer=state.layers[maskLayer], prev=state.layers.slice(0,maskLayer).filter(L=>!(L.hue_shift===0&&L.sat_gain===1&&L.luma_offset===0&&L.gains.every(g=>g===1)));
  const withPrev=prev.length?{...before,schema:"vangogh.recipe/4",operations:[...before.operations,{op:"secondary",layers:prev,enabled:true}]}:before;
  return c=>{const s=Rc.apply(c,withPrev).map(S.encode);const k=S.key(s,layer);const d=VanGoghCor.decode(k);return [d,d,d];};
}

// --- GPU: prévia ao vivo enquanto um controle é arrastado ---------------------------------
let gpu=null;
try{ gpu=new G.Renderer(document.createElement("canvas")); gpu.setSource(input,W,H); }
catch(err){ gpu=null; }
const LUT_N=33;
function drawStats(hist,outside,ms,mode){
  const chart=el("hist").getContext("2d");
  chart.clearRect(0,0,512,175);
  chart.globalCompositeOperation="screen";
  const peak=Math.log1p(Math.max(...hist.flatMap(a=>Array.from(a))));
  hist.forEach((bins,k)=>{
    chart.fillStyle=["#f3535bba","#42d084ba","#568dffba"][k];
    bins.forEach((n,i)=>chart.fillRect(2*i,175,2,-165*Math.log1p(n)/peak));
  });
  el("clip").textContent=(outside===null?"Fora da faixa: calculado no resultado exato":
    (100*outside/(W*H)).toFixed(2).replace(".",",")+"% dos pixels fora da faixa antes do recorte")+" · "+
    Math.round(ms)+" ms para "+W+" × "+H+".";
  el("mode").textContent=mode;
}
// --- Scopes (scopes.js): leem o que está na tela ------------------------------------------
const Sc=window.VanGoghScopes;
let scopeMode="luma";
// Em exibição Rec.709 (estúdio), a escala do waveform traz também os códigos de 10 bits da faixa
// limitada que o arquivo final terá (0 % = 64, 100 % = 940), que é como o colorista os lê.
let scopeVideo=false;
const WAVE=[512,256], VEC=256, PARADE_COLS=168, PARADE_GAP=4;
function graticuleWave(g){
  g.strokeStyle="rgba(255,255,255,.16)"; g.fillStyle="rgba(255,255,255,.45)"; g.font="10px system-ui"; g.lineWidth=1;
  for(const p of [0,25,50,75,100]){ const y=Math.round((255-p*2.55))+.5; g.beginPath(); g.moveTo(0,y); g.lineTo(WAVE[0],y); g.stroke(); g.fillText(p+"%"+(scopeVideo?" · "+Math.round(64+8.76*p):""),3,Math.min(250,Math.max(10,y-2))); }
}
function graticuleVector(g){
  const t=Sc.targets(VEC), c=VEC/2;
  g.strokeStyle="rgba(255,255,255,.16)"; g.lineWidth=1;
  g.beginPath(); g.arc(c,c,.5*Sc.SCALE*VEC,0,2*Math.PI); g.stroke();
  g.beginPath(); g.moveTo(c,4); g.lineTo(c,VEC-4); g.moveTo(4,c); g.lineTo(VEC-4,c); g.stroke();
  g.strokeStyle="rgba(240,190,140,.55)"; g.beginPath(); g.moveTo(...t.skin[0]); g.lineTo(...t.skin[1]); g.stroke();
  g.font="10px system-ui"; g.fillStyle="rgba(255,255,255,.6)";
  for(const [k,v] of Object.entries(t)){ if(k==="skin")continue;
    g.strokeStyle="rgba(255,255,255,.5)"; g.strokeRect(v.p75[0]-4,v.p75[1]-4,8,8);
    g.strokeStyle="rgba(255,255,255,.2)"; g.strokeRect(v.p100[0]-3,v.p100[1]-3,6,6);
    const dx=c-v.p100[0], dy=c-v.p100[1], n=Math.hypot(dx,dy);
    g.fillText(k,v.p100[0]+dx/n*16-5,v.p100[1]+dy/n*16+4); }
}
// px: RGBA de 8 bits do resultado; fast: amostra 1 de cada 2 linhas e colunas (prévia ao vivo).
function drawScopes(px,fast){
  const t0=performance.now(), step=fast?2:1;
  const gw=el("wave").getContext("2d"), gv=el("vector").getContext("2d");
  if(scopeMode==="luma"){
    const w=Sc.waveform(px,W,H,WAVE[0],step);
    gw.putImageData(Sc.paint(w.y,gw.createImageData(WAVE[0],WAVE[1]),[170,240,190]),0,0);
  }else{
    const w=Sc.waveform(px,W,H,PARADE_COLS,step);
    gw.fillStyle="#0d0f12"; gw.fillRect(0,0,WAVE[0],WAVE[1]);
    [["r",[255,90,90]],["g",[90,230,120]],["b",[100,150,255]]].forEach(([k,c],i)=>
      gw.putImageData(Sc.paint(w[k],gw.createImageData(PARADE_COLS,WAVE[1]),c),i*(PARADE_COLS+PARADE_GAP),0));
  }
  graticuleWave(gw);
  gv.putImageData(Sc.paint(Sc.vectorscope(px,W,H,VEC,step),gv.createImageData(VEC,VEC),[200,230,210]),0,0);
  graticuleVector(gv);
  const ms=performance.now()-t0;
  el("scopeInfo").textContent=(scopeMode==="luma"?"Waveform de luma":"Parade R, G, B")+" e vectorscope do resultado (Y'CbCr BT.709 do sinal exibido"+(scopeVideo?", Rec.709 BT.1886 com códigos de 10 bits":", sRGB")+"; alvos de 75 % e linha de pele) · "+
    (fast?"amostra 1/4 durante a prévia":"todos os pixels")+" · "+Math.round(ms)+" ms.";
  document.body.dataset.scopes=String(Number(document.body.dataset.scopes||0)+1);
}
let lastPx=null;
for(const b of el("scopeTabs").children)b.onclick=()=>{
  scopeMode=b.dataset.m;
  for(const o of el("scopeTabs").children)o.setAttribute("aria-pressed",String(o===b));
  if(lastPx)drawScopes(lastPx,false);
};
function preview(){
  if(!gpu){ draw(); return; }
  const t0=performance.now();
  const f=pixelFn(), rec=currentRecipe();
  gpu.setLut(f?G.bake(f,LUT_N):G.bakeRecipe(rec,LUT_N),LUT_N);
  gpu.draw();
  dst.drawImage(gpu.canvas,0,0);
  const px=gpu.read(), hist=[new Uint32Array(256),new Uint32Array(256),new Uint32Array(256)];
  for(let i=0;i<px.length;i+=4){hist[0][px[i]]++;hist[1][px[i+1]]++;hist[2][px[i+2]]++;}
  drawScopes(px,true); lastPx=null;
  drawStats(hist,null,performance.now()-t0,"Prévia GPU (LUT "+LUT_N+"³) · solte o controle para o resultado exato");
  showValues();
  document.body.dataset.previews=String(Number(document.body.dataset.previews||0)+1);
}
// Resultado exato (cor.js, mesma matemática do Python). Conta em data-rendered.
function draw(){
  const t0=performance.now();
  const f=pixelFn();
  const {outside,hist}=VanGoghCor.render(input,frame.data,currentRecipe(),f?{fn:f}:{});
  dst.putImageData(frame,0,0);
  drawScopes(frame.data,false); lastPx=frame.data;
  drawStats(hist,outside,performance.now()-t0,f?"Chave da camada "+(maskLayer+1)+" (branco = dentro), exata":"Resultado exato");
  showValues();
  document.body.dataset.rendered=String(Number(document.body.dataset.rendered||0)+1);
}
let pendingPreview=0, pendingExact=0;
function schedulePreview(){ cancelAnimationFrame(pendingPreview); pendingPreview=requestAnimationFrame(preview); }
function scheduleExact(){ cancelAnimationFrame(pendingPreview); clearTimeout(pendingExact); pendingExact=setTimeout(draw,0); }

// --- Controles globais -----------------------------------------------------------------
const fmt=v=>v.toFixed(2).replace(".",",");
function showValues(){
  const vals={ev:state.ev,power:state.power,sat:state.sat,intensity:state.intensity};
  keys.forEach(k=>el(k+"Val").textContent=opened?(k==="intensity"?Math.round(opened.intensity*100)+"%":"—"):
    k==="intensity"?Math.round(vals[k]*100)+"%":fmt(vals[k])+(k==="ev"?" EV":""));
  const [tk,tt]=Ed.temperatureOf(state);
  el("tempVal").textContent=opened?"—":Math.round(tk)+" K"+(state.white?"":" (neutro)");
  const tr=Math.round(tt*10)/10||0;
  el("tintVal").textContent=opened?"—":(tr>0?"+":"")+tr.toFixed(1).replace(".",",");
  el("gainRVal").textContent=opened?"—":fmt(state.gains[0]);
  el("gainBVal").textContent=opened?"—":fmt(state.gains[2]);
  [...el("presets").children].forEach((btn,i)=>{
    const l=looks[i];
    btn.setAttribute("aria-pressed",String(!opened&&isOnlyGlobal()&&state.ev===l[1]&&state.power===l[2]&&state.sat===l[3]&&state.intensity===l[4]));
  });
}
function isOnlyGlobal(){ return Ed.toRecipe(state).schema===Rc.SCHEMA; }
function syncControls(){
  keys.forEach(k=>{el(k).value=state[k];el(k).disabled=Boolean(opened);});
  const [tk,tt]=Ed.temperatureOf(state);
  el("temp").value=miredPos(tk); el("tint").value=tt;
  el("temp").disabled=el("tint").disabled=el("whitePick").disabled=Boolean(opened);
  el("gainR").value=state.gains[0]; el("gainB").value=state.gains[2];
  el("gainR").disabled=el("gainB").disabled=Boolean(opened);
  el("viewing").hidden=!opened;
  if(opened){
    el("viewing").textContent="Visualização exata · "+opened.schema.replace("vangogh.recipe/","receita v")+" · "+
      opened.operations.filter(o=>o.enabled).map(o=>NOMES_OP[o.op]||o.op).join(" → ")+
      ". Os controles não representam esta receita sem perda: escolha um visual ou Zerar para voltar a editar.";
  }
  el("editors").classList.toggle("locked",Boolean(opened));
  for(const b of el("editors").querySelectorAll("button,input,canvas"))b.disabled=Boolean(opened);
  el("curve").tabIndex=opened?-1:0;
  renderLayers(); drawCurve();
}
function setState(st,{name=lookName,recipe=null,exact=null}={}){
  state=st; lookName=name; opened=recipe; pristine=recipe?null:exact; maskLayer=-1; syncControls();
}
function choose(look){
  const st=Ed.emptyState();
  [st.ev,st.power,st.sat,st.intensity]=look.slice(1);
  setState(st,{name:look[0]});
  draw();
  commit("Visual "+look[0]);
  el("status").textContent="Visual selecionado · "+look[0];
}
looks.forEach(look=>{
  const btn=document.createElement("button"), strip=document.createElement("div");
  strip.className="strip";
  const st=Ed.emptyState(); [st.ev,st.power,st.sat,st.intensity]=look.slice(1);
  for(const color of [[23,46,48],[57,94,121],[145,183,195],[238,194,138],[209,152,55],[135,69,50]]){
    const swatch=document.createElement("span"), px=new Uint8ClampedArray(4);
    VanGoghCor.render(Uint8ClampedArray.from([...color,255]),px,Ed.toRecipe(st,look[0]));
    swatch.style.background="rgb("+px[0]+","+px[1]+","+px[2]+")";
    strip.append(swatch);
  }
  btn.append(strip,look[0]);
  btn.onclick=()=>choose(look);
  el("presets").append(btn);
});
function split(){
  const p=Number(el("split").value);
  el("result").style.clipPath="inset(0 0 0 "+p+"%)";
  el("bar").style.left=p+"%";
  el("before").hidden=p<30;
  el("after").hidden=p>70;
  el("pos").textContent=p+"% original";
}
el("split").oninput=split;
// Arrastar: prévia em GPU; soltar (ou cada tecla): resultado exato e uma revisão.
function live(control,apply,label){
  el(control).oninput=()=>{ touched(); apply(Number(el(control).value)); lookName="Ajuste do painel"; el("status").textContent=""; schedulePreview(); };
  el(control).onchange=()=>{ scheduleExact(); commit(label); };
}
keys.forEach(k=>live(k,v=>{state[k]=v;},"Ajuste de "+el(k).labels[0].firstChild.textContent.trim()));
// Temperatura e tint: a receita guarda o branco xy; os dois controles só o descrevem.
// O controle anda em mired (10⁶/K), como a percepção: 2.000 K à esquerda, 15.000 K à direita.
const MIRED=[1e6/Ed.RANGES.temperature[0],1e6/Ed.RANGES.temperature[1]];
const posKelvin=p=>1e6/(MIRED[0]+(MIRED[1]-MIRED[0])*p/1000);
const miredPos=k=>Math.round((1e6/k-MIRED[0])/(MIRED[1]-MIRED[0])*1000);
const setTemp=()=>Ed.setTemperature(state,posKelvin(Number(el("temp").value)),Number(el("tint").value));
live("temp",setTemp,"Temperatura da cena");
live("tint",setTemp,"Tint");
let pickingWhite=false;
el("whitePick").onclick=()=>{
  pickingWhite=!pickingWhite; picking=-1; renderLayers();
  el("whitePick").setAttribute("aria-pressed",String(pickingWhite));
  el("status").textContent=pickingWhite?"Clique numa superfície que deveria ser branca ou cinza.":"";
};
live("gainR",v=>{state.gains[0]=v;},"Balanço (vermelho)");
live("gainB",v=>{state.gains[2]=v;},"Balanço (azul)");
el("reset").onclick=()=>choose(looks[0]);

// --- Editor de curvas ------------------------------------------------------------------
const CURVE_TABS=[["master","Mestre"],["red","R"],["green","G"],["blue","B"],
  ["hue_vs_hue","Matiz × matiz"],["hue_vs_sat","Matiz × saturação"],["hue_vs_luma","Matiz × luma"],["luma_vs_sat","Luma × saturação"]];
let curveKey="master", selected=-1, dragging=-1;
const isHueCurve=k=>Ed.HUE.includes(k);
function curvePts(){ return isHueCurve(curveKey)?state.hue[curveKey]:state.curves[curveKey]; }
function yRange(){ return isHueCurve(curveKey)?Ed.HUE_VIEW[curveKey]:[0,1]; }
function toView([x,y]){ const [lo,hi]=yRange(); return [x,1-(y-lo)/(hi-lo)]; }
function fromView(vx,vy){ const [lo,hi]=yRange(); return [vx,lo+(1-vy)*(hi-lo)]; }
function curveOpts(){
  return isHueCurve(curveKey)?{yRange:curveKey==="hue_vs_hue"||curveKey==="hue_vs_luma"?[-.5,.5]:[0,4],periodic:curveKey!=="luma_vs_sat",fixedEnds:false}
    :{yRange:[0,1.1],periodic:false,fixedEnds:true};
}
CURVE_TABS.forEach(([k,label])=>{
  const b=document.createElement("button"); b.textContent=label; b.dataset.k=k; b.type="button";
  b.onclick=()=>{curveKey=k;selected=-1;drawCurve();};
  el("curveTabs").append(b);
});
function drawCurve(){
  const cv=el("curve"), g=cv.getContext("2d"), N=cv.width;
  [...el("curveTabs").children].forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.k===curveKey)));
  g.clearRect(0,0,N,N);
  if(isHueCurve(curveKey)){
    // fundo: a faixa de matiz na escala da receita (vermelho 0, amarelo 0,20, verde 0,35…) ou a luma
    for(let i=0;i<N;i++){
      const c=curveKey==="luma_vs_sat"?[i/N,i/N,i/N]:S.colorAtHue(i/N);
      g.fillStyle="rgba("+c.map(v=>Math.round(255*Math.min(1,Math.max(0,v)))).join(",")+",.45)";g.fillRect(i,0,1,N);
    }
  }
  g.strokeStyle="#373b42";g.lineWidth=1;
  for(let i=1;i<4;i++){g.beginPath();g.moveTo(i*N/4,0);g.lineTo(i*N/4,N);g.moveTo(0,i*N/4);g.lineTo(N,i*N/4);g.stroke();}
  const pts=curvePts(), [lo,hi]=yRange();
  // neutro
  g.strokeStyle="#6b717c";g.setLineDash([6,6]);g.beginPath();
  if(isHueCurve(curveKey)){const yn=(1-(Ed.NEUTRAL_Y[curveKey]-lo)/(hi-lo))*N;g.moveTo(0,yn);g.lineTo(N,yn);}else{g.moveTo(0,N);g.lineTo(N,0);}
  g.stroke();g.setLineDash([]);
  const color={master:"#f6f6f7",red:"#f3535b",green:"#42d084",blue:"#568dff"}[curveKey]||"#ffe198";
  if(pts.length){
    const f=isHueCurve(curveKey)?(curveKey==="luma_vs_sat"?S.curve(pts).inner:S.periodic(pts)):S.curve(pts).inner;
    g.strokeStyle=color;g.lineWidth=2.5;g.beginPath();
    for(let i=0;i<=N;i++){const x=i/N,y=(1-(f(x)-lo)/(hi-lo))*N;i?g.lineTo(i,y):g.moveTo(i,y);}
    g.stroke();
  }
  pts.forEach((p,i)=>{const [vx,vy]=toView(p);g.fillStyle=i===selected?"#ffe198":color;g.beginPath();g.arc(vx*N,vy*N,i===selected?8:6,0,7);g.fill();});
  el("curveInfo").textContent=selected>=0&&pts[selected]?"Ponto "+(selected+1)+": x "+fmt(pts[selected][0])+" · y "+fmt(pts[selected][1]):
    pts.length+" ponto(s) · máximo "+S.MAX_POINTS;
}
function eventPos(e){ const r=el("curve").getBoundingClientRect(); return [(e.clientX-r.left)/r.width,(e.clientY-r.top)/r.height]; }
function curveChanged(final){ touched(); lookName="Ajuste do painel"; drawCurve(); if(final){scheduleExact();commit("Curva "+curveKey);}else schedulePreview(); }
el("curve").onpointerdown=e=>{
  if(opened)return;
  const [vx,vy]=eventPos(e), pts=curvePts();
  let i=Ed.nearest(pts,vx,vy,toView);
  if(i<0){ const [x,y]=fromView(vx,vy); i=Ed.addPoint(pts,x,y,curveOpts()); if(i<0)return; }
  selected=dragging=i; el("curve").setPointerCapture(e.pointerId); curveChanged(false);
};
el("curve").onpointermove=e=>{
  if(dragging<0)return;
  const [vx,vy]=eventPos(e), [x,y]=fromView(vx,vy);
  Ed.movePoint(curvePts(),dragging,x,y,curveOpts()); curveChanged(false);
};
el("curve").onpointerup=()=>{ if(dragging<0)return; dragging=-1; curveChanged(true); };
el("curve").ondblclick=e=>{
  const [vx,vy]=eventPos(e), pts=curvePts(), i=Ed.nearest(pts,vx,vy,toView);
  if(i>=0&&Ed.removePoint(pts,i,curveOpts())){selected=-1;curveChanged(true);}
};
// Teclado: setas movem o ponto selecionado (Shift: passo maior), Delete remove, N adiciona.
el("curve").onkeydown=e=>{
  if(opened)return;
  const pts=curvePts(), step=e.shiftKey?.05:.01;
  if(e.key==="n"||e.key==="N"){
    let gap=0,at=.5; for(let i=0;i+1<pts.length;i++){const d=pts[i+1][0]-pts[i][0];if(d>gap){gap=d;at=(pts[i][0]+pts[i+1][0])/2;}}
    const f=pts.length>1?(isHueCurve(curveKey)?S.periodic(pts):S.curve(pts).inner):null;
    const y=f?f(at):(isHueCurve(curveKey)?Ed.NEUTRAL_Y[curveKey]:at);
    const i=Ed.addPoint(pts,at,y,curveOpts()); if(i>=0){selected=i;curveChanged(true);} e.preventDefault(); return;
  }
  if(selected<0||!pts[selected]){ if(e.key.startsWith("Arrow")&&pts.length){selected=0;drawCurve();e.preventDefault();} return; }
  const [x,y]=pts[selected], [lo,hi]=yRange(), dy=(hi-lo)*step;
  const moves={ArrowUp:[0,dy],ArrowDown:[0,-dy],ArrowLeft:[-step,0],ArrowRight:[step,0]};
  if(moves[e.key]){ Ed.movePoint(pts,selected,x+moves[e.key][0],y+moves[e.key][1],curveOpts()); curveChanged(true); e.preventDefault(); }
  else if(e.key==="Delete"||e.key==="Backspace"){ if(Ed.removePoint(pts,selected,curveOpts())){selected=-1;curveChanged(true);} e.preventDefault(); }
  else if(e.key==="Tab"&&!e.shiftKey&&selected<pts.length-1&&e.altKey){selected++;drawCurve();e.preventDefault();}
};
el("curveReset").onclick=()=>{
  if(isHueCurve(curveKey))state.hue[curveKey]=[]; else state.curves[curveKey]=[[0,0],[1,1]];
  selected=-1; curveChanged(true);
};

// --- Editor de secundárias -------------------------------------------------------------
const LAYER_UI=[["hue","Matiz",0,.9999,.0025,v=>Math.round(v*360)+"°"],["hue_width","Largura",0,1,.005,v=>Math.round(v*360)+"°"],
  ["sat_min","Saturação mín.",0,1,.01,fmt],["luma_min","Luma mín.",0,1,.01,fmt],["luma_max","Luma máx.",0,1,.01,fmt],
  ["softness","Suavidade",.001,.5,.005,fmt],["hue_shift","Giro de matiz",-.25,.25,.0025,v=>(v>=0?"+":"")+Math.round(v*360)+"°"],
  ["sat_gain","Saturação",0,2,.01,fmt],["luma_offset","Luma",-.25,.25,.005,v=>(v>=0?"+":"")+fmt(v)]];
let picking=-1;
function renderLayers(){
  const box=el("layers"); box.textContent="";
  state.layers.forEach((L,i)=>{
    const card=document.createElement("fieldset"); card.className="layer";
    const legend=document.createElement("legend"); legend.textContent="Camada "+(i+1); card.append(legend);
    const tools=document.createElement("div"); tools.className="row";
    const mk=(txt,fn,pressed)=>{const b=document.createElement("button");b.type="button";b.textContent=txt;b.onclick=fn;b.disabled=Boolean(opened);
      if(pressed!==undefined)b.setAttribute("aria-pressed",String(pressed));tools.append(b);return b;};
    mk("Conta-gotas",()=>{picking=picking===i?-1:i;renderLayers();el("status").textContent=picking>=0?"Clique na imagem para escolher o matiz da camada "+(i+1)+".":"";},picking===i).dataset.role="pick";
    mk("Ver chave",()=>{maskLayer=maskLayer===i?-1:i;renderLayers();draw();},maskLayer===i).dataset.role="mask";
    mk("Remover",()=>{touched();state.layers.splice(i,1);if(maskLayer>=state.layers.length)maskLayer=-1;picking=-1;renderLayers();draw();commit("Remover camada");}).dataset.role="remove";
    card.append(tools);
    const grid=document.createElement("div"); grid.className="grid"; card.append(grid);
    for(const [k,label,lo,hi,step,show] of LAYER_UI){
      const id="L"+i+"_"+k, wrap=document.createElement("div"); wrap.className="control small";
      const lab=document.createElement("label"); lab.htmlFor=id; lab.className="row";
      const out=document.createElement("output"); out.textContent=show(L[k]); lab.append(label,out);
      const inp=document.createElement("input"); inp.type="range"; inp.id=id; inp.min=lo; inp.max=hi; inp.step=step; inp.value=L[k];
      inp.disabled=Boolean(opened);
      inp.oninput=()=>{touched();L[k]=Number(inp.value); if(k==="luma_min"&&L.luma_min>L.luma_max)L.luma_max=L.luma_min;
        if(k==="luma_max"&&L.luma_max<L.luma_min)L.luma_min=L.luma_max; out.textContent=show(L[k]); lookName="Ajuste do painel"; schedulePreview();};
      inp.onchange=()=>{scheduleExact();commit("Camada "+(i+1)+": "+label);};
      wrap.append(lab,inp); grid.append(wrap);
    }
    box.append(card);
  });
  el("addLayer").disabled=Boolean(opened)||state.layers.length>=S.MAX_LAYERS;
  el("layersInfo").textContent=state.layers.length?state.layers.length+" de "+S.MAX_LAYERS+" camadas, aplicadas em ordem":
    "Nenhuma camada. Uma camada isola cores por matiz, saturação e luma e corrige só dentro delas.";
}
el("addLayer").onclick=()=>{
  touched();
  state.layers.push(Ed.newLayer(.08)); state.layers[state.layers.length-1].sat_gain=1;
  picking=state.layers.length-1; renderLayers();
  el("status").textContent="Camada "+state.layers.length+" criada: clique na imagem para escolher o matiz (conta-gotas).";
};
// Conta-gotas: matiz da cor no ponto clicado, depois das operações anteriores às secundárias.
// Conta-gotas de branco: média 5×5 do original (antes de qualquer ajuste), em luz linear.
function pickWhite(x,y){
  const sum=[0,0,0]; let n=0;
  for(let j=Math.max(0,y-2);j<=Math.min(H-1,y+2);j++)for(let i=Math.max(0,x-2);i<=Math.min(W-1,x+2);i++){
    const o=4*(j*W+i); for(let k=0;k<3;k++)sum[k]+=VanGoghCor.decode(input[o+k]/255); n++;
  }
  pickingWhite=false; el("whitePick").setAttribute("aria-pressed","false");
  if(!Ed.setWhiteFromPixel(state,sum.map(v=>v/n))){
    el("status").textContent="Essa cor está longe demais de um branco ou cinza para servir de referência."; return;
  }
  touched(); lookName="Ajuste do painel"; syncControls(); draw(); commit("Conta-gotas de branco");
  const [tk,tt]=Ed.temperatureOf(state);
  el("status").textContent="Branco da cena = "+Math.round(tk)+" K, tint "+tt.toFixed(1).replace(".",",")+" (pixel "+x+", "+y+").";
}
el("frame").addEventListener("click",e=>{
  if((picking<0&&!pickingWhite)||opened)return;
  const r=el("source").getBoundingClientRect(), x=Math.floor((e.clientX-r.left)/r.width*W), y=Math.floor((e.clientY-r.top)/r.height*H);
  if(pickingWhite){ pickWhite(x,y); return; }
  const o=4*(y*W+x), c=[input[o],input[o+1],input[o+2]].map(v=>VanGoghCor.decode(v/255));
  const rec=currentRecipe(), before={...rec,intensity:1,operations:rec.operations.filter(op=>op.op!=="secondary")};
  const s=Rc.apply(c,before).map(S.encode), L=state.layers[picking];
  touched(); L.hue=Math.round(S.hueOf(s)*1e4)/1e4;
  const i=picking; picking=-1; renderLayers(); draw(); commit("Camada "+(i+1)+": conta-gotas");
  el("status").textContent="Matiz da camada "+(i+1)+" = "+Math.round(L.hue*360)+"° (pixel "+x+", "+y+").";
});

// --- Arquivos e histórico ---------------------------------------------------------------
function openRecipe(text){
  let rec,note="";
  try{
    const doc=Rc.parseStrict(text);
    if(doc&&doc.schema===Rc.PREVIEW){rec=Rc.migratePreview0(doc,"preview","Receita do painel");note=" Migrada de vangogh.preview/0.";}
    else rec=Rc.validate(doc);
  }catch(err){
    el("status").textContent="Receita recusada: "+(err.errors?err.errors.join("; "):err.message);
    return;
  }
  const {state:st,problems}=Ed.fromRecipe(rec);
  // Aberta como está: a primeira revisão é a receita do arquivo (mesmo hash); editar gera a do painel.
  setState(st,{name:rec.name,recipe:problems.length?rec:null,exact:rec});
  draw();
  if(history&&history.change(rec,"Receita "+rec.name))showHistory();
  el("status").textContent=problems.length?"Receita aberta para visualização exata · "+rec.name+" ("+problems.join("; ")+")."+note:
    "Receita aberta · "+rec.name+" (revisão "+rec.revision+" do arquivo)."+note;
}
el("open").onclick=()=>el("file").click();
el("file").onchange=async()=>{
  const f=el("file").files[0];
  el("file").value="";
  if(!f)return;
  if(f.size>65536){el("status").textContent="Receita recusada: arquivo maior que 64 KB.";return;}
  openRecipe(await f.text());
};
el("save").onclick=()=>{
  const recipe=currentRecipe();
  const link=document.createElement("a");
  link.href=URL.createObjectURL(new Blob([Rc.serialize(recipe)],{type:"application/json"}));
  link.download=recipe.id+".vangogh.json";
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),1000);
  el("status").textContent="Download da "+recipe.schema.replace("vangogh.recipe/","receita v")+" solicitado.";
};
let history=null;
function showHistory(){
  el("undo").disabled=!history.canUndo;
  el("redo").disabled=!history.canRedo;
  el("rev").textContent="Revisão "+history.revision+" de "+history.states.length+" · "+history.current.hash.slice(0,15)+"…";
  el("rev").title=history.current.hash;
}
function commit(label){
  if(!history)return;
  if(history.change(currentRecipe(),label))showHistory();
}
function restore(entry,verb){
  const {state:st,problems}=Ed.fromRecipe(entry.recipe);
  setState(st,{name:entry.recipe.name,recipe:problems.length?entry.recipe:null,exact:entry.recipe});
  draw();
  showHistory();
  el("status").textContent=verb+" · "+(entry.label||"estado inicial");
}
el("undo").onclick=()=>{ if(history.canUndo){const label=history.current.label;history.undo();restore({...history.current,label},"Desfeito");} };
el("redo").onclick=()=>{ if(history.canRedo)restore(history.redo(),"Refeito"); };
document.addEventListener("keydown",e=>{
  if(!(e.ctrlKey||e.metaKey)||e.altKey)return;
  const k=e.key.toLowerCase();
  if(k==="z"&&!e.shiftKey){e.preventDefault();el("undo").click();}
  else if((k==="z"&&e.shiftKey)||k==="y"){e.preventDefault();el("redo").click();}
});
// Imagem local: lida no navegador, nunca enviada. Tratada como sRGB de 8 bits.
const MAX_LADO=1600;
function setDisplay(t){
  VanGoghCor.setTransfer(t);
  el("displayTag").textContent="Local · "+(t==="bt1886"?"Rec.709 (BT.1886)":"sRGB");
  scopeVideo=t==="bt1886";
}
function useImage(data,w,h,label){
  [W,H]=[w,h];
  for(const c of [el("source"),el("result")]){c.width=w;c.height=h;}
  src.putImageData(new ImageData(new Uint8ClampedArray(data),w,h),0,0);
  input=data;
  frame=dst.createImageData(w,h);
  if(gpu)gpu.setSource(input,w,h);
  el("dims").textContent=label+" · "+w+" × "+h;
  draw();
}
async function openImage(file){
  let bmp;
  try{bmp=await createImageBitmap(file,{colorSpaceConversion:"none",imageOrientation:"from-image"});}
  catch(err){
    try{bmp=await createImageBitmap(file);}
    catch(err2){el("status").textContent="Imagem recusada: o navegador não conseguiu decodificar "+file.name+".";return;}
  }
  const s=Math.min(1,MAX_LADO/Math.max(bmp.width,bmp.height));
  const w=Math.max(1,Math.round(bmp.width*s)),h=Math.max(1,Math.round(bmp.height*s));
  const tmp=document.createElement("canvas");tmp.width=w;tmp.height=h;
  const ctx=tmp.getContext("2d");ctx.imageSmoothingQuality="high";ctx.drawImage(bmp,0,0,w,h);
  bmp.close&&bmp.close();
  setDisplay("srgb");
  useImage(ctx.getImageData(0,0,w,h).data,w,h,"Imagem local");
  el("scene").textContent=file.name;
  el("source").setAttribute("aria-label","Imagem local "+file.name);
  el("status").textContent="Imagem aberta localmente · "+file.name+(s<1?" · reduzida para a prévia":"")+
    ". Tratada como sRGB de 8 bits; perfil ICC ignorado; nada é enviado.";
}
el("openImg").onclick=()=>el("img").click();
el("img").onchange=()=>{const f=el("img").files[0];el("img").value="";if(f)openImage(f);};
el("synthetic").onclick=()=>{
  setDisplay("srgb");
  useImage(synthetic.data,synthetic.w,synthetic.h,"Cena sintética");
  el("scene").textContent="Fim de tarde em Arles";
  el("source").setAttribute("aria-label","Sol baixo entre colinas, ciprestes e um campo florido");
  el("status").textContent="Cena sintética restaurada.";
};
el("gpuInfo").textContent=gpu?"Prévia ao vivo em GPU (WebGL2, LUT "+LUT_N+"³); ao soltar, o resultado exato.":"Sem WebGL2: toda prévia é exata (mais lenta).";
choose(looks[1]);
history=new VanGoghHistorico.History(currentRecipe(),"Visual Sol de trigo");
showHistory();
split();
// Filme (Fase B): com `python -m vangogh estudio --pasta ...`, o painel lê os vídeos da pasta
// pelo servidor local. Aberto como arquivo (file://), esta parte fica escondida.
const film={media:"",info:null,busy:false,token:"",planos:null,plano:null,saved:{}};
const shotKey=p=>p.primeiro+"-"+p.ultimo;
async function api(path){
  const r=await fetch(path,{cache:"no-store"});
  const t=r.headers.get("Content-Type")||"";
  if(!t.startsWith("application/json"))return r;
  const j=await r.json();
  if(!r.ok)throw new Error(j.erro||("HTTP "+r.status));
  return j;
}
const q=o=>Object.entries(o).filter(([,v])=>v!==""&&v!=null).map(([k,v])=>k+"="+encodeURIComponent(v)).join("&");
function filmBusy(b,msg){
  film.busy=b;
  for(const id of ["media","signal","display","frameNo","loadFrame","findShots","exportLut","saveShot","applyRest","clearShot","exportAll","packResolve","packPremiere","codec","renderFilm","cloneRefs","sceneFrom","sceneTo","sceneFiles","sceneRedo","matchScene","matchPoint"])el(id).disabled=b;
  if(msg)el("status").textContent=msg;
  if(film.rendering)el("renderFilm").disabled=true;
}
async function chooseMedia(name){
  for(const o of el("sceneFiles").options){o.hidden=o.disabled=o.value===name;o.selected=false;}
  el("sceneFrom").value=el("sceneTo").value="";stopPoints();
  film.media=name;film.info=null;film.planos=null;film.plano=null;film.saved={};el("shots").replaceChildren();el("lutOut").replaceChildren();
  if(!name){el("mediaInfo").textContent="Nenhum vídeo nesta pasta.";return;}
  filmBusy(true,"Lendo "+name+"…");
  try{
    const i=film.info=await api("/api/sondar?"+q({arquivo:name}));
    el("frameNo").max=Math.max(0,(i.quadros||1)-1);
    const s=i.sinal?i.sinal.espaco+" · faixa "+i.sinal.faixa+" · matriz "+i.sinal.matriz:"sinal não identificado: escolha o espaço em Sinal";
    el("mediaInfo").textContent=i.codec+" · "+i.largura+" × "+i.altura+" · "+i.bits+" bits · "+i.fps+" qps · "+
      (i.quadros||"?")+" quadros · "+s;
    filmBusy(false,"");showShot();
    if(i.sinal||el("signal").value)await loadFrame(0);
    else el("status").textContent=i.sinal_erro;
  }catch(e){filmBusy(false,"Vídeo recusado: "+e.message);}
}
function showShot(){
  const p=film.plano;
  el("shotInfo").textContent=p?"Plano "+(p.i+1)+" · quadros "+p.primeiro+"–"+p.ultimo+": a LUT vale para este plano.":
    "Sem plano escolhido: a LUT vale para o vídeo inteiro. Use Planos para separar por cortes.";
  el("exportLut").textContent=p?"Exportar LUT do plano "+(p.i+1):"Exportar LUT do vídeo";
  const has=!!film.planos;
  el("saveShot").hidden=el("clearShot").hidden=el("sceneRow").hidden=!p;
  el("applyRest").hidden=el("exportAll").hidden=el("filmRow").hidden=!has;
  if(film.rendering)el("filmRow").hidden=false;
  if(p&&film.saved[shotKey(p)])el("shotInfo").textContent+=" Receita guardada: "+film.saved[shotKey(p)].receita.name+".";
  const eq=p&&film.saved[shotKey(p)]&&film.saved[shotKey(p)].igualado;
  if(eq)el("shotInfo").textContent+=" Igualado: "+describeMatch(eq)+".";
  renderShots();
}
function describeMatch(m){
  const n=v=>v.toFixed(2).replace(".",",");
  return (m.ev>=0?"+":"")+n(m.ev)+" stop, R "+n(m.ganhos[0])+", B "+n(m.ganhos[2])+(m.confianca==="baixa"?"; revisar, pouca cor em comum com a referência":"");
}
function renderShots(){
  const box=el("shots");box.replaceChildren();
  if(!film.planos)return;
  film.planos.forEach((p,i)=>{
    const b=document.createElement("button");b.type="button";
    const sv=film.saved[shotKey(p)];
    b.textContent="Plano "+(i+1)+" · "+p.primeiro+"–"+p.ultimo+(sv?(sv.igualado?(sv.igualado.confianca==="baixa"?" ≈ revisar":" ≈"):" ✓"):"");
    if(sv)b.title="Receita guardada: "+sv.receita.name+(sv.igualado?" · igualado: "+describeMatch(sv.igualado):"");
    b.setAttribute("aria-pressed",String(!!film.plano&&film.plano.i===i));
    b.onclick=()=>loadFrame(Math.floor((p.primeiro+p.ultimo)/2));
    box.append(b);
  });
}
async function loadFrame(n){
  n=Math.max(0,Math.min(+el("frameNo").max||0,Math.round(+n||0)));
  el("frameNo").value=n;
  let mudou=false;
  if(film.planos){
    const i=film.planos.findIndex(p=>p.primeiro<=n&&n<=p.ultimo), antes=film.plano&&film.plano.i;
    film.plano=i<0?null:{...film.planos[i],i};
    mudou=(film.plano&&film.plano.i)!==antes;
    if(mudou){el("lutOut").replaceChildren();stopPoints();}
  }
  showShot();
  filmBusy(true,"Abrindo o quadro "+n+"…");
  try{
    const r=await api("/api/quadro?"+q({arquivo:film.media,n,largura:MAX_LADO,espaco:el("signal").value,exibicao:el("display").value}));
    const meta=JSON.parse(r.headers.get("X-VanGogh-Quadro"));
    const bmp=await createImageBitmap(await r.blob(),{colorSpaceConversion:"none"});
    const [w,h]=[bmp.width,bmp.height];
    const tmp=document.createElement("canvas");tmp.width=w;tmp.height=h;
    const ctx=tmp.getContext("2d");ctx.drawImage(bmp,0,0);bmp.close&&bmp.close();
    setDisplay(meta.exibicao);
    useImage(ctx.getImageData(0,0,w,h).data,w,h,"Quadro "+n);
    el("scene").textContent=meta.arquivo+" · quadro "+n;
    el("source").setAttribute("aria-label","Quadro "+n+" de "+meta.arquivo);
    const total=meta.largura*meta.altura, fora=meta.fora_da_faixa;
    filmBusy(false,"Quadro "+n+" de "+meta.arquivo+" ("+meta.sinal.espaco+", exibido em "+(meta.exibicao==="bt1886"?"Rec.709 BT.1886":"sRGB")+")"+
      (meta.largura<meta.largura_original?" · reduzido de "+meta.largura_original+" × "+meta.altura_original+" para a prévia":"")+
      (fora?" · "+(100*fora/total).toFixed(1)+" % dos pixels fora de 0 a 100 % na luz linear, cortados na exibição":"")+".");
    const sv=mudou&&film.plano&&film.saved[shotKey(film.plano)];
    if(sv){const msg=el("status").textContent;openRecipe(JSON.stringify(sv.receita));
      el("status").textContent=msg+" Receita do plano "+(film.plano.i+1)+" reaberta: "+sv.receita.name+".";}
    else if(mudou&&film.plano)el("status").textContent+=" Plano "+(film.plano.i+1)+" sem receita guardada: o look atual continua até você guardar.";
  }catch(e){filmBusy(false,"Quadro recusado: "+e.message);}
}
async function findShots(){
  filmBusy(true,"Procurando cortes em "+film.media+" (lê o vídeo inteiro)…");
  try{
    const {planos}=await api("/api/planos?"+q({arquivo:film.media}));
    film.planos=planos;
    film.saved=(await api("/api/projeto?"+q({arquivo:film.media}))).planos;
    const n=+el("frameNo").value, i=planos.findIndex(p=>p.primeiro<=n&&n<=p.ultimo);
    film.plano=i<0?null:{...planos[i],i};
    showShot();
    const g=planos.filter(p=>film.saved[shotKey(p)]).length;
    filmBusy(false,planos.length+" planos por cortes secos, "+g+" com receita guardada. Clique num plano para abrir o quadro do meio.");
  }catch(e){filmBusy(false,"Planos recusados: "+e.message);}
}
async function startFilm(){
  if(!location.protocol.startsWith("http"))return;
  let st;
  try{st=await api("/api/estudio");}catch(e){return;}
  if(!st||!st.espacos)return;
  for(const e of st.espacos){const o=document.createElement("option");o.value=o.textContent=e;el("signal").append(o);}
  el("filmFolder").textContent="Pasta "+st.pasta+" · servidor local, nada sai da máquina";
  el("film").hidden=false;
  el("media").onchange=()=>chooseMedia(el("media").value);
  el("signal").onchange=()=>film.media&&loadFrame(el("frameNo").value);
  el("display").onchange=()=>film.media&&loadFrame(el("frameNo").value);
  el("loadFrame").onclick=()=>loadFrame(el("frameNo").value);
  el("frameNo").onkeydown=e=>{if(e.key==="Enter")loadFrame(el("frameNo").value);};
  el("findShots").onclick=findShots;
  film.token=st.token;
  for(const n of st.tamanhos_lut||[33]){const o=document.createElement("option");o.value=n;o.textContent=n+"³";el("lutSize").append(o);}
  el("exportLut").onclick=exportLut;
  for(const c of st.codecs||[]){const o=document.createElement("option");o.value=c;o.textContent=CODEC_NAMES[c]||c;el("codec").append(o);}
  el("codec").value="prores";
  api("/api/filme").then(r=>{if(r.estado==="rodando")watchFilm();},()=>{});  // página reaberta durante um render
  const {midias}=await api("/api/midias");
  for(const m of midias){const o=document.createElement("option");o.value=o.textContent=m.arquivo;el("media").append(o);}
  for(const m of midias){const o=document.createElement("option");o.value=o.textContent=m.arquivo;el("sceneFiles").append(o);}
  await chooseMedia(midias.length?midias[0].arquivo:"");
}
async function post(path,body){
  const r=await fetch(path,{method:"POST",headers:{"Content-Type":"application/json","X-VanGogh-Token":film.token},body:JSON.stringify(body)});
  const j=await r.json();
  if(!r.ok)throw new Error(j.erro||("HTTP "+r.status));
  return j;
}
async function storeShots(planos,receita,msg){
  filmBusy(true,"Gravando o projeto…");
  try{
    film.saved=(await post("/api/projeto",{arquivo:film.media,receita,planos:planos.map(p=>({primeiro:p.primeiro,ultimo:p.ultimo}))})).planos;
    filmBusy(false,msg);showShot();
  }catch(e){filmBusy(false,"Projeto recusado: "+e.message);}
}
el("saveShot").onclick=()=>film.plano&&storeShots([film.plano],currentRecipe(),"Receita "+currentRecipe().name+" guardada no plano "+(film.plano.i+1)+".");
el("clearShot").onclick=()=>film.plano&&storeShots([film.plano],null,"Receita tirada do plano "+(film.plano.i+1)+".");
el("applyRest").onclick=()=>{
  const sem=(film.planos||[]).filter(p=>!film.saved[shotKey(p)]);
  if(!sem.length){el("status").textContent="Todos os planos já têm receita.";return;}
  storeShots(sem,currentRecipe(),"Receita "+currentRecipe().name+" guardada em "+sem.length+" planos sem receita.");
};
el("exportAll").onclick=async()=>{
  filmBusy(true,"Gerando as LUTs dos planos com receita…");
  try{
    const {luts}=await post("/api/luts",{arquivo:film.media,tamanho:+el("lutSize").value,superbrancos:el("lutSuper").checked,espaco:el("signal").value||undefined});
    const box=el("lutOut");box.replaceChildren();
    for(const l of luts){const d=document.createElement("div");d.append("Plano "+l.primeiro+"–"+l.ultimo+": ");
      const c=document.createElement("code");c.textContent=l.lut;d.append(c);box.append(d);}
    filmBusy(false,luts.length+" LUTs gravadas na pasta do filme, uma por plano com receita.");
  }catch(e){filmBusy(false,"LUTs recusadas: "+e.message);}
};
// Igualar a cena: um pedido por vídeo, para o status andar. A correção de cada plano sai do material
// original; o look é o da tela. O plano aberto é a referência.
el("matchScene").onclick=async()=>{
  const p=film.plano; if(!p)return;
  const a=el("sceneFrom").value, b=el("sceneTo").value, files=[...el("sceneFiles").selectedOptions].map(o=>o.value);
  const alvos=files.map(arquivo=>({arquivo}));
  if(a||b){
    const i=+(a||b), j=+(b||a);
    if(!(Number.isInteger(i)&&Number.isInteger(j)&&i>=1&&i<=j&&j<=film.planos.length)){el("status").textContent="A cena vai de um plano a outro, entre 1 e "+film.planos.length+".";return;}
    const planos=film.planos.slice(i-1,j).filter(q=>q.primeiro!==p.primeiro).map(q=>({primeiro:q.primeiro,ultimo:q.ultimo}));
    if(planos.length)alvos.unshift({arquivo:film.media,planos});
  }
  if(!alvos.length){el("status").textContent="Diga de que plano a que plano vai a cena, ou escolha outros vídeos dela.";return;}
  const receita=currentRecipe(), all=[], errors=[];
  for(const [k,alvo] of alvos.entries()){
    filmBusy(true,"Igualando "+alvo.arquivo+" ao plano "+(p.i+1)+" ("+(k+1)+" de "+alvos.length+")…");
    try{
      const r=await post("/api/igualar",{referencia:{arquivo:film.media,primeiro:p.primeiro,ultimo:p.ultimo},receita,alvo,
        substituir:el("sceneRedo").checked,espaco:el("signal").value||undefined});
      film.saved=r.planos; for(const x of r.resultados)all.push({...x,arquivo:r.arquivo});
    }catch(e){errors.push(alvo.arquivo+": "+e.message);}
  }
  const box=el("lutOut");box.replaceChildren();
  for(const x of all){
    const d=document.createElement("div"), n=x.arquivo===film.media?film.planos.findIndex(q=>q.primeiro===x.primeiro)+1:0;
    d.textContent=(n?"Plano "+n:x.arquivo+" "+x.primeiro+"–"+x.ultimo)+": "+(x.estado==="igualado"?describeMatch(x):x.estado+", "+x.motivo);
    box.append(d);
  }
  for(const e of errors){const d=document.createElement("div");d.textContent="Recusado "+e;box.append(d);}
  const count=s=>all.filter(x=>x.estado===s).length, low=all.filter(x=>x.confianca==="baixa").length;
  filmBusy(false,count("igualado")+(count("igualado")===1?" plano igualado":" planos igualados")+" ao plano "+(p.i+1)+(low?", "+low+" para revisar":"")+
    (count("mantido")?", "+count("mantido")+(count("mantido")===1?" mantido":" mantidos")+" como você guardou":"")+(count("recusado")+errors.length?", "+(count("recusado")+errors.length)+(count("recusado")+errors.length===1?" recusado":" recusados"):"")+
    ". É uma estimativa: fixe a referência e confira cada um.");
  showShot();
};
async function editorPack(alvo){
  filmBusy(true,"Gerando o pacote para o "+(alvo==="resolve"?"Resolve":"Premiere")+" com todos os planos que têm receita…");
  try{
    const r=await post("/api/editores",{alvo,tamanho:+el("lutSize").value,espaco:el("signal").value||undefined});
    const box=el("lutOut");box.replaceChildren();
    const d=document.createElement("div");d.append(r.planos+" LUTs em ");
    const c=document.createElement("code");c.textContent=r.pasta;d.append(c);box.append(d);
    if(r.script){const s=document.createElement("div");s.append("No Resolve: Workspace > Console > Py3, e cole ");
      const k=document.createElement("code");k.textContent='exec(open(r"'+r.script+'", encoding="utf8").read())';s.append(k);box.append(s);}
    for(const a of r.avisos.concat(r.recusados.map(x=>"Recusado "+x.video+": "+x.motivo))){const p=document.createElement("div");p.className="muted";p.textContent=a;box.append(p);}
    filmBusy(false,"Pacote para o "+(alvo==="resolve"?"Resolve":"Premiere")+" gravado: "+r.planos+" planos"+(r.recusados.length?", "+r.recusados.length+" vídeos recusados":"")+".");
  }catch(e){filmBusy(false,"Pacote recusado: "+e.message);}
}
// Render do filme: roda no servidor; o painel só acompanha e continua livre para editar.
const CODEC_NAMES={prores:"ProRes 422 HQ (.mov)",dnxhr:"DNxHR HQX (.mov)","h264-10":"H.264 10 bits (.mp4)",ffv1:"FFV1 sem perda (.mkv)"};
const FILM_STEPS={luts:"gerando as LUTs",render:"renderizando",conferir:"conferindo o arquivo"};
const seconds=s=>s<90?Math.round(s)+" s":Math.round(s/60)+" min";
function gaps(r){
  const n=(r.sem_receita||[]).reduce((t,s)=>t+s.ultimo-s.primeiro+1,0);
  return n?" Atenção: "+n+" quadros sem receita saem sem look ("+r.sem_receita.slice(0,4).map(s=>s.primeiro+"–"+s.ultimo).join(", ")+(r.sem_receita.length>4?"…":"")+").":"";
}
function filmRendering(on){
  film.rendering=on;
  el("filmProgress").hidden=el("stopFilm").hidden=!on; el("stopFilm").disabled=false;
  el("renderFilm").disabled=on||film.busy;
  if(on)el("filmRow").hidden=false;
}
async function watchFilm(){
  filmRendering(true);
  let since=null, first=0, r;
  for(;;){
    try{r=await api("/api/filme");}catch(e){r={estado:"falhou",erro:e.message};}
    if(r.estado!=="rodando")break;
    const p=el("filmProgress");
    if(r.etapa==="render"&&r.total){
      if(since===null){since=performance.now();first=r.feito;}
      const rate=(r.feito-first)/((performance.now()-since)/1000);
      p.value=r.feito/r.total;
      el("filmState").textContent=r.arquivo+": quadro "+r.feito+" de "+r.total+(rate>0?" · faltam "+seconds((r.total-r.feito)/rate):"");
    }else{
      if(r.etapa==="conferir")p.removeAttribute("value"); else p.value=0;
      el("filmState").textContent=r.arquivo+": "+FILM_STEPS[r.etapa]+(r.etapa==="luts"&&r.total?" "+(r.feito+1)+" de "+r.total:"")+"…";
    }
    await new Promise(ok=>setTimeout(ok,500));
  }
  filmRendering(false);
  el("filmState").textContent="";
  if(r.estado==="pronto"){
    const box=el("lutOut"), d=document.createElement("div"), c=document.createElement("code");
    box.replaceChildren(); c.textContent=r.saida; d.append("Filme: ",c); box.append(d);
    el("status").textContent="Filme renderizado em "+seconds(r.tempo_s)+": "+r.quadros+" quadros, "+(r.bytes/1e6).toFixed(r.bytes<1e7?1:0).replace(".",",")+" MB, na pasta do filme."+gaps(r);
  }else if(r.estado==="cancelado")el("status").textContent="Render cancelado; nada foi gravado.";
  else if(r.estado==="falhou")el("status").textContent="Render recusado: "+r.erro;
}
el("renderFilm").onclick=async()=>{
  filmRendering(true); el("stopFilm").disabled=true;  // só há o que cancelar depois que o servidor começa
  try{
    const r=await post("/api/filme",{arquivo:film.media,codec:el("codec").value,tamanho:+el("lutSize").value,
      superbrancos:el("lutSuper").checked,espaco:el("signal").value||undefined});
    el("status").textContent="Render começado: "+r.planos+(r.planos===1?" plano":" planos")+" com receita. Você pode continuar editando; as mudanças valem para o próximo render."+gaps(r);
    watchFilm();
  }catch(e){filmRendering(false);el("status").textContent="Render recusado: "+e.message;}
};
el("stopFilm").onclick=async()=>{
  el("stopFilm").disabled=true;
  try{await post("/api/filme/cancelar",{});}catch(e){el("status").textContent="Não deu para cancelar: "+e.message;el("stopFilm").disabled=false;}
};
el("packResolve").onclick=()=>editorPack("resolve");
el("packPremiere").onclick=()=>editorPack("premiere");
async function exportLut(){
  const recipe=currentRecipe(), p=film.plano;
  filmBusy(true,"Gerando a LUT "+el("lutSize").value+"³…");
  try{
    const r=await fetch("/api/lut",{method:"POST",headers:{"Content-Type":"application/json","X-VanGogh-Token":film.token},
      body:JSON.stringify({arquivo:film.media,receita:recipe,tamanho:+el("lutSize").value,superbrancos:el("lutSuper").checked,
        plano:p?{primeiro:p.primeiro,ultimo:p.ultimo}:null,espaco:el("signal").value||undefined})});
    const j=await r.json();
    if(!r.ok)throw new Error(j.erro||("HTTP "+r.status));
    const box=el("lutOut");box.replaceChildren();
    for(const [rot,val] of [["LUT",j.lut],["Manifesto",j.manifesto],["Receita",j.receita]]){
      const d=document.createElement("div");d.append(rot+": ");const c=document.createElement("code");c.textContent=val;d.append(c);box.append(d);
    }
    const fid=j.fidelidade;
    filmBusy(false,"LUT gravada na pasta do filme ("+j.entrada+" → "+j.saida+", "+j.tamanho+"³; erro p99 "+
      (fid.p99_abs*876).toFixed(2).replace(".",",")+" códigos de 10 bits)"+(j.nao_levado.length?". Atenção: "+j.nao_levado.join("; "):"")+".");
  }catch(e){filmBusy(false,"LUT recusada: "+e.message);}
}
// Referência: um quadro graduado (ou imagem de arquivo) fixo ao lado, para casar os planos seguintes.
// refRaw: o quadro fixado antes do look e a receita dele; sem isso não há como igualar por ponto.
let refRaw=null;
function showRef(data,w,h,label,raw=null){
  refRaw=raw; stopPoints();
  const c=el("ref");c.width=w;c.height=h;
  c.getContext("2d").putImageData(new ImageData(data,w,h),0,0);
  el("refLabel").textContent="Referência: "+label;
  c.setAttribute("aria-label","Quadro de referência: "+label);
  el("refFig").hidden=false;el("viewer").classList.add("withRef");
}
el("pinRef").onclick=()=>{
  const out=new Uint8ClampedArray(input.length);
  VanGoghCor.render(input,out,currentRecipe(),{});
  showRef(out,W,H,el("scene").textContent+" com "+lookName,film.info?{px:input,w:W,h:H,transfer:VanGoghCor.transfer(),recipe:currentRecipe()}:null);
  el("status").textContent="Resultado atual fixado como referência.";
};
el("refFile").onclick=()=>el("refImg").click();
el("refImg").onchange=async()=>{
  const f=el("refImg").files[0];el("refImg").value="";if(!f)return;
  try{
    const bmp=await createImageBitmap(f,{colorSpaceConversion:"none"});
    const s=Math.min(1,MAX_LADO/Math.max(bmp.width,bmp.height));
    const w=Math.max(1,Math.round(bmp.width*s)),h=Math.max(1,Math.round(bmp.height*s));
    const t=document.createElement("canvas");t.width=w;t.height=h;t.getContext("2d").drawImage(bmp,0,0,w,h);bmp.close&&bmp.close();
    showRef(t.getContext("2d").getImageData(0,0,w,h).data,w,h,f.name);
  }catch(e){el("status").textContent="Referência recusada: "+e.message;}
};
// Clonar (Fase C): as imagens são reduzidas aqui e o servidor local estima a receita com curvas.
const CLONE_SIDE=128, CLONE_MAX=15;
async function shrink(file){
  const bmp=await createImageBitmap(file,{colorSpaceConversion:"none"});
  const s=Math.min(1,CLONE_SIDE/Math.max(bmp.width,bmp.height));
  const w=Math.max(1,Math.round(bmp.width*s)),h=Math.max(1,Math.round(bmp.height*s));
  const t=document.createElement("canvas");t.width=w;t.height=h;
  const c=t.getContext("2d");c.imageSmoothingQuality="high";c.drawImage(bmp,0,0,w,h);bmp.close&&bmp.close();
  const d=c.getImageData(0,0,w,h).data;let bin="";
  for(let i=0;i<d.length;i+=4)bin+=String.fromCharCode(d[i],d[i+1],d[i+2]);
  return {largura:w,altura:h,rgb:btoa(bin)};
}
el("cloneRefs").onclick=()=>el("cloneImgs").click();
el("cloneImgs").onchange=async()=>{
  const files=[...el("cloneImgs").files];el("cloneImgs").value="";
  if(!files.length||!film.media)return;
  if(files.length>CLONE_MAX){el("status").textContent="Escolha até "+CLONE_MAX+" imagens de referência.";return;}
  filmBusy(true,"Estimando o look de "+files.length+(files.length>1?" imagens…":" imagem…"));
  try{
    const referencias=[];for(const f of files)referencias.push(await shrink(f));
    // Com planos separados, o look nasce do filme inteiro (um quadro por plano), não só do plano aberto.
    const r=await post("/api/clonar",{arquivo:film.media,referencias,
      planos:film.planos?film.planos.map(p=>({primeiro:p.primeiro,ultimo:p.ultimo})):undefined,espaco:el("signal").value||undefined});
    openRecipe(JSON.stringify(r.receita));
    filmBusy(false,"Look estimado: "+r.quadros_referencia+(r.quadros_referencia>1?" imagens":" imagem")+" de referência, "+r.quadros_origem+
      " quadros do vídeo. É um ponto de partida: ajuste e confira a pele antes de guardar nos planos."+
      (r.avisos.length?" Atenção: "+r.avisos.join("; ")+".":""));
  }catch(e){filmBusy(false,"Clonagem recusada: "+e.message);}
};
// Igualar por ponto: a mesma superfície na referência e no plano aberto. Cada par novo entra na
// média; trocar de plano ou de referência recomeça. A receita só é guardada em "Guardar no plano".
const points={on:false,ref:null,pairs:[]};
function stopPoints(clear=true){
  points.on=false;points.ref=null;if(clear)points.pairs=[];
  el("matchPoint").setAttribute("aria-pressed","false");
  el("ref").classList.remove("picking");el("frame").classList.remove("picking");
}
// Média 11×11 do material original, em luz linear.
function samplePoint(px,w,h,transfer,e,canvas){
  const r=canvas.getBoundingClientRect(), x=Math.floor((e.clientX-r.left)/r.width*w), y=Math.floor((e.clientY-r.top)/r.height*h);
  const before=VanGoghCor.transfer(), sum=[0,0,0]; let n=0;
  VanGoghCor.setTransfer(transfer);
  for(let j=Math.max(0,y-5);j<=Math.min(h-1,y+5);j++)for(let i=Math.max(0,x-5);i<=Math.min(w-1,x+5);i++){
    const o=4*(j*w+i);for(let k=0;k<3;k++)sum[k]+=VanGoghCor.decode(px[o+k]/255);n++;
  }
  VanGoghCor.setTransfer(before);
  return sum.map(v=>Math.min(1,Math.max(0,v/n)));
}
el("matchPoint").onclick=()=>{
  if(points.on){stopPoints(false);el("status").textContent="Igualar por ponto cancelado.";return;}
  if(!refRaw||el("refFig").hidden){el("status").textContent="Primeiro abra o plano de referência, com o look pronto, e clique em Fixar como referência.";return;}
  pickingWhite=false;picking=-1;el("whitePick").setAttribute("aria-pressed","false");renderLayers();
  points.on=true;points.ref=null;
  el("matchPoint").setAttribute("aria-pressed","true");el("ref").classList.add("picking");
  el("status").textContent=(points.pairs.length?"Mais uma superfície: ":"")+"clique nela na imagem de referência, à direita. Prefira a pele, a roupa ou a parede junto do personagem.";
};
el("ref").onclick=e=>{
  if(!points.on)return;
  points.ref=samplePoint(refRaw.px,refRaw.w,refRaw.h,refRaw.transfer,e,el("ref"));
  el("ref").classList.remove("picking");el("frame").classList.add("picking");
  el("status").textContent="Agora clique na mesma superfície no plano aberto, à esquerda.";
};
el("frame").addEventListener("click",async e=>{
  if(!points.on||!points.ref)return;
  const pairs=[...points.pairs,[points.ref,samplePoint(input,W,H,VanGoghCor.transfer(),e,el("source"))]], px=input;
  stopPoints(false);
  filmBusy(true,"Igualando pelo ponto…");
  try{
    const r=await post("/api/pontos",{pares:pairs,receita:refRaw.recipe});
    if(px!==input){filmBusy(false,"O quadro mudou durante a conta; nada foi alterado.");return;}
    openRecipe(JSON.stringify(r.receita)); points.pairs=pairs;
    filmBusy(false,"Igualado por "+pairs.length+(pairs.length>1?" pontos: ":" ponto: ")+describeMatch(r)+". Confira o resto do quadro e clique em Guardar no plano, ou em Igualar por ponto para somar outra superfície.");
  }catch(err){filmBusy(false,"Ponto recusado: "+err.message);}
});
el("refClear").onclick=()=>{refRaw=null;stopPoints();el("refFig").hidden=true;el("viewer").classList.remove("withRef");el("status").textContent="Referência removida.";};
startFilm();
