// All artwork is drawn at the same low resolution, including roster portraits.
const $ = id => document.getElementById(id);
const floor = $("floor"), bg = document.createElement("canvas");
bg.width = floor.width; bg.height = floor.height;
let ctx = bg.getContext("2d");
function paintRoomBackground(){
  ctx=bg.getContext("2d");
  room();
  ctx=floor.getContext("2d");
}
// A restored canvas has an empty bitmap. Paused rooms have no animation
// tick to fill it, and contextrestored does not bubble from each canvas.
function onRoomRestored(repaint,...otherLayers){
  for(const layer of [bg,floor,...otherLayers]){
    layer.addEventListener("contextrestored",repaint);
  }
}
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
function station(person){
  if(person.assignmentRoom==="meeting" || person.role.includes("architect"))return "Meeting table";
  if(["test","checking"].includes(person.state)||person.role==="qa")return "Test bench";
  if(person.state==="review"||person.role.includes("reviewer"))return "Review desk";
  return "Studio desk";
}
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
// A paper clip links a reviewed reference to a local draft. No message content is drawn.
function attachmentClip(c, [sx,sy], [ex,ey], progress) {
  const at = u => [
    Math.round(sx+(ex-sx)*u),
    Math.round(sy+(ey-sy)*u- Math.min(28,Math.hypot(ex-sx,ey-sy)*.14)*4*u*(1-u))
  ];
  const u = progress*progress*(3-2*progress);
  c.save();
  c.resetTransform();
  for(let i=1;i<12;i++){
    const [x,y]=at(i/12);
    c.fillStyle=i/12<u ? "#affce0" : "#c2b9edaa";
    c.fillRect(x,y,2,2);
  }
  const [x,y]=at(u);
  c.translate(x,y);
  c.fillStyle=ink;c.fillRect(-6,-6,13,14);
  c.fillStyle="#ffcf83";c.fillRect(-5,-5,11,12);
  c.fillStyle="#fff4cc";c.fillRect(-5,-5,11,3);
  c.fillStyle=ink;c.fillRect(-3,-8,6,9);
  c.fillStyle=mint;c.fillRect(-2,-7,4,7);
  c.fillStyle=ink;c.fillRect(-1,-6,2,5);
  c.restore();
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
function draw(t){
  ctx.setTransform(1,0,0,1,0,0);
  if(inspecting){closeUp(t);return}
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
