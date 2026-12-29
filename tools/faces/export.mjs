// One Rocketbox character (MIT, Microsoft) → its bust as plain numbers: node export.mjs character_facial.fbx out.json
globalThis.window=globalThis;globalThis.self=globalThis;globalThis.document={createElementNS:()=>({addEventListener(){},removeEventListener(){}})};
import fs from 'fs';import * as THREE from 'three';import {FBXLoader} from 'three/examples/jsm/loaders/FBXLoader.js';
console.warn=()=>{};
const b=fs.readFileSync(process.argv[2]);const g=new FBXLoader().parse(b.buffer.slice(b.byteOffset,b.byteOffset+b.length),'');
let m;g.traverse(o=>{if(o.isSkinnedMesh&&(!m||o.geometry.attributes.position.count>m.geometry.attributes.position.count))m=o});
const bone={};g.traverse(o=>{if(o.isBone)bone[o.name]=o});g.updateMatrixWorld(true);m.skeleton.update();
const V=()=>new THREE.Vector3(),pos=m.geometry.attributes.position,uv=m.geometry.attributes.uv,N=pos.count;
const turn=(n,a)=>{const x=bone[n];if(!x)throw n;const q=new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0,0,1),a),p=new THREE.Quaternion();x.parent.getWorldQuaternion(p);x.quaternion.premultiply(p.clone().invert().multiply(q).multiply(p));x.updateMatrixWorld(true)};
const dir=n=>{const a=V(),c=V();bone[n].getWorldPosition(a);bone[n.replace('UpperArm','Forearm')].getWorldPosition(c);return Math.atan2(c.y-a.y,c.x-a.x)};
turn('Bip01_L_UpperArm',-1.36-dir('Bip01_L_UpperArm'));{let d=dir('Bip01_R_UpperArm');turn('Bip01_R_UpperArm',(-Math.PI+1.36)-(d>0?d-2*Math.PI:d))}
m.skeleton.update();
const idx=m.geometry.attributes.skinIndex,wt=m.geometry.attributes.skinWeight,bones=m.skeleton.bones;
const under=(x,n)=>{while(x){if(x.name===n)return true;x=x.parent}return false};
const inHead=bones.map(x=>under(x,'Bip01_Head')?1:x.name==='Bip01_Neck'?0.5:0);
const P=new Float64Array(N*3),W=new Float64Array(N),v=V();
for(let i=0;i<N;i++){v.fromBufferAttribute(pos,i);m.applyBoneTransform(i,v);v.applyMatrix4(m.matrixWorld);P.set([v.x,v.y,v.z],i*3);let w=0;for(let k=0;k<4;k++)w+=wt.getComponent(i,k)*inHead[idx.getComponent(i,k)];W[i]=w}
const names=Object.keys(m.morphTargetDictionary).filter(n=>/AA_VI|AK_/.test(n));
const mats=[].concat(m.material).map(x=>x.name),tri=[];
for(const gr of m.geometry.groups)for(let i=gr.start;i<gr.start+gr.count;i+=3)tri.push([mats[gr.materialIndex],i]);
const at=n=>{const p=V();bone[n].getWorldPosition(p);return p.toArray()};
const low=at('Bip01_Neck')[1]-24,keep=tri.filter(([,i])=>Math.min(P[i*3+1],P[i*3+4],P[i*3+7])>low);
const key=new Map(),vert=[],faces={};
const parts={};for(const [mat,i] of keep){const part=mat.replace(/^.*_/,'');(faces[part]??=[]);for(let k=0;k<3;k++){const j=i+k,id=part+[P[j*3],P[j*3+1],P[j*3+2]].map(x=>x.toFixed(3))+[uv.getX(j).toFixed(5),uv.getY(j).toFixed(5)];let n=key.get(id);if(n===undefined){n=vert.length;key.set(id,n);vert.push(j)}faces[part].push(n)}}
const morphs={},d=V();for(const n of names){const a=m.geometry.morphAttributes.position[m.morphTargetDictionary[n]],out=[];vert.forEach((j,n2)=>{v.fromBufferAttribute(pos,j).add(d.fromBufferAttribute(a,j));m.applyBoneTransform(j,v);v.applyMatrix4(m.matrixWorld);v.x-=P[j*3];v.y-=P[j*3+1];v.z-=P[j*3+2];if(v.length()>0.004)out.push([n2,v.x,v.y,v.z])});morphs[n.replace(/^.*(AA_VI|AK)_\d+_/,'')]=out}
fs.writeFileSync(process.argv[3],JSON.stringify({pos:vert.map(j=>[P[j*3],P[j*3+1],P[j*3+2]]),uv:vert.map(j=>[uv.getX(j),uv.getY(j)]),w:vert.map(j=>W[j]),faces,morphs,neck:at('Bip01_Neck'),head:at('Bip01_Head'),eyes:[at('Bip01_LEye'),at('Bip01_REye')]}));
console.log(process.argv[2].split('/').pop(),vert.length,Object.entries(faces).map(([k,x])=>k+':'+x.length/3).join(' '),Object.values(morphs).reduce((a,x)=>a+x.length,0),names.length);
