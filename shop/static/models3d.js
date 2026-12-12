// Original illustrative models. All measurements are in scene units, not sizing data.
import * as T from './three-store.js';

const swatches={Navy:0x182644,Forest:0x123c34,Sky:0x97bce5,Charcoal:0x393738,
  Sage:0x86a394,Natural:0xedd9b5,Clay:0xb66149,White:0xfbfaf0,Black:0x202127};
const cream=0xffe3b4,brass=0xc29762,ink=0x142539,green=0x183e38;
const ease=x=>Math.max(0,Math.min(1,x));

export function create(host,code,size=0) {
  const renderer=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:!!size});
  const width=size || Math.min(1200,Math.round((host.parentElement.clientWidth||500)*devicePixelRatio));
  renderer.setSize(width,size?Math.round(width*2/3):width,false);
  host.replaceChildren(renderer.domElement);
  const scene=new T.Scene(), root=new T.Group();
  const paper=document.createElement('canvas');paper.width=paper.height=512;
  const backdrop=paper.getContext('2d');
  const glow=backdrop.createRadialGradient(175,120,30,255,240,410);
  glow.addColorStop(0,'#fffdf5');
  glow.addColorStop(1,code<'item4'?'#a5b5c6':'#c4ad8e');
  backdrop.fillStyle=glow;backdrop.fillRect(0,0,512,512);
  scene.background=new T.CanvasTexture(paper);
  scene.background.colorSpace=T.SRGBColorSpace;
  scene.add(root);
  const cam=new T.PerspectiveCamera(33,size?1.5:1,.1,60);
  scene.add(new T.HemisphereLight(0xfff8ef,0xe0d3cb,1.7));
  const sun=new T.DirectionalLight(0xfff4e6,2.2);
  sun.position.set(-4,6,4);
  scene.add(sun);
  const rim=new T.DirectionalLight(0xfffaff,2.3);
  rim.position.set(4,3,-4);
  scene.add(rim);
  const group=(parent,x=0,y=0,z=0)=>{
    const g=new T.Group();g.position.set(x,y,z);parent.add(g);return g;
  };
  const material=(colour,metal=0)=>new T.MeshStandardMaterial({color:colour,metalness:metal,roughness:metal?.35:.73});
  const body=material(Object.values(swatches)[+code.slice(-1)] || green);
  if(code==='item7')body.color.set(green);
  const metal=material(brass,.48);
  function mesh(parent,geo,c,x,y,z) {
    const m=new T.Mesh(geo,c.isMaterial?c:material(c));
    m.position.set(x,y,z);parent.add(m);return m;
  }
  function box(parent,c,x,y,z,w,h,d,r=.03){
    return mesh(parent,new T.RoundedBoxGeometry(w,h,d,3,r),c,x,y,z);
  }
  function tube(parent,c,r,...coords){
    const path=new T.CatmullRomCurve3(coords.map(p=>new T.Vector3(...p)));
    return mesh(parent,new T.TubeGeometry(path,40,r,10,false),c,0,0,0);
  }
  const face=document.createElement('canvas');face.width=768;face.height=210;
  const ctx=face.getContext('2d'), texture=new T.CanvasTexture(face);
  texture.colorSpace=T.SRGBColorSpace;
  const print=new T.MeshBasicMaterial({map:texture,transparent:true,depthWrite:false});
  const marks=[];
  function mark(parent,x,y,z,w){
    const tag=mesh(parent,new T.PlaneGeometry(w,w*210/768),print,x,y,z);
    marks.push({tag,x,y,z,w});
    return tag;
  }
  let hinge,needle,stitched=[],sleeves=[],inserts=[];
  const trimBase=code==='item3'?0xe87028:cream;
  const trim=material(trimBase), collars=[];
  let neck;
  function shirt(){
    // A small weave height map gives the cloth relief under the two lights.
    const loom=document.createElement('canvas');loom.width=loom.height=512;
    const brush=loom.getContext('2d'),threads=brush.createImageData(512,512);
    for(let y=0,j=0;y<512;y++)for(let x=0;x<512;x++,j+=4){
      const v=122+43*Math.sin(Math.PI*x/2)*Math.cos(Math.PI*y/2)+21*Math.cos((x-y)*Math.PI/4);
      threads.data[j]=threads.data[j+1]=threads.data[j+2]=v;
      threads.data[j+3]=255;
    }
    brush.putImageData(threads,0,0);body.bumpMap=new T.CanvasTexture(loom);body.bumpScale=.004;
    const jacket=code==='item3',polo=code==='item1',long=jacket||code==='item2';
    // Shaped cross-sections create a tapered waist, curved shoulders and neck.
    const rows=[[-1.66,1.14,.32],[-1.57,1.13,.32],[-.5,1.03,.29],[.58,1.12,.38],
      [1.04,1.14,.34],[1.24,1.03,.32],[1.48,.48,.25],[1.52,.37,.22]];
    const pts=[],tri=[],uv=[];
    const sections=rows.slice(0,-1).flatMap((row,j)=>Array.from({length:6},(_,n)=>
      row.map((v,k)=>v+(rows[j+1][k]-v)*n/6))).concat([rows.at(-1)]);
    sections.forEach(([y,w,d],k)=>{
      for(let i=0;i<=64;i++){
        const a=i*Math.PI/32,s=Math.sin(a),c=Math.cos(a);
        const fold=(.019*Math.sin(a*14+.47*y)+.013*Math.cos(a*21-y*1.8))*ease((1-y)*.65);
        pts.push((w+fold)*Math.sign(s)*Math.abs(s)**.67,y,(d+fold)*Math.sign(c)*Math.abs(c)**.67);
        uv.push(i/64,(y+1.66)/3.18);
        const j=k*65+i,l=j+1;
        if(k&&i<64)tri.push(j-65,l-65,j,l-65,l,j);
      }
    });
    const geo=new T.BufferGeometry();
    geo.setAttribute('uv',new T.Float32BufferAttribute(uv,2));
    geo.setAttribute('position',new T.Float32BufferAttribute(pts,3));geo.setIndex(tri);geo.computeVertexNormals();
    mesh(root,geo,body,0,0,0);
    for(const side of [-1,1]){
      const arm=group(root,side*.95,1.08);
      arm.rotation.z=side*(long?.22:.46);
      const len=long?2.62:1.18;
      const sleeve=mesh(arm,new T.CylinderGeometry(.43,.315,len,48),body,0,-len/2+.10,0);
      sleeve.scale.z=.77;
      const cuff=mesh(arm,new T.CylinderGeometry(.32,.32,.09,48),trim,0,-len+.16,0);
      cuff.scale.z=.79;
      sleeves.push({arm,side,sleeve,cuff,len});
      if(jacket)box(arm,trim,0,0,0,.85,.43,.61,.18);
      const collar=box(root,body,side*.34,1.34,.30,.34,.63,.17,.055);
      collar.rotation.z=side*.52;
      const edge=tube(root,trim,.017,[side*.12,1.65,.37],[side*.23,1.34,.4],[side*.36,1,.4],[side*.58,1.28,.4]);
      collars.push({collar,edge});
      if(!polo && (side===1||jacket)){
        box(root,body,side*.55,.22,.37,.68,.55,.075);
        box(root,trim,side*.55,.46,.418,.67,.028,.012);
      }
    }
    neck=mesh(root,new T.CylinderGeometry(.46,.48,.18,48),body,0,1.53,0);neck.scale.z=.67;
    tube(root,body,.064,[0,1.41,.28],[0,.7,.37],[0,.11,.34],[0,-.8,.29],[0,-1.6,.34]).visible=!polo;
    for(let i=0;i<(polo?2:7);i++)
      mesh(root,new T.CylinderGeometry(.04,.04,.032,24),metal,0,1.03-i*.407,i<3?.437:.39).rotation.x=Math.PI/2;
    mark(root,.55,.69,.428,.71);
    for(let i=0;i<42;i++)stitched.push(box(root,trim,0,-1.54,.37,.01,.047,.01));
    needle=group(root);
    mesh(needle,new T.CylinderGeometry(.02,.004,.45,20),metal,0,.225,0);
    box(needle,ink,0,.52,0,.14,.25,.15);
  }
  function tumbler(p,c){
    for(const [y,r,b,h,col] of [[0,.68,.57,2.76,c],[1.4,.707,.707,.16,ink],[1.26,.695,.695,.058,metal],[-1.38,.57,.56,.08,ink]]){
      mesh(p,new T.CylinderGeometry(r,b,h,80),col,0,y,0);
    }
    box(p,ink,0,1.5,.27,.46,.07,.68);
    const tag=mesh(p,new T.CylinderGeometry(.659,.647,.31,64,1,true,-.82,1.64),print,0,.21,0);
    marks.push({tag,x:0,y:.21,z:0,w:1.14,cup:true});
  }
  function book(p,c){
    box(p,cream,-.16,0,0,2.12,2.98,.34,.07);
    for(const side of [-1,1])box(p,c,-.16,0,side*.194,2.2,3.05,.08,.058);
    box(p,c,-1.25,0,0,.15,3.05,.465,.07);
    box(p,ink,.71,0,0,.076,3.075,.486);
    mesh(p,new T.CylinderGeometry(.094,.094,2.58,36),ink,1.28,.04,0);
    box(p,metal,1.28,.92,.09,.06,.78,.06);
    mesh(p,new T.CylinderGeometry(.1,.1,.08,36),metal,1.28,.36,0);
    mark(p,-.24,.10,.245,1.48);
  }
  function gift(){
    box(root,body,0,-.59,0,3.56,.19,2.76);
    for(const side of [-1,1]){
      box(root,body,0,-.15,side*1.34,3.56,.92,.1);
      box(root,body,side*1.73,-.15,0,.1,.92,2.64);
    }
    box(root,0x152625,0,-.45,0,3.35,.22,2.55);
    const cup=group(root,-1.03,-.035,0);
    cup.scale.setScalar(.72);cup.rotation.x=-Math.PI/2;tumbler(cup,green);
    const notebook=group(root,.62,.046,0);
    notebook.scale.setScalar(.689);notebook.rotation.x=-Math.PI/2;book(notebook,0xb66a4c);
    inserts=[cup,notebook];
    hinge=group(root,0,.42,-1.39);
    box(hinge,body,0,0,1.39,3.62,.2,2.82);
    box(hinge,metal,0,-.109,1.39,3.58,.025,2.785);
    box(hinge,green,0,-.129,1.39,3.43,.023,2.65);
    for(const side of [-1,1]){
      box(hinge,metal,side*1.54,.108,1.39,.017,.014,2.44,.005);
      box(hinge,metal,0,.108,1.39+side*1.22,3.09,.014,.017,.005);
    }
    mark(hinge,0,.105,1.39,2.08).rotation.x=-Math.PI/2;
    mark(hinge,0,-.145,1.39,2.08).rotation.x=Math.PI/2;
    box(root,metal,0,.17,1.4,.49,.2,.048);
  }
  if(code==='item7')gift();
  else if(code==='item6')book(root,body);
  else if(code==='item5'){
    box(root,body,0,-.46,0,2.95,2.5,.54,.20);
    for(const side of [-1,1]){
      const z=side*.25;
      tube(root,ink,.085,[-.72,.5,z],[-.71,1.29,z],[-.42,1.75,z],[0,1.84,z],[.42,1.75,z],[.71,1.29,z],[.72,.5,z]);
    }
    mark(root,0,-.49,.28,1.73);
  }else if(code==='item4')tumbler(root,body);
  else shirt();
  const shade=document.createElement('canvas');shade.width=shade.height=256;
  const brush=shade.getContext('2d'),grad=brush.createRadialGradient(128,128,0,128,128,128);
  grad.addColorStop(0,'rgba(42,24,12,.37)');grad.addColorStop(1,'rgba(42,24,12,0)');
  brush.fillStyle=grad;brush.fillRect(0,0,256,256);
  const floor=mesh(scene,new T.PlaneGeometry(6,hinge?5:2.7),new T.MeshBasicMaterial({
    map:new T.CanvasTexture(shade),transparent:true,depthWrite:false}),0,hinge?-.72:-1.83,0);
  floor.rotation.x=-Math.PI/2;

  function decorate(art,colour,config={}){
    if(swatches[colour])body.color.set(swatches[colour]);
    const {dx=0,dy=0,scale=100,angle=0}=config;
    trim.color.set(({Ivory:cream,Copper:0xc16736,Black:0x10131d})[config.piping]??trimBase);
    for(const {arm,side,sleeve,cuff,len} of sleeves){
      const length=({Long:2.62,Short:1.18})[config.sleeve]||len;
      arm.rotation.z=side*(length>2?.22:.46);
      sleeve.position.y=-length/2+.10;sleeve.scale.y=length/len;
      cuff.position.y=-length+.16;
    }
    for(const {collar,edge} of collars){
      collar.visible=edge.visible=config.collar!=='Band collar';
      collar.material=config.collar==='Contrast collar'?trim:body;
      neck.scale.y=collar.visible?1:1.55;
    }
    for(const {tag,x,y,z,w,cup} of marks){
      const offset=dy*w/175;
      if(cup){
        tag.rotation.y=dx/110;
        tag.position.y=y-offset;
        tag.scale.x=tag.scale.z=1-offset*.058;
        tag.scale.y=scale/100;
      }else{
        const lid=tag.parent===hinge;
        tag.position.set(x+dx*w/210,lid?y:y-offset,lid?z+offset:z);
        tag.scale.setScalar(scale/100);
        tag.rotation.z=-angle*Math.PI/180;
      }
    }
    texture.center.set(.5,.5);
    texture.rotation=code==='item4'?angle*Math.PI/180:0;
    texture.repeat.x=code==='item4'?100/scale:1;
    ctx.clearRect(0,0,768,210);
    if(typeof art==='string'){
      ctx.fillStyle=body.color.getHSL({}).l>.5?'#18364a':'#ffe2ab';
      ctx.textAlign='center';ctx.textBaseline='middle';ctx.font='bold 147px sans-serif';
      ctx.fillText(art,384,110,728);
    }else{
      const ratio=Math.min(768/art.width,210/art.height);
      ctx.drawImage(art,(768-art.width*ratio)/2,(210-art.height*ratio)/2,art.width*ratio,art.height*ratio);
    }
    texture.needsUpdate=true;
    renderer.render(scene,cam);
  }
  function pose(deg,open=0,progress=1,lifted=0){
    root.rotation.y=deg*Math.PI/180;
    if(hinge){
      hinge.rotation.x=-1.76*open;
      inserts.forEach((g,i)=>{
        g.position.y=(i?.046:-.035)+(.55*Math.sin(progress*Math.PI)+lifted*1.7)*open;
        g.position.x=(i?.62:-1.03)+(i?1:-1)*lifted*.59;
        g.rotation.x=-Math.PI/2+lifted*1.17;
      });
      cam.position.set(0,5.3+2.2*open,6.7+2.9*open);cam.lookAt(0,1.28*open,0);
    }else{
      cam.position.set(0,.7,7.75);
      cam.lookAt(0,0,0);
      if(needle){
        const k=ease((progress-.2)/.42);
        sleeves.forEach(({arm,side})=>arm.position.x=side*(.95+1.5*(1-ease(progress*5))));
        stitched.forEach((st,i)=>{
          st.position.set(.077,1.1-i*.065,.46-Math.min(.07,i*.002));
          st.visible=i<k*42;
        });
        needle.visible=k>0&&k<1;needle.position.set(.077,1.1-k*2.7+.12*Math.abs(Math.sin(k*55)),.50);
        print.opacity=ease((progress-.6)*5);
        const focus=size?Math.sin(Math.PI*progress)**2:0;
        cam.position.z-=4.65*focus;
        cam.lookAt(.36*focus,.32*focus,0);
      }
    }
    renderer.render(scene,cam);
  }
  function dispose(){
    body.bumpMap?.dispose();scene.background.dispose();
    scene.traverse(m=>{m.geometry?.dispose();m.material?.map?.dispose();m.material?.dispose();});
    renderer.dispose();renderer.forceContextLoss();host.replaceChildren();
    trim.dispose();body.dispose();metal.dispose();
  }
  return {pose,decorate,dispose};
}
