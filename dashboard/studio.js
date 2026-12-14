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
let input=src.getImageData(0,0,W,H).data;
let frame=dst.createImageData(W,H);
const synthetic={data:input,w:W,h:H};
const keys=["ev","power","sat","intensity"];
// Os valores exatos ficam no estado. O controle deslizante arredonda ao passo
// de 0,01; uma receita importada precisa ser reproduzida sem esse arredondamento.
const state={ev:0,power:1,sat:1,intensity:1};
const params=()=>keys.map(k=>state[k]);
const RANGES={ev:[-2,2],power:[.5,1.5],sat:[0,2],intensity:[0,1]};
let lookName="Ajuste do painel";
// Receita aberta que os controles não representam (v2 a v4, ou v1 fora das faixas): é
// desenhada exatamente como está, os controles ficam travados e "Baixar" devolve os mesmos bytes canônicos.
let opened=null;
const NOMES_OP={contrast:"contraste",exposure:"exposição",saturation:"saturação",white_balance:"balanço de branco",
  cdl:"ASC CDL",curves:"curvas",hue_curves:"curvas de matiz",secondary:"secundárias"};
function lockControls(rec){
  opened=rec;
  keys.forEach(k=>{el(k).disabled=Boolean(rec);});
  el("viewing").hidden=!rec;
  if(rec){
    el("viewing").textContent="Visualização exata · "+rec.schema.replace("vangogh.recipe/","receita v")+" · "+
      rec.operations.filter(o=>o.enabled).map(o=>NOMES_OP[o.op]||o.op).join(" → ")+
      ". Os controles editam só contraste, exposição e saturação: escolha um visual ou Zerar para voltar a editar.";
  }
}
const looks=[["Neutro",0,1,1,1],["Sol de trigo",-.45,1.12,.97,1],["Bruma",.31,.8,.64,1],["Prata",-.2,1.21,0,1]];
function draw(){
  const values=params();
  const t0=performance.now();
  const {outside,hist}=VanGoghCor.render(input,frame.data,currentRecipe());
  dst.putImageData(frame,0,0);
  const ms=performance.now()-t0;
  const chart=el("hist").getContext("2d");
  chart.clearRect(0,0,512,175);
  chart.globalCompositeOperation="screen";
  const peak=Math.log1p(Math.max(...hist.flatMap(a=>Array.from(a))));
  hist.forEach((bins,k)=>{
    chart.fillStyle=["#f3535bba","#42d084ba","#568dffba"][k];
    bins.forEach((n,i)=>chart.fillRect(2*i,175,2,-165*Math.log1p(n)/peak));
  });
  el("clip").textContent=(100*outside/(W*H)).toFixed(2).replace(".",",")+"% dos pixels fora da faixa antes do recorte · "+
    Math.round(ms)+" ms para "+W+" × "+H+".";
  keys.forEach((k,i)=>el(k+"Val").textContent=opened?(k==="intensity"?Math.round(opened.intensity*100)+"%":"—"):k==="intensity"?Math.round(values[i]*100)+"%":
    values[i].toFixed(2).replace(".",",")+(i?"":" EV"));
  [...el("presets").children].forEach((btn,i)=>{
    btn.setAttribute("aria-pressed",String(!opened&&values.every((v,k)=>v===looks[i][k+1])));
  });
  document.body.dataset.rendered=String(Number(document.body.dataset.rendered||0)+1);
}
function setParams(values){
  keys.forEach((k,i)=>{state[k]=values[i];el(k).value=values[i];});
}
function choose(look){
  lockControls(null);
  setParams(look.slice(1));
  lookName=look[0];
  draw();
  commit("Visual "+look[0]);
  el("status").textContent="Visual selecionado · "+look[0];
}
looks.forEach(look=>{
  const btn=document.createElement("button"), strip=document.createElement("div");
  strip.className="strip";
  for(const color of [[23,46,48],[57,94,121],[145,183,195],[238,194,138],[209,152,55],[135,69,50]]){
    const swatch=document.createElement("span");
    const [ev,power,amount]=look.slice(1), px=new Uint8ClampedArray(4);
    VanGoghCor.render(Uint8ClampedArray.from([...color,255]),px,recipeFrom(look[0],ev,power,amount,1));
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
let pending;
keys.forEach(k=>{
  el(k).oninput=()=>{
    state[k]=Number(el(k).value);
    lookName="Ajuste do painel";
    el("status").textContent="";
    cancelAnimationFrame(pending);
    pending=requestAnimationFrame(draw);
  };
  // Uma revisão por gesto concluído (soltar o controle ou cada tecla), não por quadro.
  el(k).onchange=()=>commit("Ajuste de "+el(k).labels[0].firstChild.textContent.trim());
});
el("reset").onclick=()=>choose(looks[0]);
function slug(text){
  const s=text.normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase().replace(/[^a-z0-9]+/g,"-").replace(/^-+|-+$/g,"");
  return s.slice(0,64)||"painel";
}
function recipeFrom(name,ev,power,amount,intensity){
  return Rc.validate({schema:Rc.SCHEMA,id:slug(name),name,revision:1,
    domain:{input:{...Rc.DOMAIN},output:{...Rc.DOMAIN}},
    operations:[{op:"contrast",power,pivot:.18},{op:"exposure",ev},{op:"saturation",amount}],
    intensity,provenance:{generator:"vangogh painel"}});
}
function currentRecipe(){
  if(opened)return opened;
  const [ev,power,amount,intensity]=params();
  return recipeFrom(lookName,ev,power,amount,intensity);
}
// O painel só representa contraste (pivô 0,18) -> exposição -> saturação, ativos,
// com intensidade 1 e dentro das faixas dos controles. O resto é recusado, nunca ajustado.
function toPanel(rec){
  const problems=[], v={ev:0,power:1,sat:1,intensity:rec.intensity};
  if(rec.schema!==Rc.SCHEMA)problems.push(rec.schema.replace("vangogh.recipe/","receita v")+" tem operações que os controles não têm");
  const order=["contrast","exposure","saturation"];
  const used=rec.operations.map(o=>o.op);
  if(used.join()!==order.filter(o=>used.includes(o)).join())problems.push("ordem "+used.join(" → ")+" difere da ordem do painel");
  for(const op of rec.operations){
    if(!op.enabled){problems.push(op.op+" desligada");continue;}
    if(op.op==="contrast"){if(op.pivot!==.18)problems.push("pivô "+op.pivot);v.power=op.power;}
    if(op.op==="exposure")v.ev=op.ev;
    if(op.op==="saturation")v.sat=op.amount;
    if(!order.includes(op.op))problems.push(op.op);
  }
  for(const k of keys){const [lo,hi]=RANGES[k];if(v[k]<lo||v[k]>hi)problems.push(k+" = "+v[k]+" fora de ["+lo+", "+hi+"]");}
  return {values:[v.ev,v.power,v.sat,v.intensity],problems};
}
function openRecipe(text,fileName){
  let rec,note="";
  try{
    const doc=Rc.parseStrict(text);
    if(doc&&doc.schema===Rc.PREVIEW){rec=Rc.migratePreview0(doc,"preview","Receita do painel");note=" Migrada de vangogh.preview/0.";}
    else rec=Rc.validate(doc);
  }catch(err){
    el("status").textContent="Receita recusada: "+(err.errors?err.errors.join("; "):err.message);
    return;
  }
  const {values,problems}=toPanel(rec);
  lookName=rec.name;
  if(problems.length){
    lockControls(rec);
    draw();
    commit("Receita "+rec.name);
    el("status").textContent="Receita aberta para visualização exata · "+rec.name+" ("+problems.join("; ")+")."+note;
    return;
  }
  lockControls(null);
  setParams(values);
  draw();
  commit("Receita "+rec.name);
  el("status").textContent="Receita aberta · "+rec.name+" (revisão "+rec.revision+" do arquivo)."+note;
}
el("open").onclick=()=>el("file").click();
el("file").onchange=async()=>{
  const f=el("file").files[0];
  el("file").value="";
  if(!f)return;
  if(f.size>65536){el("status").textContent="Receita recusada: arquivo maior que 64 KB.";return;}
  openRecipe(await f.text(),f.name);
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
// Histórico: mesma regra de vangogh.pilha.Historico. Desfazer restaura os valores exatos.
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
  const {values,problems}=toPanel(entry.recipe);
  if(problems.length)lockControls(entry.recipe);
  else{lockControls(null);setParams(values);}
  lookName=entry.recipe.name;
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
function useImage(data,w,h,label){
  [W,H]=[w,h];
  for(const c of [el("source"),el("result")]){c.width=w;c.height=h;}
  src.putImageData(new ImageData(new Uint8ClampedArray(data),w,h),0,0);
  input=data;
  frame=dst.createImageData(w,h);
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
  useImage(ctx.getImageData(0,0,w,h).data,w,h,"Imagem local");
  el("scene").textContent=file.name;
  el("source").setAttribute("aria-label","Imagem local "+file.name);
  el("status").textContent="Imagem aberta localmente · "+file.name+(s<1?" · reduzida para a prévia":"")+
    ". Tratada como sRGB de 8 bits; perfil ICC ignorado; nada é enviado.";
}
el("openImg").onclick=()=>el("img").click();
el("img").onchange=()=>{const f=el("img").files[0];el("img").value="";if(f)openImage(f);};
el("synthetic").onclick=()=>{
  useImage(synthetic.data,synthetic.w,synthetic.h,"Cena sintética");
  el("scene").textContent="Fim de tarde em Arles";
  el("source").setAttribute("aria-label","Sol baixo entre colinas, ciprestes e um campo florido");
  el("status").textContent="Cena sintética restaurada.";
};
choose(looks[1]);
history=new VanGoghHistorico.History(currentRecipe(),"Visual Sol de trigo");
showHistory();
split();
