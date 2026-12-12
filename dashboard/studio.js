// SPDX-License-Identifier: Apache-2.0
"use strict";
const el = id => document.getElementById(id);
const [W, H] = [960, 540];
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
const input=src.getImageData(0,0,W,H).data;
const frame=dst.createImageData(W,H);
const keys=["ev","power","sat"];
// Os valores exatos ficam no estado. O controle deslizante arredonda ao passo
// de 0,01; uma receita importada precisa ser reproduzida sem esse arredondamento.
const state={ev:0,power:1,sat:1};
const params=()=>keys.map(k=>state[k]);
const RANGES={ev:[-2,2],power:[.5,1.5],sat:[0,2]};
let lookName="Ajuste do painel";
const looks=[["Neutro",0,1,1],["Sol de trigo",-.45,1.12,.97],["Bruma",.31,.8,.64],["Prata",-.2,1.21,0]];
function linear(i){
  const x=i/255;
  return x<=.04045?x/12.92:((x+.055)/1.055)**2.4;
}
function encode(v){
  return Math.round(255*(v<=.0031308?12.92*v:1.055*v**(1/2.4)-.055));
}
function transform(rgb,[ev,p,s]){
  const [r,g,b]=rgb.map(x=>.18*2**ev*(linear(x)/.18)**p);
  const y=.2126*r+.7152*g+.0722*b;
  return [r,g,b].map(c=>encode(y+s*(c-y)));
}
function draw(){
  const values=params(), [ev,p,s]=values;
  const table=Array.from({length:256},(_,i)=>.18*2**ev*(linear(i)/.18)**p);
  const hist=Array.from({length:3},()=>new Uint32Array(256));
  let clipped=0;
  for(let i=0;i<input.length;i+=4){
    const r=table[input[i]],g=table[input[i+1]],b=table[input[i+2]];
    const y=.2126*r+.7152*g+.0722*b;
    let outside=false;
    for(let k=0;k<3;k++){
      const v=y+s*(table[input[i+k]]-y);
      if(v< -1e-10||v>1+1e-10)outside=true;
      frame.data[i+k]=encode(v);
      hist[k][frame.data[i+k]]++;
    }
    if(outside)clipped++;
    frame.data[i+3]=255;
  }
  dst.putImageData(frame,0,0);
  const chart=el("hist").getContext("2d");
  chart.clearRect(0,0,512,175);
  chart.globalCompositeOperation="screen";
  const peak=Math.log1p(Math.max(...hist.flatMap(a=>Array.from(a))));
  hist.forEach((bins,k)=>{
    chart.fillStyle=["#f3535bba","#42d084ba","#568dffba"][k];
    bins.forEach((n,i)=>chart.fillRect(2*i,175,2,-165*Math.log1p(n)/peak));
  });
  el("clip").textContent=(100*clipped/(W*H)).toFixed(2).replace(".",",")+"% dos pixels fora da faixa antes do recorte.";
  keys.forEach((k,i)=>el(k+"Val").textContent=values[i].toFixed(2).replace(".",",")+(i?"":" EV"));
  [...el("presets").children].forEach((btn,i)=>{
    btn.setAttribute("aria-pressed",String(values.every((v,k)=>v===looks[i][k+1])));
  });
}
function setParams(values){
  keys.forEach((k,i)=>{state[k]=values[i];el(k).value=values[i];});
}
function choose(look){
  setParams(look.slice(1));
  lookName=look[0];
  draw();
  el("status").textContent="Visual selecionado · "+look[0];
}
looks.forEach(look=>{
  const btn=document.createElement("button"), strip=document.createElement("div");
  strip.className="strip";
  for(const color of [[23,46,48],[57,94,121],[145,183,195],[238,194,138],[209,152,55],[135,69,50]]){
    const swatch=document.createElement("span");
    swatch.style.background="rgb("+transform(color,look.slice(1)).join(",")+")";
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
keys.forEach(k=>el(k).oninput=()=>{
  state[k]=Number(el(k).value);
  lookName="Ajuste do painel";
  el("status").textContent="";
  cancelAnimationFrame(pending);
  pending=requestAnimationFrame(draw);
});
el("reset").onclick=()=>choose(looks[0]);
const Rc=window.VanGoghReceita;
function slug(text){
  const s=text.normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase().replace(/[^a-z0-9]+/g,"-").replace(/^-+|-+$/g,"");
  return s.slice(0,64)||"painel";
}
function currentRecipe(){
  const [ev,power,amount]=params();
  return Rc.validate({schema:Rc.SCHEMA,id:slug(lookName),name:lookName,revision:1,
    domain:{input:{...Rc.DOMAIN},output:{...Rc.DOMAIN}},
    operations:[{op:"contrast",power,pivot:.18},{op:"exposure",ev},{op:"saturation",amount}],
    provenance:{generator:"vangogh painel"}});
}
// O painel só representa contraste (pivô 0,18) -> exposição -> saturação, ativos,
// com intensidade 1 e dentro das faixas dos controles. O resto é recusado, nunca ajustado.
function toPanel(rec){
  const problems=[], v={ev:0,power:1,sat:1};
  const order=["contrast","exposure","saturation"];
  const used=rec.operations.map(o=>o.op);
  if(used.join()!==order.filter(o=>used.includes(o)).join())problems.push("ordem "+used.join(" → ")+" difere da ordem do painel");
  if(rec.intensity!==1)problems.push("intensidade "+rec.intensity+" (o painel ainda não tem esse controle)");
  for(const op of rec.operations){
    if(!op.enabled){problems.push(op.op+" desligada");continue;}
    if(op.op==="contrast"){if(op.pivot!==.18)problems.push("pivô "+op.pivot);v.power=op.power;}
    if(op.op==="exposure")v.ev=op.ev;
    if(op.op==="saturation")v.sat=op.amount;
  }
  for(const k of keys){const [lo,hi]=RANGES[k];if(v[k]<lo||v[k]>hi)problems.push(k+" = "+v[k]+" fora de ["+lo+", "+hi+"]");}
  return {values:[v.ev,v.power,v.sat],problems};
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
  if(problems.length){el("status").textContent="Receita válida, mas o painel não a representa sem perda: "+problems.join("; ")+".";return;}
  setParams(values);
  lookName=rec.name;
  draw();
  el("status").textContent="Receita aberta · "+rec.name+" (revisão "+rec.revision+")."+note;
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
  el("status").textContent="Download da receita v1 solicitado.";
};
choose(looks[1]);
split();
