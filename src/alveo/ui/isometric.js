// Orthographic cutaway in tile coordinates. A 2:1 projection keeps rails,
// planks, rugs and the edges of every workstation on the same pixel grid.
let isometric=true;
const isoSeats=[[120,48],[40,48],[200,48],[40,138],[120,138],[200,138]];
function project(u,v,z=0){return [Math.round(210+u-v),Math.round(71+(u+v)/2-z)]}
function slab(u,v,z,w,d,h,top,left,right){
  const [x,y]=project(u,v,z);
  for(let i=0;i<w;i+=2) r(x-d+i,y+(i+d)/2,2,h,left);
  for(let i=0;i<d;i+=2) r(x+w-i-2,y+(w+i)/2,2,h,right);
  for(let j=0;j<(w+d)/2;j++){
    const a=2*Math.max(0,2*j-d)-2*j;
    const b=2*Math.min(w,2*j+2)-2*j-2;
    r(x+a,y+j,b-a,1,top);
  }
}
function isoRoom(){
  ctx.setTransform(1,0,0,1,0,0);
  const c=ctx.createLinearGradient(0,0,0,320);
  c.addColorStop(0,night?"#0c1336":"#644471");c.addColorStop(.4,night?"#413474":"#cd7884");
  c.addColorStop(1,night?"#11132c":"#503555");r(0,0,480,320,c);
  ctx.save();ctx.translate(0,36);ctx.scale(1,1.3);skyline();ctx.restore();
  // Lantern-lit rooftops in the foreground.
  for(let x=0;x<480;){
    const w=12+rnd(26), y=119+rnd(147);
    r(x,y,w,320-y,night?"#171938":"#54365a");r(x,y,w,2,"#ffffff28");
    for(let k=4;k<w-2;k+=5)for(let l=y+5;l<320;l+=6)
      if(!rnd(3))r(x+k,l,2,2,rnd(2)?"#ffb68878":"#77ccff66");
    x+=w+2;
  }
  ctx.fillStyle=night?"#07092750":"#52204b40";ctx.fillRect(0,120,480,200);
  glow(216,288,120,"#7044df88");
  // Floating foundation, light strip and wooden floor. The loft has tile.
  slab(-3,-3,-5,246,186,19,"#382e53","#28223f","#17192f");
  slab(-3,-3,-8,246,186,3,"#584361","#55dfcf","#926ffb");
  slab(-2,-2,0,244,184,9,"#5b3e50","#ae605b","#673849");
  for(let u=0;u<240;u+=10)for(let v=0;v<180;v+=30){
    const woodTone=page%2?["#596187","#555c7c","#535978"]:["#ad665f","#b96c5a","#bb7663"];
    slab(u,v,0,10,30,1,woodTone[rnd(3)],"#693c4c","#754657");
    const [x,y]=project(u+4,v+5);
    for(let j=0;j<4;j++)r(x-2*j,y+j,2,1,"#ffcf962f");
  }
  // Wraparound glass walls. The city behind the mullions stays visible.
  for(const side of [0,1]){
    const length=side?240:180;
    for(let i=0;i<length;i+=2){
      const x=210+(side?i:-i-2),y=71+i/2;
      r(x,y-58,2,57,night?"#3543a476":"#ffc6b342");
      if(i%40<6)r(x,y-58,2,56,"#c4f1ff33");
      r(x,y-60,2,3,ink);r(x,y-60,2,1,"#be9eff");
      r(x,y-11,2,12,"#393453");r(x,y-11,2,2,"#ab7484");r(x,y-3,2,1,mint);
      if(i%30===0||i===length-2){r(x,y-60,3,59,ink);r(x,y-59,1,56,"#746b9b")}
    }
  }
  ctx.save();ctx.translate(-30,34);neon();ctx.restore();
  for(const [u,v] of [[228,10],[10,167],[228,166]]){
    const [x,y]=project(u,v);plant(x,y,2);
  }
  for(const [u,v] of [[7,87],[159,6]]){
    const [x,y]=project(u,v);
    r(x,y-69,1,26,ink);box(x-5,y-43,11,4,ink,peach);
    box(x-8,y-39,17,5,"#f99576","#ffd391");r(x-5,y-34,11,2,"#fff4cd");
    glow(x,y-28,35,"#ffc0778c");glow(x,y,45,"#ffa85a61");
  }
  for(const [u,v] of isoSeats){
    const blue=(u===120)!==!!(page%2);
    slab(u-32,v-32,1,64,64,1,blue?"#6fc5bc":"#e9a29e",ink,ink);
    slab(u-30,v-30,1,60,60,1,blue?"#295b68":"#614876",ink,ink);
  }
  if(night)r(0,85,480,222,"#16133c24");
  // A low footbridge leads to the cat cafe. Its interaction area never
  // covers the employee nearest the camera.
  for(let i=0;i<8;i++){
    slab(85,180+i*5,0,20,4,4,"#ec9973","#8d5158","#6b3b58");
    for(const a of [85,103]){
      const [x,y]=project(a,180+i*5);
      r(x,y-5,2,6,ink);r(x,y-6,2,2,i%2?mint:"#eacb97");
    }
  }
  slab(62,217,-3,60,54,10,"#6a4269","#483457","#2d2752");
  slab(62,217,0,60,54,5,"#db8061","#a15652","#623849");
  slab(84,224,1,32,36,2,"#fcb47d","#ca6e5e","#a15652");
  slab(88,228,3,24,28,2,"#ffaa86","#da6169","#843a56");
  plant(35,244);
  box(46,233,22,10,"#b84d66","#fff1b1");box(48,220,16,15,"#514462","#94b4cc");
  r(50,223,12,4,ink);r(52,230,8,5,"#f4e4bc");r(52,230,8,1,wood);
  glow(66,242,42,"#ffb25d55");
  // An old observatory and cypress garden share the opposite platform.
  slab(267,77,-3,60,48,10,"#4f3d71","#302953","#272441");
  slab(267,77,0,60,48,4,"#518573","#356461","#244354");
  for(const [u,v] of [[272,118],[282,93],[294,86],[304,91]]){
    const [x,y]=project(u,v);plant(x,y,1);
  }
  for(const side of [-1,1])for(let i=0;i<13;i++)r(410+side*Math.floor(i/2),261+i,2,2,"#ffb578");
  for(let i=0;i<18;i++)r(402+i,258-Math.floor(i/2),2,7,i%6===0?"#eeaf7f":"#c3abed");
  box(418,248,4,8,"#71ecff","#cafbff");
  glow(421,249,21,"#75dbff77");
}
function isoDesk(u,v,i,person,t){
  const type=person && station(person), active=person && ["checking","running"].includes(person.state);
  const [x,y]=project(u,v);
  slab(u-24,v-18,1,50,24,1,"#1f123956",ink,ink);
  for(const j of [-22,13])slab(u+j,v-16,15,8,18,14,"#7f4463","#8f4d56","#53324c");
  slab(u-26,v-22,18,52,24,4,"#f6966a","#ac5a56","#7e4754");
  slab(u-24,v-20,18,48,20,1,"#e78a61","#de7766","#e78a61");
  if(type==="Meeting table"){
    slab(u-16,v-17,19,32,14,1,"#6fcef8","#5a9ac9",ink);
    glow(x+7,y-31,29,"#77ebff88");
    for(let i=0;i<3;i++){
      const h=7+Math.round(Math.sin(t*2+i)*3)+i*4;
      slab(u-12+i*9,v-13,19+h,6,6,h,mint,"#44b6bc","#338ab2");
    }
    for(const side of [-1,1]){
      const a=x+6+side*25,b=y-40+Math.round(Math.sin(t*2+side)*2);
      box(a-7,b,15,8,"#ffcf90","#fff2b6");
      for(let j=0;j<3;j++)r(a-4+j*4,b+4,2,1,Math.floor(t*2)%3===j?wood:ink);
      r(a-3*side,b+8,3,2,"#ffcf90");
    }
  }else{
    // Desk lamps, angled flat panels and keyboards.
    slab(u-15,v-8,20,22,6,1,"#594e67","#423750",ink);
    for(let k=0;k<8;k++)r(x-9+2*k,y-30+k,2,1,"#dbdcff");
    r(x+6,y-38,4,11,ink);
    ctx.save();ctx.translate(x-9,y-56);ctx.transform(1,.5,0,1,0,0);
    box(-2,-2,36,21,ink,"#645f8d");
    display(0,0,i,active,t);ctx.restore();
    glow(x+8,y-38,26,colors[i]+"55");
    box(x+24,y-25,5,6,"#f5dbc0","#ffface");
    if(type==="Review desk"||type==="Test bench")workbench(x+4,y-6,type,t);
  }
}
function isoDraw(t){
  // Staff walk only on the free half of their own workstation rug.
  const stations=isoSeats.map(([u,v],i)=>({u,v,i})).sort((a,b)=>a.u+a.v-b.u-b.v);
  for(const {u,v,i} of stations){
    const at=page*6+i,person=people[at];
    isoDesk(u,v,i,person,t);
    if(!person)continue;
    const active=["checking","running"].includes(person.state);
    const phase=(t*(active?1.4:1)+[8,1,11,5,0,13][i])%18;
    const walk=phase>=6&&phase<9||phase>=11&&phase<14;
    const travel=Math.max(0,Math.min(1,(phase-6)/3,(14-phase)/3));
    const [x,y]=project(u+5+travel*22,v+20+travel*4);
    if(at===selected){
      glow(x,y-8,23,"#52efbd77");
      slab(u-2+travel*22,v+13+travel*4,1,14,14,1,mint,pine,pine);
    }
    avatar(ctx,x,y,i,t,walk,active&&!travel);
    if(person.task&&walk){box(x+6,y-12,9,7,"#ffb977","#fee098");r(x+8,y-14,4,2,wood)}
    if(person.health==="attention"){
      const h=y-31+Math.round(Math.sin(3*t));
      box(x-20,h,8,12,"#ff924e","#ffe3ae");r(x-17,h+2,2,5,ink);r(x-17,h+8,2,2,ink);
    }
    const pin=$("pins").children[i];
    pin.style.left=x/480*100+"%";pin.style.top=y/320*100+"%";
  }
  ctx.save();ctx.translate(-158,-11);cat(t);ctx.restore();
  for(let j=0;j<3;j++){
    const steam=(Math.floor(t*7)+j*5)%14;
    r(55+j*2+Math.sin(steam*.6),219-steam,1,3,"#ffe7c2cf");
  }
  for(let i=0;i<34;i++){
    const x=(i*83+21)%480,y=(i*43+11)%61;
    if(Math.abs(x-210)>y*2+4 && Math.sin(t*2+i)>.7)r(x,y,2,1,"#e8ffff");
  }
  envelope(t);
}
