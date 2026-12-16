// All artwork is drawn at the same low resolution, including roster portraits.
const $ = id => document.getElementById(id);
const floor = $("floor"), bg = document.createElement("canvas");
bg.width = floor.width; bg.height = floor.height;
let ctx = bg.getContext("2d");
let seed = 59;
function rnd(n){ seed=(1664525*seed+1013904223)>>>0;return Math.floor(seed*n/4294967296) }
function r(x,y,w,h,c){ctx.fillStyle=c;ctx.fillRect(Math.round(x),Math.round(y),w,h)}
const ink="#242039", pine="#247374", mint="#81e9ae", wood="#b86258", peach="#ffb57d";
function box(x,y,w,h,body,top){
  r(x-1,y-1,w+2,h+2,ink);r(x,y,w,h,body);r(x,y,w,2,top);
}
function plant(x,y,size=1){
  r(x-11,y-3,24,5,"#25163065");
  box(x-6,y-12,12,12,"#c96359",peach);r(x-4,y-8,3,7,"#ff9670");
  r(x-8,y-13,16,4,"#ffbf7e");
  for(let i=0;i<7;i++){
    const dx=(i%2?-1:1)*Math.floor(i/2)*size, dy=-13-(7-i)*size;
    r(x+dx,y+dy,2,-dy-13,pine);
    r(x+2*dx-4,y+dy-5,8,7,"#195663");
    r(x+2*dx-3,y+dy-7,6,6,i%2?"#40ac8b":"#399589");
    r(x+2*dx-2,y+dy-7,3,2,i%2?mint:"#b4e690");
  }
}
function shelves(x,y,w){
  box(x,y,w,52,"#65394d","#e5816b");
  for(let a=0;a<3;a++){
    let yy=y+16+16*a;
    r(x+2,yy-14,w-4,14,"#392943");
    for(let b=4;b<w-6;b+=5){
      let h=6+rnd(7);
      r(x+b,yy-h,4,h,["#7492c9","#b05c78","#ff9c6a","#5ab496","#9468b4"][rnd(5)]);
      r(x+b,yy-h+2,3,1,"#ffdaa8");
    }
    r(x,yy,w,2,"#c56e62");
  }
}
let night = true;
const rise = 28;
function glow(x,y,radius,color){
  const light=ctx.createRadialGradient(x,y,1,x,y,radius);
  light.addColorStop(0,color);light.addColorStop(1,color.slice(0,7)+"00");
  r(x-radius,y-radius,2*radius,2*radius,light);
}
function skyline(){
  const g=ctx.createLinearGradient(0,-rise,0,66);
  const sky=night?["#0c153e","#303881","#884bbc","#ed69a5"]:["#41429a","#ad74d5","#ff9098","#ffdb96"];
  sky.forEach((c,i)=>g.addColorStop(i/3,c));
  r(0,-rise,480,100,g);
  for(let i=0;i<130;i++){
    let x=rnd(480),y=rnd(50)-rise;
    r(x,y,1,1,night?"#b4ecfe":"#ffd6ae");
    if(i%18===1){r(x-1,y,3,1,"#e4faff");r(x,y-1,1,3,"#e4faff")}
  }
  glow(338,2,43,night?"#68dbffaa":"#ffba80dd");
  for(let j=-13;j<=13;j++){
    const w=Math.round(Math.sqrt(180-j*j));
    r(338-w,2+j,w*2,1,night?"#c7fcff":"#fff7cf");
  }
  for(let i=0;i<24;i++){
    let x=rnd(480), y=rnd(42)-15;
    r(x,y,12+rnd(45),1,"#ffbad457");r(x+6,y-2,14,2,"#ffb39c33");
  }
  for(let d=0;d<3;d++){
    for(let x=0;x<480;){
      const w=10+rnd(18),y=1+d*16+rnd(23);
      const c=(night?["#474998","#23316d","#161f49"]:["#ac628c","#765091","#433975"])[d];
      r(x,y,w,70-y,c);r(x+2,y-3,6,3,c);r(x,y,2,64-y,"#bea8fe55");
      if(!rnd(3)){r(x+5,y-11,1,9,c);r(x+5,y-12,1,1,"#ff91b5")}
      const hue=["#7eeaff","#ffc784","#ffa6c8","#798dfa"][rnd(4)];
      for(let j=y+3;j<59;j+=4)for(let k=x+3;k<x+w-2;k+=4)
        if(rnd(2))r(k,j,2,1,hue);
      if(d===1&&w>16){r(x+2,y+2,1,25,hue);r(x+4,y+2,1,25,hue)}
      x+=w+1;
    }
  }
  // Observatory spire and suspension bridge, behind the elevated railway.
  const pink=night?"#ff86c9":"#ffbf90";
  r(92,-17,1,52,pink);r(90,-5,5,50,"#1d224b");
  for(let k=0;k<14;k++){
    r(84-k,46-k*2,1+k,2,"#29305e");r(100,46-k*2,1+k,2,"#29305e");
    r(79+k,46-k*2,2,2,pink);r(105-k,46-k*2,2,2,pink);
  }
  for(const y of [5,17]){box(84,y,17,5,"#33265b",pink);r(86,y+3,13,1,mint)}
  glow(92,-15,6,"#ff669999");
  for(const x of [287,374]){
    r(x,16,3,33,"#27264e");r(x,16,1,33,pink);
    for(let i=0;i<43;i++){
      const y=18+Math.round(Math.sqrt(i/42)*21);
      for(const side of [-1,1]){
        r(x+side*i,y,2,1,pink);
        if(i%5===0)r(x+side*i,y,1,47-y,"#feb2da88");
      }
    }
  }
  r(0,46,480,4,"#252349");r(0,46,480,1,"#f594b1");
  r(0,62,480,4,"#111833");r(0,63,480,1,"#a795e6");
}
function transit(t){
  // Clip moving lights to the two unobstructed sections of glass.
  ctx.save();ctx.beginPath();
  ctx.rect(56,-22,141,88);ctx.rect(283,-22,141,88);ctx.clip();
  const x= Math.floor((t*32+310)%760)-174;
  for(let n=0;n<3;n++){
    const a=x+n*46;
    box(a,51,44,10,"#6a79c8","#88e8ff");
    r(a,54,44,5,"#171c45");r(a,60,44,1,"#ffa2c9");
    for(let k=0;k<6;k++) r(a+3+k*7,55,4,3,k===2?"#82d2e8":"#ffe6b4");
  }
  glow(x+137,58,8,"#9fe7ffaa");
  if(night)for(let i=1;i<200;i++){
    const y=(i*89+Math.floor(t*(47+i%25)))%103-33;
    const px=(i*233-Math.floor(y*.33))%480;
    r(px,y,1,3,"#b6dbff54");r(px-1,y+3,1,2,"#b6dbff44");
  }
  for(let j=0;j<480;j+=40){
    r(j,-22,3,88,"#171c39");r(j+3,-22,1,88,"#8874c1");
    r(j+4,-22,1,88,"#121334");
  }
  ctx.restore();
}
function neon(){
  const letters=[
    ["01110","11011","11011","11111","11011","11011","11011"],
    ["11000","11000","11000","11000","11000","11000","11111"],
    ["11011","11011","11011","11011","11011","01010","00100"],
    ["11111","11000","11000","11110","11000","11000","11111"],
    ["01110","11011","11011","11011","11011","11011","01110"]
  ];
  box(200,-9,80,27,"#23203f","#605187");
  r(203,14,74,1,"#7557c7");
  glow(240,3,40,"#3ce1ed44");
  letters.forEach((letter,i)=>letter.forEach((line,j)=>{
    for(let k=0;k<5;k++)if(line[k]==="1"){
      const x=207+i*14+k*2;
      r(x,-2+2*j,2,2,"#28baef"); r(x,-3+2*j,2,2,"#86ffe3");
    }
  }));
}
function room(){
  seed=59+page;
  if(isometric){isoRoom();return}
  ctx.setTransform(1,0,0,1,0,rise);
  skyline();
  r(0,-rise,480,6,ink);r(0,-23,480,1,"#685986");
  for(const x of [0,40,440,478])r(x,-22,3,90,ink);
  for(const x of [198,276]){
    r(x,-22,6,98,"#2c2647");r(x,-22,1,98,"#73618d");
  }
  neon();
  r(0,66,480,19,ink);r(0,67,480,3,"#a66672");r(0,71,480,10,"#4d3956");
  for(let y=85;y<292;y+=9){
    r(0,y,480,9,"#693d51");
    for(let x=-rnd(50);x<480;x+=53){
      r(x,y,52,8,["#a55d58","#995654","#ac665e","#a56160"][rnd(4)]);
      r(x,y,52,1,"#ed99734d");r(x+4,y+3,rnd(42),1,"#75415777");r(x+9,y+6,10,1,"#ffb78947");
    }
  }
  for(let y=85;y<175;y++)for(let x=10;x<480;x+=80)
    r(x-Math.floor((y-85)/2),y,56,1,"rgba(255,182,117,"+(175-y)/420+")");
  if(page%2){
    // The upper loft has a glass-tile floor and brass inlays.
    for(let y=85;y<292;y+=18)for(let x=0;x<480;x+=32){
      r(x,y,32,18,"#3d3856");r(x+1,y+1,31,17,rnd(2)?"#546087":"#505984");
      r(x+1,y+1,30,1,"#8181a4");r(x+2,y+2,1,14,"#656a99");
      r(x+3,y+3,9,1,"#6b80a5");r(x+3,y+4,5,1,"#6b80a5");
      r(x,y,2,2,peach);
    }
    for(const y of [86,166,182,282])r(0,y,480,1,"#ecc89b");
  }
  shelves(4,36,51);shelves(425,36,51);
  plant(21,34,1); plant(460,34,1);
  // Task board and the two pendant lights.
  box(198,24,84,54,"#744558",peach);box(202,28,76,45,"#eab791","#ffe5ae");
  for(let col=0;col<3;col++){
    r(207+col*24,33,16,2,"#945d67");
    for(let i=0;i<6-col;i++){
      let x=206+col*24+10*(i%2),y=39+10*Math.floor(i/2);
      r(x+1,y+1,8,8,"#a76c64");r(x,y,8,8,["#ff8783","#faf49c",mint][col]);r(x+2,y+3,4,1,"#62365866");
    }
  }
  for(const x of [154,372]){
    r(x-1,-23,2,50,ink);box(x-5,24,10,5,"#463955","#716081");box(x-10,28,20,5,ink,"#514369");
    r(x-8,33,16,2,"#ffb364");r(x-3,34,6,3,"#ffeaaa");
    for(let j=0;j<20;j++)r(x-10-j,35+j,20+2*j,1,"rgba(255,191,111,"+(20-j)/90+")");
  }
  plant(68,85,2);plant(410,85,2);
  // Rugs with woven edges.
  for(const y of [94,193])for(const x of [84,240,396]){
    let blue=page%2?x!==240:x===240;
    r(x-62,y,124,59,ink);r(x-61,y+1,122,57,blue?"#34606c":"#573f69");
    r(x-58,y+4,116,51,blue?"#539597":"#9d6899");
    r(x-57,y+5,114,49,blue?"#385664":"#644976");
    for(let j=3;j<57;j+=4){
      r(x-64,y+j,3,2,"#fdc690");r(x+61,y+j,3,2,"#fdc690");
    }
  }
  // Record console, coffee bar, couches and a sleeping cat.
  for(const x of [5,447]){
    box(x,143,28,44,"#713e50","#d8725c");r(x,143,28,16,peach);
    box(x+3,161,22,10,"#93545a","#c47662");r(x+11,164,6,2,peach);
    box(x+3,173,22,10,"#93545a","#c47662");r(x+11,176,6,2,peach);
  }
  box(451,132,18,23,"#48334a","#ccae96");r(454,137,12,3,ink);r(456,146,7,7,"#fff0c1");
  plant(18,154,2);
  for (const x of [137,293]){
    box(x,257,50,24,"#a94b56","#fd9972");box(x+4,264,42,12,"#ce5960","#ef7866");
    for(const a of [0,42])box(x+a,264,8,15,"#a74753","#ee745e");
    box(x+10,260,11,10,"#ffa06a","#ffd483");
  }
  for(const x of [16,119,361,464])plant(x,279,2);
  box(222,265,36,13,"#96505a","#df7762");r(222,265,36,8,peach);
  r(230,260,17,10,"#e58b50");r(228,260,9,10,"#ffbe70");r(228,258,2,3,ink);r(235,258,2,3,ink);
  r(229,264,2,1,ink);r(234,264,2,1,ink);r(239,266,10,3,"#a25449");
  fixtures();
  r(0,285,480,7,ink);r(0,285,480,2,"#e59374");
}
const colors=["#69e7bb","#98abff","#f8b263","#f489ab","#be9afa","#68d5f7"];
const seats=[[240,140],[84,140],[396,140],[84,239],[240,239],[396,239]];
function display(x,y,index,active,t){
  const shade=colors[index], light=active?"#ceffed":"#a8a2cd";
  r(x,y,32,17,"#172039");r(x,y,32,2,"#394366");
  // Workstation screens • queue, editor, checklist, palette, load graph and terminal.
  if(index===0){
    for(let i=0;i<3;i++)for(let j=0;j<=2-i;j++)r(x+2+i*10,y+4+j*4,8,3,colors[(i+j)%6]);
  }else if(index===4){
    for(let i=0;i<9;i++){
      const height=3+Math.round(4*(1+Math.sin(t*2+i)));
      r(x+2+i*3,y+15-height,2,height,i%2?shade:light);
    }
  }else if(index===3){
    r(x+2,y+4,15,11,"#70539b");r(x+4,y+6,10,3,"#ffe4b9");
    for(let j=0;j<4;j++)r(x+20,y+4+j*3,9,2,colors[j]);
  }else for(let j=0;j<4;j++){
    r(x+2,y+4+j*3,3,1,shade);r(x+7+(j%2)*2,y+4+j*3,6+j*3,1,light);
    if(active)r(x+25,y+4+j*3,3,1,j===Math.floor(t*2)%4?mint:shade);
  }
}
function fixtures(){
  if(night){
    r(0,66,480,219,"#19194c66");
    for(const x of [153,374]){
      glow(x,66,76,"#ff957883"); glow(x,127,83,"#ff996944");
    }
    for(const [x,y] of seats)glow(x,y-31,67,"#04aed140");
    glow(236,273,48,"#ff8b6688");
  }
  // A pair of plant baskets suspended from the ceiling.
  for(const x of [25,452]){
    r(x,-23,1,24,"#cf9978");
    box(x-11,0,22,10,"#b45454","#ffbf90");
    for(let i=-16;i<=16;i+=4){
      const length=4+Math.abs(i);
      r(x+i,-5,2,length,"#1b6359");
      for(let j=0;j<length;j+=4)r(x+i+(j%8?1:-2),j-5,4,3,j%8?"#5bb58b":"#399a87");
    }
  }
}
function desk(x,y,i,active,t){
  r(x-45,y-10,94,12,"#21173388");
  for(const j of [-38,33])box(x+j,y-28,6,25,"#664158","#aa6263");
  box(x-43,y-38,86,24,"#874558","#f89569");r(x-43,y-36,86,17,"#d98360");r(x-43,y-20,86,2,"#ffc187");
  r(x-20,y-29,23,3,ink);r(x-11,y-36,5,7,ink);
  box(x-26,y-54,36,23,ink,"#5a5376");r(x-24,y-51,32,17,"#1b243e");
  display(x-24,y-51,i,active,t);
  if(night)glow(x-10,y-35,27,colors[i]+"3c");
  box(x-18,y-25,21,5,"#43405c","#817b98");r(x+7,y-24,4,4,ink);
  r(x+25,y-33,9,7,"#fff3d3");r(x+26,y-33,7,2,"#734550");r(x+33,y-32,3,4,"#fff3d3");
  if(i%2)plant(x-35,y-30);else {r(x-39,y-31,10,5,ink);r(x-39,y-35,10,4,colors[i])}
  box(x+18,y-16,16,12,"#423452","#615175");r(x+20,y-6,12,4,ink);
}
function meeting(x,y,t){
  // A pair of chairs, lit blueprint board, shared plan and speech bubbles.
  for(const a of [-47,29]){
    box(x+a,y-30,18,24,"#41375e","#f59c77");
    box(x+a+2,y-22,14,10,"#b05962","#ffae88");
  }
  box(x-28,y-57,56,28,"#355e88","#9de4ec");
  r(x-24,y-53,48,20,"#244368");
  for(let i=0;i<4;i++){
    const a=x-21+i*11, b=y-50+i%2*8;
    r(a+3,y-47,1,9,"#87c6ee");r(a+3,y-43,11,1,"#87c6ee");
    r(a,b,7,5,i===Math.floor(t*1.6)%4?mint:"#77a7e1");
  }
  r(x-42,y-10,84,8,"#21173388");
  box(x-38,y-32,76,23,"#8c4753","#ffd194");
  r(x-37,y-30,74,16,"#ed936f");r(x-37,y-15,74,1,"#ffc58c");
  r(x-21,y-29,42,12,"#e9fff0");r(x-19,y-27,38,8,"#6493c3");
  for(const a of [-14,-5,4,13]){
    r(x+a,y-26,3,6,"#d1fff6");r(x+a-3,y-24,7,1,"#d1fff6");
  }
  for(const side of [-1,1]){
    const a=x+side*41, b=y-45+Math.round(2*Math.sin(t*3+side));
    box(a-8,b-5,16,10,"#ffdfb4","#fff0cb");
    r(a-2,b+5,4,3,"#ffdfb4");
    for(let k=0;k<3;k++)r(a-5+4*k,b-1,2,2,Math.floor(t*3)%3===k?wood:ink);
  }
}
function workbench(x,y,type,t){
  if(type==="Test bench"){
    // The terminal sweeps through rows without implying a test result.
    box(x+14,y-53,23,17,"#213651","#659ad1");
    for(let k=0;k<3;k++){
      const line=y-49+4*k;
      r(x+17,line,3,2,colors[5]);r(x+22,line,8+k*2,2,"#48678b");
      if(Math.floor(t*2)%3===k)r(x+22,line,3+Math.floor(t*18)%10,2,"#a4f5ff");
    }
    r(x+23,y-36,4,4,ink);
  }else if(type==="Review desk"){
    box(x+16,y-53,17,20,"#fbd99d","#fff6d0");
    for(let k=0;k<5;k++)r(x+18,y-49+k*3,11-k,1,"#a7695e");
    const a=x+24+Math.round(4*Math.sin(t*2)), b=y-44+Math.round(3*Math.cos(t*2));
    for(let i=0;i<6;i++)r(a+3+i,b+3+i,3,3,ink);
    box(a-5,b-5,10,10,"#6bc6d8","#d2fbff");
    r(a-3,b-3,3,2,"#fff9e2");r(a-2,b+2,5,1,"#4487b0");
  }
}
function avatar(c,x,y,i,t,walking,working){
  const skin=["#ffbb8f","#d78965","#fcd19d","#b56d52","#ffd1a8","#ef9e79"][i];
  const hair=["#473753","#643950","#934c3d","#352238","#3e4666","#805075"][i];
  const step=Math.sin(t*13+i)>0, bob=walking&&step?1:0;
  function p(a,b,w,h,color){c.fillStyle=color;c.fillRect(x+a,y+b-bob,w,h)}
  p(-9,0,19,3,"#23193370");
  for(const a of [-6,2]){
    let dy=walking&&step===(a>0)?2:0;
    p(a,-8,5,9-dy,ink);p(a+1,-2-dy,4,2,"#f8cbac");
  }
  p(-7,-16,15,12,ink);p(-6,-15,13,9,colors[i]);p(-2,-14,4,5,"#fef5d0");p(0,-11,1,5,ink);
  for(const a of [-9,7]){
    const dy=(working||walking)&&step===(a>0)?-3:0;
    p(a,-13+dy,4,8,ink);p(a+1,-12+dy,2,4,colors[i]);p(a+1,-8+dy,2,2,skin);
  }
  p(-8,-27,17,13,ink);p(-6,-29,13,17,ink);p(-7,-25,15,10,skin);p(-5,-16,11,3,skin);
  p(-8,-27,17,5,hair);p(-6,-28,13,4,hair);p(-8,-25,3,7,hair);p(6,-25,3,6,hair);
  p(-5,-24,8,3,hair);p(-3,-27,7,1,"#ffffff55");
  if(i===1||i===5){p(-8,-28,16,5,colors[i]);p(-6,-30,12,3,colors[i]);p(-8,-24,19,2,ink)}
  if(i===3){p(-10,-29,7,7,hair);p(4,-29,7,7,hair);p(-8,-28,4,2,colors[i])}
  if(i===0||i===4){p(-10,-23,3,7,ink);p(8,-23,3,7,ink);p(-10,-22,2,5,colors[i]);p(9,-22,2,5,colors[i])}
  if(i===4){p(-7,-27,15,3,"#a279fb");p(-3,-29,7,3,"#c8acfc");p(5,-16,5,1,ink)}
  if(i===5){p(-4,-29,5,4,"#f9d999");p(-1,-13,4,4,"#ffe9a8")}
  if(i===1){p(6,-25,6,2,ink);p(-4,-13,8,3,"#5a5fb9")}
  if(i===2){p(-6,-21,13,4,ink);p(-5,-20,4,2,"#a7c6ea");p(2,-20,4,2,"#a7c6ea")}
  for(const a of [-4,3])p(a,-19,2,((t+i)%4)<.13?1:3,ink);
  p(-1,-15,3,1,"#9f4d58");
}
const labels={
  ready:"Ready",running:"Working",proposed:"Change proposed",approve:"Review approved",
  request_changes:"Changes requested",review:"Review needed",test:"Test needed",checking:"Checking",
  repair:"Repair needed",patch:"Patch ready",exhausted:"Retry limit",reserved:"Reserved",
  failed:"Failed",blocked:"Blocked",stale:"Out of date",cancelled:"Cancelled",
  "not-sent":"Not sent","combined-failure":"Integration failed",integrate:"Integration needed",
  waiting:"Waiting",unknown:"Unknown",applied:"Patch applied",reconcile:"Check application"
};
function name(row){return row.role.split("-").filter(Boolean).map(word=>word==="qa"?"QA":word[0].toUpperCase()+word.slice(1)).join(" ")}
function tint(s){
  if(["running","checking","approve","patch"].includes(s))return "#75f0c3";
  if(["reconcile","blocked","failed","exhausted","request_changes","repair","combined-failure"].includes(s))return "#ff8c91";
  if(["ready","cancelled","stale","unknown","not-sent"].includes(s))return "#abaac0";
  return "#ffbf77";
}
function node(parent,tag,text="",cls=""){
  const el=document.createElement(tag);el.className=cls;el.textContent=text;parent.append(el);return el;
}
const media=matchMedia("(prefers-reduced-motion: reduce)");
let data,people,roles,routes;
let selected=0, page=0, paused=media.matches, time=0, last=0;
let maxPage=0;
const stages=[
  ["In progress",["running","checking","reserved","waiting"],"#91b7ff"],
  ["Review & tests",["review","proposed","approve","test","integrate"],"#ffd589"],
  ["Needs attention",[],"#ff8b9b"],
  ["Delivery",["patch","applied"],"#6ce5bd"]
];
function showTasks(on){
  $("lanes").hidden=!on;
  $("studio").hidden=on;
  $("tasks").setAttribute("aria-pressed",on);
  $("map").setAttribute("aria-pressed",!on);
  $("heading").textContent=on?"Task board":"Studio floor";
  if(!on)draw(time);
}
function locateWorker(at){
  focus(at);showTasks(false);
  $("pins").children[at%6].focus();
}
function tickets(){
  const target=$("lanes");
  target.replaceChildren();
  const columns=stages.map(([title,,color])=>{
    const col=node(target,"section","","lane");
    col.style.setProperty("--accent",color);
    node(col,"h2",title);
    return col;
  });
  for(const w of data.work){
    let group=stages.findIndex(([,values])=>values.includes(w.state));
    if(group<0)group=2;
    const at=roles.get(w.role)??-1;
    const card=node(columns[group],"button","","ticket");
    node(card,"code",w.task||"Private task");
    node(card,"b",labels[w.state]);
    node(card,"small",name(w));
    card.disabled=at<0;
    if(at>=0)card.onclick=()=>locateWorker(at);
  }
  for(const lane of columns)if(lane.childElementCount===1)node(lane,"p","No tasks");
  $("tasks").textContent=(data.queue?"Assigned":"Tasks")+" · "+data.work.length;
}
function layout(iso){
  isometric=iso;
  document.querySelector(".scene").classList.toggle("iso",iso);
  $("isometric").setAttribute("aria-pressed",iso);
  $("classic").setAttribute("aria-pressed",!iso);
  showRoom(page);
}
$("isometric").onclick=()=>layout(true);
$("classic").onclick=()=>layout(false);
$("map").onclick=()=>showTasks(false);
$("tasks").onclick=()=>showTasks(true);
$("lighting").onclick=()=>{
  night=!night;
  $("lighting").textContent=night?"☾  Night":"☀  Sunset";
  $("lighting").setAttribute("aria-pressed",night);
  ctx=bg.getContext("2d");room();ctx=floor.getContext("2d");draw(time);
};
function totals(){
  tickets();
  $("logtitle").textContent=data.demo?"Example events":"Recent replies";
  $("count").textContent=maxPage?"":people.length+" members";
  const active=people.filter(p=>["running","checking"].includes(p.state)).length;
  const ready=data.queue?" · "+data.queue.length+" ready to assign":"";
  const patches=data.work.filter(w=>w.state==="patch").length;
  $("summary").textContent=people.length+" team members · "+active+" active"+ready+" · "+patches+" ready for handoff";
}
// A drag transports no project data. Only a task chosen on this page
// from the current queue can open a draft. The coordinator rechecks it.
let picked=null, dragging=false;
function pick(item=null,drag=false){
  picked=item;
  dragging=!!item&&drag;
  document.body.classList.toggle("placing",!!item);
  document.querySelectorAll(".over").forEach(el=>el.classList.remove("over"));
  for(const [index,el] of Array.from($("chips").children).entries()){
    el.setAttribute("aria-pressed",data.queue[index]===item);
  }
  $("instruction").textContent=item?
    "Choose a worker for "+item.task+". Press Escape to cancel.":
    "Drag a task to a worker or select a task and then a worker. Preview only.";
}
function queueTray(){
  $("chips").replaceChildren();
  $("tray").hidden=!data.queue?.length||data.demo||!people.some(worker);
  if(!$("tray").hidden)for(const item of data.queue){
    const chip=node($("chips"),"button");
    node(chip,"code",item.task);
    if(item.role)node(chip,"small",name(item));
    chip.draggable=true;
    chip.onclick=()=>{
      draft(false);
      pick(picked===item?null:item);
    };
    chip.ondragstart=event=>{
      if(!event.dataTransfer||!data.queue.includes(item))return false;
      draft(false);
      event.dataTransfer.effectAllowed="copy";
      event.dataTransfer.setData("application/x-alveo-office","preview");
      pick(item,true);
    };
    chip.ondragend=()=>{if(dragging)pick()};
  }
  pick();
}
function chooseWorker(at){
  const item=picked;
  pick();
  focus(at);
  if(item && !data.demo && data.queue?.includes(item) && worker(people[at])){
    draft(true);
    $("ready").value=item.task;
    preview();
    $("select").focus();
  }
}
function target(el,at){
  const eligible=worker(people[at]);
  el.classList.toggle("eligible",!!eligible);
  el.onclick=()=>chooseWorker(at);
  if(!eligible)return;
  el.ondragover=event=>{
    if(!dragging)return;
    event.preventDefault();
    event.dataTransfer.dropEffect="copy";
    el.classList.add("over");
  };
  el.ondragleave=()=>el.classList.remove("over");
  el.ondrop=event=>{
    event.preventDefault();
    if(dragging)chooseWorker(at);
  };
}
document.addEventListener("keydown",event=>{
  if(event.key==="Escape" && picked)pick();
  if(event.key==="Escape" && !$("chatDraft").hidden){closeChat();$("chat").focus()}
});
// Native file or URL drops must never navigate away or act as assignments.
document.addEventListener("dragover",event=>event.preventDefault());
document.addEventListener("drop",event=>{event.preventDefault();if(dragging)pick()});
function preview(){
  const active=!$("draft").hidden && !$("planner").hidden && !$("plan").disabled;
  const role=people[selected]?.role;
  let prompt="";
  $("recommendation").textContent="";
  if(data.queue){
    const item=data.queue.find(row=>row.task===$("ready").value);
    if(active && item){
      $("recommendation").textContent=item.role?"Recommended · "+name(item):"No recommendation";
      prompt="ALVEO office "+JSON.stringify({task:item.task,role,pin:item.pin});
    }
  }else{
    const task=$("task").value, valid=/^T[0-9]{3,8}$/.test(task);
    $("task").setAttribute("aria-invalid",!!task&&!valid);
    if(active && valid)prompt="Plan "+task+" for "+role+
      " in this ALVEO project. Show the plan before sending.";
  }
  $("prompt").value=prompt;
  $("select").disabled=!prompt;
}
function draft(open){
  closeChat();
  $("draft").hidden=!open;
  $("plan").setAttribute("aria-expanded",open);
  $("plan").textContent=open?"Close preview":"Plan a task";
  $("task").value="";
  $("ready").replaceChildren();
  $("manual").hidden=!!data.queue;
  $("queued").hidden=!data.queue;
  $("previewLabel").textContent=open && data.queue?"Preview for "+name(people[selected]):"Preview";
  $("prompt").rows=data.queue?6:4;
  if(open && data.queue){
    $("ready").add(new Option("Choose a task",""));
    for(const row of data.queue)$("ready").add(new Option(row.task,row.task));
  }
  preview();
  if(open)$(data.queue?"ready":"task").focus();
}
$("task").oninput=preview;
$("ready").onchange=preview;
$("select").onclick=()=>{$("prompt").focus();$("prompt").select()};
$("plan").onclick=()=>{pick();draft($("draft").hidden)};
// A matched local feed can prepare a request, never navigate or contact a host.
function closeChat(){
  $("chatDraft").hidden=true;
  $("chat").setAttribute("aria-expanded",false);
  $("chatPrompt").value="";
}
function chatAvailable(){
  const person=people[selected];
  return following && !imported && !data.demo && worker(person) &&
    currentUpdate(lastUpdate) && data.chat && Object.hasOwn(data.chat,person.role);
}
function updateChat(){
  $("chat").disabled=!chatAvailable();
  $("chatHint").textContent=$("chat").disabled?
    "Requires a bound worker and a current Follow session.":
    "Request only. Copy the selected text to the original coordinator.";
}
$("chat").onclick=()=>{
  if(!chatAvailable() || !$("chatDraft").hidden){closeChat();updateChat();return}
  pick();draft(false);
  const role=people[selected].role;
  $("chat").setAttribute("aria-expanded",true);
  $("chatDraft").hidden=false;
  const prompt=$("chatPrompt");
  prompt.value="ALVEO office "+JSON.stringify({action:"open-chat",role,pin:data.chat[role]});
  prompt.focus();prompt.select();
};
const health={attention:"Context needs attention",unknown:"Context unknown",clear:"Context clear"};
function station(person){
  if(person.role.includes("architect"))return "Meeting table";
  if(["test","checking"].includes(person.state)||person.role==="qa")return "Test bench";
  if(person.state==="review"||person.role.includes("reviewer"))return "Review desk";
  return "Studio desk";
}
function worker(person){
  return person && !["coordinator","lead","specialist"].includes(person.role);
}
function focus(index){
  if(index!==selected)draft(false);
  selected=index;
  if(mine)events();
  if(Math.floor(index/6)!==page){showRoom(Math.floor(index/6));return}
  document.querySelectorAll("[data-index]").forEach(el=>el.setAttribute("aria-pressed",Number(el.dataset.index)===index));
  const person=people[index], panel=$("focus");
  panel.replaceChildren();
  $("planner").hidden=!worker(person);
  updateChat();
  const empty=data.queue?.length===0;
  $("plan").disabled=empty || data.demo;
  $("boundary").textContent=(data.demo?"Simulation":empty?"No ready tasks in this snapshot":"Local preview")+
    " · Nothing is sent or assigned.";
  if(!person){node(panel,"p","No roster yet. Ask the coordinator to preview your team.");draw(time);return}
  node(panel,"div",station(person)+" · Floor "+(page+1),"eyebrow");
  node(panel,"b",name(person)+" · "+labels[person.state]);
  const signal=person.health||"unknown";
  node(panel,"span",health[signal],"health "+signal);
  const skills=node(panel,"div","","skills");
  node(skills,"small",person.skills?.length?"Suggested skills":"No suggested skills");
  for(const skill of person.skills||[])node(skills,"code",skill);
  const tasks=data.work.filter(w=>w.role===person.role);
  if(!tasks.length)node(panel,"p","No pending assignment.");
  for(const w of tasks)node(panel,"p",(w.task||"Private task")+" · "+labels[w.state]);
  if(tasks.some(w=>w.state==="patch"))node(panel,"p","Review the patch separately before applying it.");
  const history=data.history.filter(w=>w.role===person.role).reverse();
  if(history.length){
    const list=node(panel,"details","","history");
    node(list,"summary","Reply history · "+history.length);
    const entries=node(list,"div");
    for(const w of history)node(entries,"p",(w.task||"Private task")+" · "+labels[w.state]);
  }else node(panel,"p","No recorded replies.");
  draw(time);
}
function showRoom(n){
  page=n;
  routes=handoffs();
  ctx=bg.getContext("2d");room();ctx=floor.getContext("2d");
  $("roomNumber").textContent=String(n+1).padStart(2,"0")+(n%2?" / LOFT":" / STUDIO");
  $("room").textContent="Floor "+(page+1)+" of "+(maxPage+1);
  document.querySelector(".pages").hidden=!maxPage;
  $("prev").disabled=!page;$("next").disabled=page===maxPage;
  $("pins").replaceChildren();$("staff").replaceChildren();
  people.slice(n*6,n*6+6).forEach((w,i)=>{
    const at=i+n*6, title=name(w), pin=node($("pins"),"button","","pin");
    pin.style.setProperty("--lamp",tint(w.state));
    pin.classList.toggle("attention",w.health==="attention");
    node(pin,"span",title==="Quality Reviewer"?"Reviewer":title.slice(0,15));
    const btn=node($("staff"),"button","","member");
    for(const b of [pin,btn]){
      b.dataset.index=at;target(b,at);
      b.setAttribute("aria-label",[title,w.task,labels[w.state],health[w.health||"unknown"]].join(" "));
    }
    const pic=node(btn,"canvas");pic.width=pic.height=32;
    const c=pic.getContext("2d");c.fillStyle=colors[i]+"35";c.fillRect(0,0,32,32);
    avatar(c,16,34,i,1,false,false);
    const span=node(btn,"span"), titleNode=node(span,"b",title);
    if(w.health==="attention")node(titleNode,"span","!","warning").title=health.attention;
    const small=node(span,"small");node(small,"i","","dot").style.background=tint(w.state);
    small.append(labels[w.state]);
    if(w.task)node(btn,"span",w.task,"task");
  });
  focus(selected);
}
let mine=false;
$("mine").onclick=()=>{
  mine=!mine;
  $("mine").setAttribute("aria-pressed",mine);
  events();
};
function events(){
$("events").replaceChildren();
data.history.slice().reverse().forEach((w,i)=>{
  if(mine && w.role!==people[selected]?.role)return;
  const at=roles.get(w.role)??-1;
  const el=node($("events"),at<0?"div":"button","","entry");
  if(at>=0)el.onclick=()=>locateWorker(at);
  node(el,"code",String(data.history.length-i).padStart(2,"0"));
  node(el,"strong",name(w));const label=node(el,"span");
  node(label,"i","","dot").style.background=tint(w.state);
  label.append(labels[w.state]);if(w.task)node(el,"span",w.task,"task");
});
if(!$("events").childElementCount)node($("events"),"p","No recorded replies yet.");
}
$("prev").onclick=()=>focus((page-1)*6);
$("next").onclick=()=>focus((page+1)*6);
$("names").onclick=()=>$("names").setAttribute("aria-pressed",!$("pins").classList.toggle("hide"));
function motion(){ $("pause").textContent=paused?"▶　Play":"Ⅱ　Pause" }
$("pause").onclick=()=>{paused=!paused;motion()};
media.onchange=()=>{paused=media.matches;motion()};
let purring=false;
$("cat").onclick=()=>{
  purring=!purring;
  $("cat").setAttribute("aria-pressed",purring);
  draw(time);
};
function cat(t){
  const y=purring?255:259;
  r(228,260,20,10,"#b56449");
  r(231,y+1,15,269-y,"#ed9554");r(239,y+2,2,4,"#bf684b");
  r(243,y+3,2,4,"#bf684b");
  r(228,y,10,9,"#ffc077");r(228,y-2,3,3,"#e58453");r(235,y-2,3,3,"#e58453");
  r(229,y+4,2,purring?2:1,ink);r(235,y+4,2,purring?2:1,ink);r(232,y+6,2,1,"#a14b55");
  for(let i=0;i<9;i++)r(245+i,266-Math.round(i*(.45+.35*Math.sin(3*t))),2,3,i>6?"#ffd8a4":"#e78047");
  if(purring){
    const h=241+Math.round(Math.sin(4*t));
    r(231,h,4,5,"#ff588a");r(237,h,4,5,"#ff588a");
    for(let i=0;i<5;i++)r(231+i,h+3+i,10-2*i,1,"#ff588a");
    r(232,h+1,2,2,"#ffd7ea");
  }
}
// A shared short ID is a cue for the illustration only. It cannot establish
// the identity of a task or prove that a transfer actually took place.
function handoffs(){
  const latest=new Map(), links=[];
  for(const entry of data.history){
    if(!entry.task)continue;
    const from=latest.get(entry.task), to=roles.get(entry.role);
    if(from!==undefined && to!==undefined && from!==to && Math.floor(from/6)===page && Math.floor(to/6)===page)
      links.push([from,to].map(at=>isometric?project(...isoSeats[at%6]):seats[at%6]));
    latest.set(entry.task,to);
  }
  return links.reverse();
}
function envelope(t){
  if(!routes.length)return;
  const phase=t/4+.4;
  const [[sx,sy],[ex,ey]]=routes[Math.floor(phase)%routes.length];
  const path=u=>[sx+(ex-sx)*u,sy+(ey-sy)*u-12-29*Math.sin(Math.PI*u)];
  const progress=(1-Math.cos(Math.PI*(phase%1)))/2;
  for(let j=1;j<12;j++){
    const [x,y]=path(j/12);
    r(x,y,2,2,j/12<progress?"#ffdfa1":"#ffdea477");
  }
  const [x,y]=path(progress);
  glow(x,y,17,"#ffa456aa");
  box(x-8,y-5,16,10,"#ffc465","#fff0aa");
  for(let j=0;j<7;j++){
    r(x-7+j,y-4+j,2,1,wood);r(x+6-j,y-4+j,2,1,wood);
  }
  r(x-1,y,3,3,"#d75467");
}
// Walk through the open aisles. A second stop at the edge of a rug
// keeps staff away from the desks, the couches and one another.
function draw(t){
  ctx.setTransform(1,0,0,1,0,0);
  ctx.drawImage(bg,0,0);
  if(isometric){isoDraw(t);return}
  ctx.translate(0,rise);
  transit(t);
  cat(t);
  seats.forEach(([x,y],i)=>{
    const row=people[page*6+i], active=row&&["checking","running"].includes(row.state);
    const type=row?station(row):null;
    if(type==="Meeting table")meeting(x,y,t);
    else desk(x,y,i,active,t);
    if(!row)return;
    workbench(x,y,type,t);
    const phase=(t*(active?1.4:1)+[8,1,11,5,0,13][i])%18;
    const walk=phase>=6&&phase<9||phase>=11&&phase<14;
    const u=Math.max(0,Math.min(1,(phase-6)/3,(14-phase)/3));
    const dx=Math.round(Math.max(0,u*59-16)*(i===2||i===5?-1:1));
    const dy=Math.round(Math.min(16,u*67));
    const a=x-7+dx,b=y+dy;
    if(active && !u && type==="Studio desk"){
      // Small status lamp and paper animation while a task is active.
      r(x+14,y-36,9,10,"#f4e3bf");
      for(let j=0;j<=Math.floor(t*4)%4;j++)r(x+15,y-35+j*2,6,1,ink);
      r(x+5,y-33,2,1,mint);
    }
    if(selected===page*6+i)r(a-11,b+2,23,2,mint);
    if(night)glow(a,b-14,31,colors[i]+"33");
    avatar(ctx,a,b,i,t,walk,active&&!u);
    if(walk && row.task){
      box(a+6,b-13,9,7,"#ffcc7a","#ffe2a9");
      r(a+8,b-15,4,2,"#eea969");
    }
    if(row.health==="attention"){
      const h=b-32+Math.round(Math.sin(3*t));
      box(a+11,h,9,12,"#ffaf61","#ffe9b3");
      r(a+15,h+2,2,5,ink);r(a+15,h+8,2,2,ink);
    }
    const pin=$("pins").children[i];
    pin.style.left=a/480*100+"%";pin.style.top=(b+rise+3)/320*100+"%";
  });
  envelope(t);
  for(let i=0;i<3;i++)r(458+i*3,144-((Math.floor(t*5)+i*3)%10),2,3,"#ffe7c2ac");
}
motion();
function frame(now){
  if(!paused&&!dragging&&!$("studio").hidden&&!document.hidden&&now-last>=50){
    time+=Math.min(.1,(now-last)/1000);last=now;draw(time);
  }
  requestAnimationFrame(frame);
}
requestAnimationFrame(frame);

// The same narrow projection is accepted from a one-time file and a live feed.
// Neither path uses a filename, session ID or imported role as a project identity.
function fields(value,allowed){
  return value && typeof value==="object" && !Array.isArray(value) &&
    Object.keys(value).every(key=>allowed.includes(key));
}
function identifier(value){
  return typeof value==="string" && value.length<=63 && /^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$/.test(value);
}
function rowValid(row,person=false){
  return fields(row,person?["role","task","state","health","skills"]:["role","task","state"]) &&
    identifier(row.role) && typeof row.task==="string" && /^(T[0-9]{3,8})?$/.test(row.task) &&
    typeof row.state==="string" && Object.hasOwn(labels,row.state) &&
    (row.health===undefined || typeof row.health==="string" && Object.hasOwn(health,row.health)) &&
    (row.skills===undefined || Array.isArray(row.skills) && row.skills.length<=8 && row.skills.every(identifier));
}
function validPin(pin){
  return typeof pin==="string" && /^[0-9a-f]{64}$/.test(pin);
}
function queueValid(queue,roster){
  if(!Array.isArray(queue) || queue.length>32)return false;
  const workers=new Set(roster.filter(worker).map(person=>person.role));
  return queue.every(row=>fields(row,["task","role","pin"]) &&
    typeof row.task==="string" && /^T[0-9]{3,8}$/.test(row.task) &&
    (row.role==="" || workers.has(row.role)) && validPin(row.pin)) &&
    new Set(queue.map(row=>row.task)).size===queue.length;
}
function chatValid(chat,roster,work){
  if(!chat || typeof chat!=="object" || Array.isArray(chat))return false;
  const eligible=new Set(roster.filter(p=>worker(p) && p.state!=="stale" && p.health!=="attention")
    .map(p=>p.role));
  for(const row of work)if(row.state==="stale")eligible.delete(row.role);
  return Object.entries(chat).every(([role,pin])=>eligible.has(role) && validPin(pin));
}
async function readSnapshot(file){
  if(!file.name.endsWith(".office.json") || file.size>2097152)throw Error();
  const next=JSON.parse(await file.text());
  if(!fields(next,["session","demo","people","work","history","queue","chat"]) || typeof next.demo!=="boolean" ||
    (next.session!==undefined && (typeof next.session!=="string" || !/^[a-zA-Z0-9_-]{1,64}$/.test(next.session))) ||
    !Array.isArray(next.people) || !next.people.every(row=>rowValid(row,true)) ||
    new Set(next.people.map(p=>p.role)).size!==next.people.length ||
    (next.queue!==undefined && !queueValid(next.queue,next.people)) ||
    ![next.work,next.history].every(rows=>Array.isArray(rows)&&rows.every(row=>rowValid(row))) ||
    (next.chat!==undefined && (next.demo || !chatValid(next.chat,next.people,next.work))))throw Error();
  return next;
}
function displaySnapshot(next,preserveSelection=false){
  const role=preserveSelection?people[selected]?.role:null;
  data=next;people=next.people;
  roles=new Map(people.map((p,i)=>[p.role,i]));
  maxPage=Math.max(0,Math.ceil(people.length/6)-1);
  selected=roles.get(role)??0;
  draft(false);
  queueTray();totals();events();showRoom(Math.floor(selected/6));
}
const follow=$("follow");
const canFollow=board.session && !board.demo && location.protocol==="file:" &&
  typeof window.showOpenFilePicker==="function";
let generation=0, timer=null, following=false, imported=false, lastUpdate=0;
function currentUpdate(timestamp){
  return Math.abs(Date.now()-timestamp)<=15000;
}
function stopFollowing(){
  generation++;
  clearTimeout(timer);
  pick();
  if(!following)return;
  draft(false);
  following=false;
  lastUpdate=0;
  updateChat();
  follow.textContent="Follow";
  $("source").textContent="JOURNAL SNAPSHOT";
  $("fresh").textContent="Updates paused. Select the matching file to follow again.";
}
function openProject(next){
  stopFollowing();
  displaySnapshot(next);
  imported=next!==board;
  follow.hidden=imported || !canFollow;
  $("return").hidden=!imported;
  $("source").textContent=data.demo?"SIMULATION":imported?"IMPORTED SNAPSHOT":"JOURNAL SNAPSHOT";
  $("fresh").textContent=imported?"Local file only. Project identity is unverified.":
    canFollow?"Choose Follow and select the matching .office.json file.":"Read-only snapshot.";
  $("error").hidden=true;
}
$("switch").onclick=()=>$("snapshot").click();
$("snapshot").onchange=async()=>{
  const input=$("snapshot"), file=input.files[0];
  if(!file)return;
  input.value="";
  stopFollowing();
  const request=generation;
  $("error").hidden=true;
  try{
    const next=await readSnapshot(file);
    if(request===generation)openProject(next);
  }catch{
    if(request!==generation)return;
    $("error").textContent="Could not open snapshot. Choose an ALVEO .office.json file up to 2 MiB.";
    $("error").hidden=false;
  }
};
$("return").onclick=()=>{openProject(board);$("switch").focus()};

// Invalidate outstanding pickers and reads together, even across a quick
// switch away and back. Only the embedded session can ever be followed.
async function poll(handle,request){
  try{
    const file=await handle.getFile();
    const next=await readSnapshot(file);
    if(request!==generation)return;
    if(!currentUpdate(file.lastModified) || next.session!==board.session ||
       next.demo!==false || (data.queue && !next.queue))throw Error();
    lastUpdate=file.lastModified;
    if(["people","work","history","queue","chat"].some(k=>JSON.stringify(next[k])!==JSON.stringify(data[k])))
      displaySnapshot(next,true);
    else updateChat();
    $("source").textContent="FOLLOWING";
    $("fresh").textContent="Last local update "+new Date(file.lastModified).toLocaleTimeString();
    timer=setTimeout(()=>poll(handle,request),2300);
  }catch{
    if(request===generation)stopFollowing();
  }
}
follow.onclick=async()=>{
  if(!canFollow || imported)return;
  if(following){stopFollowing();return}
  const request=++generation;
  try{
    const [handle]=await window.showOpenFilePicker({multiple:false,types:[{description:"Office",accept:{"application/json":[".json"]}}]});
    if(request!==generation)return;
    $("error").hidden=true;
    following=true;follow.textContent="Stop following";
    poll(handle,request);
  }catch{if(request===generation)stopFollowing()}
};
openProject(board);
