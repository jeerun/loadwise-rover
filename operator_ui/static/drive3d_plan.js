// An orthographic drawing of the live practice and its forked simulation ticks.
(() => {
  "use strict";
  const {obstacles,laneHalf}=LoadWisePractice;
  const ink="#233f39",chalk="#e7eee2",mint="#8ae5c4",amber="#f1b371",rust="#e68d63";
  function draw(canvas,run,snapshot,auto,fork=null) {
    const w=canvas.clientWidth,h=canvas.clientHeight;
    if(!w||!h)return;
    const dpr=Math.min(devicePixelRatio||1,2);
    if(canvas.width!==Math.round(w*dpr)||canvas.height!==Math.round(h*dpr)){canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr);}
    const ctx=canvas.getContext("2d");ctx.setTransform(dpr,0,0,dpr,0,0);
    ctx.fillStyle="#e6e8df";ctx.fillRect(0,0,w,h);
    const portrait=h>w*1.12,compact=w<600;
    const scale=Math.max(.1,Math.min((portrait?h:w)/(15.6),(portrait?w:h)/(compact?6.8:7.2)));
    const origin=[w/2-(portrait?0:5.55*scale),h/2+(portrait?5.55*scale:0)];
    const pt=(x,y)=>portrait?[origin[0]-y*scale,origin[1]-x*scale]:[origin[0]+x*scale,origin[1]-y*scale];
    function line(points,color,width=1,dash=[]){
      if(points.length<2)return;
      ctx.beginPath();ctx.setLineDash(dash);
      points.forEach(([x,y],i)=>{const a=pt(x,y);if(i)ctx.lineTo(...a);else ctx.moveTo(...a);});
      ctx.strokeStyle=color;ctx.lineWidth=width;ctx.lineCap="round";ctx.lineJoin="round";ctx.stroke();ctx.setLineDash([]);
    }
    function poly(points,fill,edge=null,width=1){
      ctx.beginPath();points.forEach(([x,y],i)=>{const a=pt(x,y);if(i)ctx.lineTo(...a);else ctx.moveTo(...a);});ctx.closePath();
      if(fill){ctx.fillStyle=fill;ctx.fill();}if(edge){ctx.lineWidth=width;ctx.strokeStyle=edge;ctx.stroke();}
    }
    const box=(x0,y0,x1,y1,fill,edge=null,width=1)=>poly([[x0,y0],[x1,y0],[x1,y1],[x0,y1]],fill,edge,width);
    function txt(x,y,value,color,dx=0,dy=0,size=10,align="center",bold=false,halo=null){
      const p=pt(x,y);ctx.font=(bold?"700 ":"500 ")+size+"px "+(bold?"'Segoe UI',Arial":"Consolas,monospace");
      ctx.textAlign=align;ctx.textBaseline="middle";
      if(halo){ctx.lineWidth=3;ctx.strokeStyle=halo;ctx.strokeText(value,p[0]+dx,p[1]+dy);}
      ctx.fillStyle=color;ctx.fillText(value,p[0]+dx,p[1]+dy);
    }
    function circle(x,y,r,color,border=null,st=1){
      ctx.beginPath();ctx.arc(...pt(x,y),r,0,Math.PI*2);ctx.fillStyle=color;ctx.fill();
      if(border){ctx.strokeStyle=border;ctx.lineWidth=st;ctx.stroke();}
    }
    // A 1 m engineering grid. Use square metres even after a 90-degree mobile layout change.
    for(let x=-2;x<=13;x++)line([[x,-3.45],[x,3.45]],"#cbd2c6",.8);
    for(let y=-3;y<=3;y++)line([[-2,y],[13,y]],"#cbd2c6",.8);
    box(-1.35,-laneHalf,12.45,laneHalf,"#344e4d","#28423f",1.5);
    for(let x=-1;x<=12;x++)line([[x,-laneHalf],[x,laneHalf]],"#3f5a56",1);
    for(const y of [-2,-1,0,1,2])line([[-1.35,y],[12.45,y]],y===0?"#75827a":"#425b57",1,y===0?[5,7]:[]);
    for(const y of [-1.94,1.94])line([[-1.35,y],[12.45,y]],"#b8ba9b",1);
    for(const x of [4.9,8.85])for(let i=-4;i<=4;i++)box(x-.13,.42*i-.10,x+.13,.42*i+.10,"#637570");
    box(10.25,-.61,11.79,.61,"#4f675d","#d6ce90",1.5);
    for(let i=0;i<10;i++)line([[10.29+i*.15,.48],[10.47+i*.15,.60]],"#cfc48c",1.3);
    line([[0,-.56],[0,.56]],chalk,1.4,[2,3]);
    for(const b of obstacles){
      const x0=b.x-b.length/2,x1=b.x+b.length/2,y0=b.y-b.width/2,y1=b.y+b.width/2;
      box(x0,y0,x1,y1,"#d6a44f","#e8d69e",1.2);
      for(let y=y0+.09;y+.14<y1;y+=.28)line([[x0+.04,y],[x1-.04,y+.14]],"#705b39",Math.max(1.5,scale*.044));
      const y=b.y<0?-2.46:2.46;
      line([[b.x,b.y<0?y0:y1],[b.x,y]],"#8b997e",1);
      txt(b.x,y,"GATE "+b.gate,ink,portrait?(y<0?5:-5):0,portrait?0:(y>0?-8:9),compact?9:11,portrait?(y<0?"left":"right"):"center",true);
    }
    for(const [x,name] of [[0,"START"],[11,"DOCK"]])txt(x,0,name,"#e9deba",portrait?0:0,portrait?14:-.86*scale,compact?8:10,"center",true,"#344e4d");
    for(const x of [0,2,4,6,8,10,12]){
      if(portrait){line([[x,2.11],[x,2.23]],"#7c907f");txt(x,2.30,x+" m","#50635a",-2,0,9,"right");}
      else{line([[x,-2.11],[x,-2.24]],"#7c907f");txt(x,-2.37,x+" m","#50635a",0,1,10);}
    }
    function vehicle(x,y,yaw,body,wire=false,steer=null){
      const c=Math.cos(yaw),s=Math.sin(yaw),world=(a,b)=>[x+a*c-b*s,y+a*s+b*c];
      const shape=(a,b,d,e,fill,edge)=>poly([[a,b],[d,b],[d,e],[a,e]].map(([u,v])=>world(u,v)),fill,edge,1.35);
      shape(-.39,-.255,.65,.255,wire?null:"#28403b",body);
      if(!wire){
        shape(-.34,-.215,.26,.215,"#e3b14d",ink);shape(-.16,-.17,.09,.17,"#37544d",null);
        shape(.27,-.205,.62,.205,"#c3985c","#f3d69a");
        for(const axle of [-.34,.34])for(const d of [-.22,.22]){
          const angle=axle>0&&steer!==null?steer:0,cw=Math.cos(angle),sw=Math.sin(angle);
          const tire=[[-.078,-.038],[.078,-.038],[.078,.038],[-.078,.038]].map(([u,v])=>world(axle+u*cw-v*sw,d+u*sw+v*cw));
          poly(tire,"#111f22","#c5cdb6",.7);
        }
        line([world(.35,0),world(.68,0)],"#fff1bd",1.2);
      }
    }
    function cart(id,x,y,observed,heading,labels=true){
      const [sx,sy]=pt(x,y);const radius=Math.max(3.5,scale*LoadWiseTraffic.cartSpec.bumperRadius);
      circle(x,y,radius,observed?amber:"#a4afa3",observed?"#473d2c":"#3b514b",1.5);
      if(observed&&Number.isFinite(heading))line([[x,y],[x+Math.cos(heading)*.33,y+Math.sin(heading)*.33]],"#473d2c",1.5);
      if(labels){const side=sx>w-.8*scale?-1:1,dy=sy<16?12:-radius-6;
        txt(x,y,(id==="shuttle"?"T-01":"T-02")+(observed?"":" · unseen"),observed?"#f3cb92":"#d3d9c7",side*3,dy,compact?9:11,"center",false,"#344e4d");}
    }
    if(fork){
      for(const [id,branch] of [["route",fork.data.route],["assisted",fork.data.assisted]]){
        line(branch.frames.map(f=>[f.x_m,f.y_m]),id==="route"?rust:mint,id===fork.branch?3.4:2.2,id==="route"?[6,4]:[]);
      }
      const branch=fork.data[fork.branch],f=branch.frames.reduce((a,b)=>Math.abs(b.t_s-fork.time)<Math.abs(a.t_s-fork.time)?b:a);
      for(const p of f.carts)cart(p.id,p.x_m,p.y_m,true,null,false);
      vehicle(fork.data.start.x_m,fork.data.start.y_m,fork.data.start.yaw_rad,"#e5e9c9",true);
      vehicle(f.x_m,f.y_m,f.yaw_rad,fork.branch==="route"?rust:mint);
      for(const e of branch.contacts){
        const x=e.actor_x_m??e.x_m,y=e.actor_y_m??e.y_m;
        const rad=Math.max(5,scale*.14);
        circle(x,y,rad,"#ad4c38","#fff2d6",1.5);txt(x,y,"×","#fff8e9",0,-.5,12,"center",true);
        txt(x,y,"Contact +"+e.t_s.toFixed(2)+" s","#ffd5ad",0,rad+9,compact?9:11,"center",true,"#344e4d");
      }
    }else{
      line(run.trail,"#85d5b8",Math.max(2,scale*.045));
      if(auto)line(snapshot.path||[],mint,2.1,[6,4]);
      for(const tr of snapshot.tracks||[])line(tr.forecast||[],amber,2.1,[2,4]);
      for(const p of snapshot.carts)cart(p.id,p.x,p.y,p.visible,p.yaw);
      vehicle(run.x,run.y,run.yaw,"#fff1ba",false,run.steer);
    }
    const keyW=scale;
    ctx.textAlign="left";ctx.textBaseline="bottom";ctx.fillStyle=ink;ctx.font="600 10px Consolas,monospace";
    ctx.fillText("1 m",10,h-12);ctx.fillRect(10,h-8,keyW,2);ctx.fillRect(10,h-11,1,5);ctx.fillRect(9+keyW,h-11,1,5);
    ctx.textAlign="right";ctx.fillText(portrait?"+X  ↑":"+X  →",w-10,h-7);
  }
  window.LoadWisePlan={draw};
})();
