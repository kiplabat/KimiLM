/* kimi/game 0.9.0 — Apache-2.0 — https://github.com/kiplabat/kimi-game. Built on three.js (MIT). */
import*as ke from"three";var Zs=[{placement:"billboard",count:8,shape:"billboard",note:"on posts along the avenues and at the junctions"},{placement:"vehicle",count:6,shape:"board",note:"the sides of the minibuses in traffic"}];import{game as ia,load as Os,save as Ii,media as oa,sound as _i,ads as _e,stream as Ui}from"kimi/game";import{rng as Yi}from"kimi/game";var se=72,G=8,Q=G*se/2;var st=11,we=se-2*st,bs=3.5,N=h=>-Q+h*se;var Rt=h=>N(h)+se/2,F={towers:0,midrise:1,park:2,plaza:3,compound:4,shops:5,garage:6,gangTower:7,lowrise:8},tt={safehouse:[3,3],plaza:[4,4],garage:[4,3],compound:[6,5],gangTower:[1,6],market:[2,4]};function Js(h=2026){let e=Yi(h),t=[];for(let i=0;i<G;i++){t.push([]);for(let a=0;a<G;a++){let o=Math.max(Math.abs(i-3.5),Math.abs(a-3.5)),n,r=e.next();o<1.6?n=r<.55?F.towers:r<.85?F.midrise:F.shops:o<2.6?n=r<.2?F.towers:r<.55?F.midrise:r<.7?F.park:r<.85?F.shops:F.compound:n=r<.3?F.lowrise:r<.5?F.park:r<.7?F.compound:r<.85?F.midrise:F.shops,t[i].push(n)}}let s=(i,a)=>t[tt[i][0]][tt[i][1]]=a;return s("safehouse",F.shops),s("plaza",F.plaza),s("garage",F.garage),s("compound",F.compound),s("gangTower",F.gangTower),s("market",F.shops),t[2][2]=F.park,t[5][5]=F.park,{use:t,seed:h}}function le(h,e){let t=h*374761393+e*668265263>>>0;return t=Math.imul(t^t>>>13,1274126177)>>>0,((t^t>>>16)>>>0)/4294967296}import*as T from"three";import{BoxGeometry as Ki,Vector3 as ot}from"three";var it=new ot;function ae(h,e,t,s,i,a){let o=2*Math.PI*i/4,n=Math.max(a-2*i,0),r=Math.PI/4;it.copy(e),it[s]=0,it.normalize();let l=.5*o/(o+n),c=1-it.angleTo(h)/r;return Math.sign(it[t])===1?c*l:n/(o+n)+l+l*(1-c)}var be=class h extends Ki{constructor(e=1,t=1,s=1,i=2,a=.1){let o=i*2+1;if(a=Math.min(e/2,t/2,s/2,a),super(1,1,1,o,o,o),this.type="RoundedBoxGeometry",this.parameters={width:e,height:t,depth:s,segments:i,radius:a},o===1)return;let n=this.toNonIndexed();this.index=null,this.attributes.position=n.attributes.position,this.attributes.normal=n.attributes.normal,this.attributes.uv=n.attributes.uv;let r=new ot,l=new ot,c=new ot(e,t,s).divideScalar(2).subScalar(a),u=this.attributes.position.array,d=this.attributes.normal.array,f=this.attributes.uv.array,p=u.length/6,g=new ot,v=.5/o;for(let m=0,x=0;m<u.length;m+=3,x+=2)switch(r.fromArray(u,m),l.copy(r),l.x-=Math.sign(l.x)*v,l.y-=Math.sign(l.y)*v,l.z-=Math.sign(l.z)*v,l.normalize(),u[m+0]=c.x*Math.sign(r.x)+l.x*a,u[m+1]=c.y*Math.sign(r.y)+l.y*a,u[m+2]=c.z*Math.sign(r.z)+l.z*a,d[m+0]=l.x,d[m+1]=l.y,d[m+2]=l.z,Math.floor(m/p)){case 0:g.set(1,0,0),f[x+0]=ae(g,l,"z","y",a,s),f[x+1]=1-ae(g,l,"y","z",a,t);break;case 1:g.set(-1,0,0),f[x+0]=1-ae(g,l,"z","y",a,s),f[x+1]=1-ae(g,l,"y","z",a,t);break;case 2:g.set(0,1,0),f[x+0]=1-ae(g,l,"x","z",a,e),f[x+1]=ae(g,l,"z","x",a,s);break;case 3:g.set(0,-1,0),f[x+0]=1-ae(g,l,"x","z",a,e),f[x+1]=1-ae(g,l,"z","x",a,s);break;case 4:g.set(0,0,1),f[x+0]=1-ae(g,l,"x","y",a,e),f[x+1]=1-ae(g,l,"y","x",a,t);break;case 5:g.set(0,0,-1),f[x+0]=ae(g,l,"x","y",a,e),f[x+1]=1-ae(g,l,"y","x",a,t);break}}static fromJSON(e){return new h(e.width,e.height,e.depth,e.segments,e.radius)}};import{BufferAttribute as Xi,BufferGeometry as Qi,Float32BufferAttribute as ga,InstancedBufferAttribute as va,InterleavedBuffer as xa,InterleavedBufferAttribute as wa,MathUtils as ba,TriangleFanDrawMode as ya,TriangleStripDrawMode as Ma,TrianglesDrawMode as Ta,Vector3 as Ea}from"three";function he(h,e=!1){let t=h[0].index!==null,s=new Set(Object.keys(h[0].attributes)),i=new Set(Object.keys(h[0].morphAttributes)),a={},o={},n=h[0].morphTargetsRelative,r=new Qi;r.morphTargetsRelative=n;let l=0;for(let c=0;c<h.length;++c){let u=h[c],d=0,f=0;if(t!==(u.index!==null))return console.error("THREE.BufferGeometryUtils: .mergeGeometries() failed with geometry at index "+c+". All geometries must have compatible attributes; make sure index attribute exists among all geometries, or in none of them."),null;for(let p in u.attributes){if(!s.has(p))return console.error("THREE.BufferGeometryUtils: .mergeGeometries() failed with geometry at index "+c+'. All geometries must have compatible attributes; make sure "'+p+'" attribute exists among all geometries, or in none of them.'),null;a[p]===void 0&&(a[p]=[]),a[p].push(u.attributes[p]),d++}if(d!==s.size)return console.error("THREE.BufferGeometryUtils: .mergeGeometries() failed with geometry at index "+c+". Make sure all geometries have the same number of attributes."),null;if(n!==u.morphTargetsRelative)return console.error("THREE.BufferGeometryUtils: .mergeGeometries() failed with geometry at index "+c+". .morphTargetsRelative must be consistent throughout all geometries."),null;for(let p in u.morphAttributes){if(!i.has(p))return console.error("THREE.BufferGeometryUtils: .mergeGeometries() failed with geometry at index "+c+".  .morphAttributes must be consistent throughout all geometries."),null;if(u.morphAttributes[p].length!==h[0].morphAttributes[p].length)return console.error("THREE.BufferGeometryUtils: .mergeGeometries() failed with geometry at index "+c+'. All geometries must have the same number of morph targets for the "'+p+'" morph attribute.'),null;o[p]===void 0&&(o[p]=[]),o[p].push(u.morphAttributes[p]),f++}if(f!==i.size)return console.error("THREE.BufferGeometryUtils: .mergeGeometries() failed with geometry at index "+c+". Make sure all geometries have the same number of morph attributes."),null;if(e){let p;if(t)p=u.index.count;else if(u.attributes.position!==void 0)p=u.attributes.position.count;else return console.error("THREE.BufferGeometryUtils: .mergeGeometries() failed with geometry at index "+c+". The geometry must have either an index or a position attribute"),null;r.addGroup(l,p,c),l+=p}}if(t){let c=0,u=[];for(let d=0;d<h.length;++d){let f=h[d].index;for(let p=0;p<f.count;++p)u.push(f.getX(p)+c);c+=h[d].attributes.position.count}r.setIndex(u)}for(let c in a){let u=ei(a[c]);if(!u)return console.error("THREE.BufferGeometryUtils: .mergeGeometries() failed while trying to merge the "+c+" attribute."),null;r.setAttribute(c,u)}for(let c in o){let u=o[c][0].length;if(u!==0){r.morphAttributes=r.morphAttributes||{},r.morphAttributes[c]=[];for(let d=0;d<u;++d){let f=[];for(let g=0;g<o[c].length;++g)f.push(o[c][g][d]);let p=ei(f);if(!p)return console.error("THREE.BufferGeometryUtils: .mergeGeometries() failed while trying to merge the "+c+" morphAttribute."),null;r.morphAttributes[c].push(p)}}}return r}function ei(h){let e,t,s,i=-1,a=0;for(let l=0;l<h.length;++l){let c=h[l];if(e===void 0&&(e=c.array.constructor),e!==c.array.constructor)return console.error("THREE.BufferGeometryUtils: .mergeAttributes() failed. BufferAttribute.array must be of consistent array types across matching attributes."),null;if(t===void 0&&(t=c.itemSize),t!==c.itemSize)return console.error("THREE.BufferGeometryUtils: .mergeAttributes() failed. BufferAttribute.itemSize must be consistent across matching attributes."),null;if(s===void 0&&(s=c.normalized),s!==c.normalized)return console.error("THREE.BufferGeometryUtils: .mergeAttributes() failed. BufferAttribute.normalized must be consistent across matching attributes."),null;if(i===-1&&(i=c.gpuType),i!==c.gpuType)return console.error("THREE.BufferGeometryUtils: .mergeAttributes() failed. BufferAttribute.gpuType must be consistent across matching attributes."),null;a+=c.count*t}let o=new e(a),n=new Xi(o,t,s),r=0;for(let l=0;l<h.length;++l){let c=h[l];if(c.isInterleavedBufferAttribute){let u=r/t;for(let d=0,f=c.count;d<f;d++)for(let p=0;p<t;p++){let g=c.getComponent(d,p);n.setComponent(d+u,p,g)}}else o.set(c.array,r);r+=c.count*t}return i!==void 0&&(n.gpuType=i),n}import{rng as Ji}from"kimi/game";import*as L from"three";import{ads as Ms}from"kimi/game";var kt=(()=>{let e=new Uint8Array(262144),t=(n,r)=>{let l=n*9301+49297,c=new Float32Array(r*r);for(let u=0;u<r*r;u++)l=(l*1103515245+12345)%2147483648,c[u]=l/2147483648;return c},s={},i=(n,r,l,c)=>{let u=s[c+":"+l]??=t(c+l*7,l),d=n*l,f=r*l,p=Math.floor(d),g=Math.floor(f),v=d-p,m=f-g;v=v*v*(3-2*v),m=m*m*(3-2*m);let x=(w,E)=>u[E%l*l+w%l],b=x(p,g)+(x(p+1,g)-x(p,g))*v,M=x(p,g+1)+(x(p+1,g+1)-x(p,g+1))*v;return b+(M-b)*m},a=(n,r,l)=>.5*i(n,r,16,l)+.25*i(n,r,32,l+1)+.125*i(n,r,64,l+2)+.0625*i(n,r,128,l+3);for(let n=0;n<256;n++)for(let r=0;r<256;r++){let l=r/256,c=n/256,u=(n*256+r)*4;e[u]=a(l,c,1)*255/.9375*.9375,e[u+1]=i(l,c,16,11)*255,e[u+2]=a(l,c,21)*255,e[u+3]=255}let o=new L.DataTexture(e,256,256,L.RGBAFormat);return o.wrapS=o.wrapT=L.RepeatWrapping,o.magFilter=L.LinearFilter,o.minFilter=L.LinearMipmapLinearFilter,o.generateMipmaps=!0,o.needsUpdate=!0,o})(),ii=`
uniform sampler2D uNoise;
float h21(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float vnoise(vec2 p){ return texture2D(uNoise, p * 0.0625).g; }
float fbm(vec2 p){ return texture2D(uNoise, p * 0.0625).r; }
float fbm2(vec2 p){ return texture2D(uNoise, p * 0.0625).b; }
`,ye={uNight:{value:0},uTime:{value:0},uDetail:{value:1}},Ie=Q+40,oi=new L.DataTexture(new Uint8Array([255,0,0,255]),1,1);oi.needsUpdate=!0;var Ts={uCityMap:{value:oi},uCityK:{value:new L.Vector4(-Ie,-Ie,2*Ie,2*Ie)}},ai=`
  uniform sampler2D uCityMap; uniform vec4 uCityK;
  vec4 cityMap(vec2 xz) { return texture2D(uCityMap, (xz - uCityK.xy) / uCityK.zw); }
  const vec3 LAMP = vec3(1.0, 0.68, 0.38);`;function ni(h){let t=1024/(2*Ie),s=p=>(p+Ie)*t,i=()=>{let p=document.createElement("canvas");return p.width=p.height=1024,[p,p.getContext("2d")]},[a,o]=i();o.fillStyle="#fff",o.fillRect(0,0,1024,1024);let n=h.colliders.filter(p=>p.y0<.6&&p.y1-p.y0>.5);for(let[p,g,v]of[[6,.42,1.2],[1.5,.38,.25]]){o.filter=`blur(${p}px)`,o.globalAlpha=g,o.fillStyle="#000";for(let m of n)o.fillRect(s(m.x0-v),s(m.z0-v),(m.x1-m.x0+2*v)*t,(m.z1-m.z0+2*v)*t)}o.filter="blur(4px)",o.globalAlpha=.3;for(let[p,g,v]of h.treeSpots??[])o.beginPath(),o.arc(s(p),s(g),2.6*v*t,0,Math.PI*2),o.fill();let[r,l]=i();l.fillStyle="#000",l.fillRect(0,0,1024,1024),l.globalCompositeOperation="lighter";for(let[p,g,v]of h.lampLights){if(g>8)continue;let m=9*t,x=l.createRadialGradient(s(p),s(v),0,s(p),s(v),m);x.addColorStop(0,"rgba(255,255,255,0.9)"),x.addColorStop(.35,"rgba(255,255,255,0.45)"),x.addColorStop(1,"rgba(255,255,255,0)"),l.fillStyle=x,l.beginPath(),l.arc(s(p),s(v),m,0,Math.PI*2),l.fill()}let c=o.getImageData(0,0,1024,1024).data,u=l.getImageData(0,0,1024,1024).data,d=new Uint8Array(1024*1024*4);for(let p=0;p<1024*1024;p++)d[p*4]=c[p*4],d[p*4+1]=u[p*4],d[p*4+3]=255;let f=new L.DataTexture(d,1024,1024,L.RGBAFormat);return f.magFilter=L.LinearFilter,f.minFilter=L.LinearMipmapLinearFilter,f.generateMipmaps=!0,f.needsUpdate=!0,Ts.uCityMap.value=f,f}function ri(h,e){h.vertexShader=h.vertexShader.replace("#include <common>",`#include <common>
varying vec3 vWPos;
varying vec3 vWNrm;
varying float vSeed;
varying float vH;`).replace("#include <worldpos_vertex>",`#include <worldpos_vertex>
      {
        mat4 m = modelMatrix;
        ${e?`#ifdef USE_INSTANCING
 m = modelMatrix * instanceMatrix;
#endif`:""}
        vWPos = (m * vec4(transformed, 1.0)).xyz;
        vWNrm = normalize(mat3(m) * objectNormal);
        vSeed = fract(sin(dot(m[3].xz, vec2(12.9898, 78.233))) * 43758.5453);
        vH = length(m[1].xyz);
      }`)}function li(h){let e=new Uint8Array(G*G*4);for(let i=0;i<G;i++)for(let a=0;a<G;a++){let o=(a*G+i)*4;e[o]=h.use[i][a]*16,e[o+3]=255}let t=new L.DataTexture(e,G,G,L.RGBAFormat);t.magFilter=t.minFilter=L.NearestFilter,t.needsUpdate=!0;let s=new L.MeshStandardMaterial({color:16777215,roughness:.85,metalness:0});return s.onBeforeCompile=i=>{i.uniforms.uBlocks={value:t},i.uniforms.uNoise={value:kt},i.uniforms.uNight=ye.uNight,Object.assign(i.uniforms,Ts),ri(i,!1),i.fragmentShader=i.fragmentShader.replace("#include <common>",`#include <common>
        varying vec3 vWPos; varying vec3 vWNrm; varying float vSeed; varying float vH;
        uniform sampler2D uBlocks; uniform float uNight;
        ${ii}
        ${ai}
        const float HALF = ${Q.toFixed(1)}; const float PITCH = ${se.toFixed(1)};
        float gRough = 0.85;
        vec3 groundCol(vec2 p) {
          float fx = mod(p.x + HALF, PITCH), fz = mod(p.y + HALF, PITCH);
          float dx = min(fx, PITCH - fx), dz = min(fz, PITCH - fz);
          bool outside = abs(p.x) > HALF + 7.0 || abs(p.y) > HALF + 7.0;
          bool rz = dx < 7.0 && abs(p.y) < HALF + 7.0, rx = dz < 7.0 && abs(p.x) < HALF + 7.0;
          float n = fbm(p * 0.35), n2 = vnoise(p * 3.1);
          if (outside && !rz && !rx) {           // dry grass and red soil around the city
            gRough = 1.0;
            return mix(vec3(0.20, 0.16, 0.08), vec3(0.18, 0.22, 0.08), smoothstep(0.35, 0.65, fbm(p * 0.05))) * (0.75 + 0.5 * n);
          }
          if (rz || rx) {                         // asphalt
            vec3 c = vec3(0.055, 0.057, 0.062) * (0.78 + 0.45 * n) + 0.02 * n2;
            c = mix(c, vec3(0.035), smoothstep(0.6, 0.75, fbm(p * 0.08 + 7.0)) * 0.6); // patches
            gRough = 0.78 + 0.2 * n2;
            // puddles and damp patches: darker, and smooth enough to mirror the sky and the lights
            float wet = smoothstep(0.58, 0.66, fbm2(p * 0.045 + 3.0));
            c *= 1.0 - 0.45 * wet;
            gRough = mix(gRough, 0.05, wet);
            bool inter = rz && rx;
            float paint = 0.0;
            if (rz && !inter) {
              paint += step(dx, 0.12) * step(mod(p.y, 9.0), 4.5);      // dashed centre line
              paint += step(abs(dx - 6.3), 0.1);                       // edge lines
              if (dz > 7.6 && dz < 10.6 && dx < 6.0) paint += step(mod(p.x, 1.3), 0.65); // zebra
            }
            if (rx && !inter) {
              paint += step(dz, 0.12) * step(mod(p.x, 9.0), 4.5);
              paint += step(abs(dz - 6.3), 0.1);
              if (dx > 7.6 && dx < 10.6 && dz < 6.0) paint += step(mod(p.y, 1.3), 0.65);
            }
            paint = clamp(paint, 0.0, 1.0) * (0.7 + 0.3 * vnoise(p * 5.0)); // worn paint
            gRough = mix(gRough, 0.55, paint);
            return mix(c, vec3(0.62, 0.62, 0.58), paint);
          }
          if (dx < 11.0 || dz < 11.0) {           // sidewalks with a stone curb
            float d = min(dx, dz);
            if (d < 7.4) { gRough = 0.7; return vec3(0.36, 0.35, 0.33) * (0.9 + 0.2 * n2); }
            vec2 t = fract(p / 1.5);
            float grout = step(t.x, 0.04) + step(t.y, 0.04);
            gRough = 0.8;
            vec3 c = vec3(0.27, 0.26, 0.245) * (0.85 + 0.3 * h21(floor(p / 1.5))) * (0.9 + 0.2 * n);
            return mix(c, vec3(0.12), clamp(grout, 0.0, 1.0) * 0.8);
          }
          // inside a block: what kind?
          vec2 bi = floor((p + HALF) / PITCH);
          float use = floor(texture2D(uBlocks, (bi + 0.5) / ${G.toFixed(1)}).r * 255.0 / 16.0 + 0.5);
          vec2 lp = p - (-HALF + bi * PITCH + PITCH * 0.5);
          if (abs(use - 2.0) < 0.5) {             // park: grass with paths
            float path = step(abs(lp.x), 1.6) + step(abs(lp.y), 1.6) + step(abs(length(lp) - 12.0), 1.5);
            vec3 grass = mix(vec3(0.07, 0.17, 0.04), vec3(0.16, 0.24, 0.06), fbm(p * 0.2)) * (0.8 + 0.4 * n2);
            gRough = mix(0.95, 0.85, clamp(path, 0.0, 1.0));
            return mix(grass, vec3(0.34, 0.27, 0.2) * (0.85 + 0.3 * n2), clamp(path, 0.0, 1.0));
          }
          if (abs(use - 3.0) < 0.5) {             // plaza paving
            vec2 t = fract(lp / 2.0);
            float g = step(t.x, 0.03) + step(t.y, 0.03);
            float ring = step(abs(length(lp) - 9.0), 0.6) + step(abs(length(lp) - 15.0), 0.4);
            vec3 c = mix(vec3(0.36, 0.30, 0.25), vec3(0.42, 0.40, 0.36), h21(floor(lp / 2.0))) * (0.9 + 0.2 * n);
            c = mix(c, vec3(0.55, 0.22, 0.12), clamp(ring, 0.0, 1.0) * 0.7);
            gRough = 0.75;
            return mix(c, vec3(0.15), clamp(g, 0.0, 1.0) * 0.6);
          }
          // concrete yards and alleys, with joints and oil stains
          vec2 t = fract(lp / 4.0);
          float j = step(t.x, 0.015) + step(t.y, 0.015);
          vec3 c = vec3(0.28, 0.28, 0.27) * (0.8 + 0.35 * n);
          c *= 1.0 - smoothstep(0.62, 0.8, fbm(p * 0.3 + 3.0)) * 0.5;
          gRough = 0.9;
          return mix(c, vec3(0.1), clamp(j, 0.0, 1.0) * 0.7);
        }`).replace("#include <map_fragment>",`#include <map_fragment>
        diffuseColor.rgb *= groundCol(vWPos.xz);`).replace("#include <roughnessmap_fragment>",`#include <roughnessmap_fragment>
        roughnessFactor = gRough;
        vec4 cm = cityMap(vWPos.xz);`).replace("#include <emissivemap_fragment>",`#include <emissivemap_fragment>
        totalEmissiveRadiance += diffuseColor.rgb * LAMP * cm.g * cm.g * uNight * 5.0;`).replace("#include <aomap_fragment>",`#include <aomap_fragment>
        reflectedLight.indirectDiffuse *= cm.r; reflectedLight.indirectSpecular *= cm.r;
        reflectedLight.directDiffuse *= mix(1.0, cm.r, 0.5);`)},s.customProgramCacheKey=()=>"city-ground",s}var hi={glass:{ww:2.2,fh:3.8,frame:.06,shop:0,wall:[.16,.2,.24],glassTint:[.1,.16,.2],mullion:1},concrete:{ww:3,fh:3.6,frame:.18,shop:1,wall:[.55,.53,.5],glassTint:[.06,.08,.1],mullion:0},plaster:{ww:3.4,fh:3.4,frame:.24,shop:1,wall:[.7,.62,.5],glassTint:[.05,.07,.08],mullion:0},brick:{ww:3.2,fh:3.5,frame:.22,shop:0,wall:[.45,.22,.14],glassTint:[.05,.07,.08],mullion:0}};function Me(h,e={}){let t=hi[h],s=new L.MeshStandardMaterial({color:16777215,roughness:.8,metalness:0,envMapIntensity:1});return s.onBeforeCompile=i=>{i.uniforms.uNight=ye.uNight,i.uniforms.uDetail=ye.uDetail,i.uniforms.uNoise={value:kt},Object.assign(i.uniforms,Ts),ri(i,!0),i.fragmentShader=i.fragmentShader.replace("#include <common>",`#include <common>
        varying vec3 vWPos; varying vec3 vWNrm; varying float vSeed; varying float vH;
        uniform float uNight, uDetail;
        ${ii}
        ${ai}
        float fRough = 0.8, fMetal = 0.0; vec3 fEmit = vec3(0.0);
        // Interior mapping: a room behind every window, found by casting the view ray into a box
        // (back wall, side walls, floor, ceiling) in the window's own coordinates. No geometry.
        vec3 room(vec2 uv, vec3 n, float w, float h, float dep, vec2 id, float light, vec3 lcol) {
          vec3 t = abs(n.x) > 0.5 ? vec3(0.0, 0.0, 1.0) : vec3(1.0, 0.0, 0.0);
          vec3 V = normalize(vWPos - cameraPosition);
          vec3 r = vec3(dot(V, t) / w, V.y / h, max(dot(V, -n), 0.02) / dep);
          r.xy = sign(r.xy) * max(abs(r.xy), vec2(1e-4));
          vec3 p = vec3(clamp(uv, 0.002, 0.998), 0.0);
          vec3 tt = (vec3(step(0.0, r.x), step(0.0, r.y), 1.0) - p) / r;
          float hue = h21(id + 3.7);
          vec3 wallC = hue < 0.3 ? vec3(0.62, 0.55, 0.45) : hue < 0.55 ? vec3(0.55, 0.57, 0.58) : hue < 0.8 ? vec3(0.45, 0.52, 0.58) : vec3(0.5, 0.56, 0.44);
          vec3 col, hp;
          if (tt.z <= tt.x && tt.z <= tt.y) {
            hp = p + r * tt.z;
            col = wallC;
            if (abs(hp.x - 0.5 + (hue - 0.5) * 0.4) < 0.16 && abs(hp.y - 0.55) < 0.13) col = vec3(0.2, 0.3, 0.4) + 0.4 * vec3(hue, 1.0 - hue, 0.5); // a picture
            if (hp.y < 0.32 && abs(hp.x - 0.5) < 0.3) col = vec3(0.16, 0.12, 0.1);      // a sofa or a desk against it
          } else if (tt.y < tt.x) {
            hp = p + r * tt.y;
            col = r.y < 0.0 ? vec3(0.24, 0.16, 0.1) * (0.8 + 0.25 * h21(floor(hp.xz * vec2(5.0, 3.0)))) : vec3(0.82, 0.8, 0.76);
          } else {
            hp = p + r * tt.x;
            col = wallC * 0.82;
          }
          float lamp = light * (0.55 + 0.7 * smoothstep(0.8, 0.0, length(vec2(hp.x, hp.z) - vec2(0.5, 0.55))));
          vec3 day = vec3(0.5, 0.58, 0.7) * 0.22 * (1.0 - uNight) * (1.0 - 0.55 * hp.z);
          return col * (lcol * lamp + day) * (1.0 - 0.45 * hp.z);
        }
        vec3 facade(vec3 base) {
          vec3 n = normalize(vWNrm);
          if (n.y > 0.5) { fRough = 0.95; return vec3(0.22, 0.22, 0.21) * (0.8 + 0.4 * vnoise(vWPos.xz * 1.7)); }   // roof
          if (n.y < -0.5) { return base * 0.4; }
          float u = abs(n.x) > 0.5 ? vWPos.z : vWPos.x;
          float v = vWPos.y;
          float H = ${e.height?e.height.toFixed(2):"vH"};
          const float WW = ${t.ww.toFixed(2)}; const float FH = ${t.fh.toFixed(2)}; const float FR = ${t.frame.toFixed(2)};
          vec2 cell = vec2(floor(u / WW), floor(v / FH));
          vec2 c = vec2(fract(u / WW), fract(v / FH));
          float grime = 0.85 + 0.3 * vnoise(vec2(u, v) * 0.15) - 0.15 * smoothstep(1.5, 0.0, v);
          vec3 wall = base * grime;
          if (v > H - 0.7) { fRough = 0.8; return wall * 0.75; }                       // parapet
          bool shopFloor = ${t.shop?"v < 4.4":"false"};
          if (shopFloor) {
            if (v > 3.7) { fRough = 0.6; return mix(vec3(0.6, 0.12, 0.08), vec3(0.1, 0.3, 0.55), step(0.5, vSeed)) * 0.8; } // signboard band
            float sc = fract(u / 6.0);
            if (v > 0.15 && v < 3.4 && sc > 0.06 && sc < 0.94) {                      // shop window
              float lit = step(0.35, h21(vec2(floor(u / 6.0), vSeed * 91.0)));
              if (uDetail < 0.5) {
                fRough = 0.05; fMetal = 0.9;
                fEmit = vec3(1.0, 0.78, 0.5) * lit * (0.08 + 0.55 * uNight);
                return vec3(${t.glassTint.map(a=>a.toFixed(3)).join(",")});
              }
              vec2 suv = vec2((sc - 0.06) / 0.88, (v - 0.15) / 3.25);
              vec3 inside = room(suv, n, 6.0 * 0.88, 3.25, 5.0, vec2(floor(u / 6.0), vSeed * 91.0), lit * (0.35 + 0.9 * uNight), vec3(1.0, 0.82, 0.6));
              fRough = 0.04; fMetal = 0.0;
              fEmit = inside;
              return vec3(0.012);
            }
            fRough = 0.7;
            return wall * 0.6;
          }
          ${t.mullion?`
          // glass tower: continuous glass with thin mullions and floor bands
          float mull = step(c.x, FR) + step(abs(c.y - 0.02), 0.03);
          if (mull > 0.5) { fRough = 0.4; fMetal = 0.6; return vec3(0.18, 0.2, 0.22); }
          float lit = step(0.76, h21(cell + vSeed * 37.0));
          vec3 lcol = mix(vec3(1.0, 0.85, 0.6), vec3(0.7, 0.85, 1.0), h21(cell.yx + 3.0));
          if (uDetail < 0.5) {
            fRough = 0.03; fMetal = 1.0;
            fEmit = lcol * lit * uNight * 0.5;
            return vec3(${t.glassTint.map(a=>a.toFixed(3)).join(",")}) * (0.8 + 0.4 * h21(cell * 1.3));
          }
          // tinted, half-mirrored office glass: the sky by day at an angle, the offices behind it
          vec3 inside = room(vec2((c.x - FR) / (1.0 - FR), (c.y - 0.05) / 0.95), n, WW * (1.0 - FR), FH * 0.95, WW * 2.2, cell + vSeed * 7.0, lit * uNight * 1.0, lcol);
          fRough = 0.03; fMetal = 0.55;
          fEmit = inside * 0.55;
          return vec3(${t.glassTint.map(a=>a.toFixed(3)).join(",")}) * (1.6 + 0.6 * h21(cell * 1.3));`:`
          bool win = c.x > FR && c.x < 1.0 - FR && c.y > 0.3 && c.y < 0.86 && v > 1.2;
          if (win) {
            float sill = step(c.y, 0.33);
            if (sill > 0.5) { fRough = 0.6; return vec3(0.75); }
            float lit = step(0.66, h21(cell + vSeed * 37.0));
            vec3 lcol = mix(vec3(1.0, 0.75, 0.45), vec3(0.75, 0.85, 1.0), step(0.8, h21(cell.yx)));
            float curtain = step(0.7, h21(cell * 2.1 + 9.0));
            if (uDetail < 0.5) {
              fRough = 0.06; fMetal = 0.85;
              fEmit = lcol * lit * uNight * (curtain > 0.5 ? 0.25 : 0.55);
              return mix(vec3(${t.glassTint.map(a=>a.toFixed(3)).join(",")}), vec3(0.5, 0.45, 0.38), curtain * 0.6);
            }
            vec2 wuv = vec2((c.x - FR) / (1.0 - 2.0 * FR), (c.y - 0.33) / 0.53);
            vec3 inside = room(wuv, n, WW * (1.0 - 2.0 * FR), FH * 0.53, WW * 1.1, cell + vSeed * 13.0, lit * uNight * 1.3, lcol);
            float blind = step(1.0 - h21(cell * 2.1 + 9.0) * 0.7, wuv.y);              // blinds pulled part way down
            inside = mix(inside, vec3(0.62, 0.58, 0.5) * (0.12 * (1.0 - uNight) + lcol * lit * uNight * 0.45) * (0.85 + 0.15 * step(0.5, fract(wuv.y * 18.0))), blind);
            fRough = 0.04; fMetal = 0.0;
            fEmit = inside;
            return vec3(0.012);
          }
          ${h==="brick"?`
          vec2 b = vec2(u * 4.0 + step(1.0, mod(floor(v * 12.0), 2.0)) * 0.5, v * 12.0);
          float mortar = step(fract(b.x), 0.06) + step(fract(b.y), 0.1);
          float bfar = smoothstep(0.15, 0.5, max(fwidth(b.x), fwidth(b.y))); // too small to draw: blend to the average
          vec3 brick = mix(wall * (0.8 + 0.4 * h21(floor(b))), vec3(0.42, 0.4, 0.36), clamp(mortar, 0.0, 1.0));
          wall = mix(brick, mix(wall, vec3(0.42, 0.4, 0.36), 0.15), bfar);`:""}
          fRough = 0.85;
          return wall;`}
        }
        // far away: the average of wall and glass, so distant towers don't shimmer
        vec3 facadeAA(vec3 base) {
          vec3 n = normalize(vWNrm);
          vec3 c = facade(base);
          if (abs(n.y) > 0.5) return c;
          float u = abs(n.x) > 0.5 ? vWPos.z : vWPos.x;
          float fw = max(fwidth(u / ${t.ww.toFixed(2)}), fwidth(vWPos.y / ${t.fh.toFixed(2)}));
          float far = smoothstep(0.07, 0.28, fw);
          if (far <= 0.0) return c;
          vec3 glass = vec3(${t.glassTint.map(a=>a.toFixed(3)).join(",")});
          vec3 avg = mix(base * 0.9, glass, ${t.mullion?"0.8":"0.4"});
          fEmit = mix(fEmit, vec3(1.0, 0.82, 0.55) * uNight * ${t.mullion?"0.12":"0.13"}, far);
          fRough = mix(fRough, ${t.mullion?"0.15":"0.5"}, far);
          fMetal = mix(fMetal, ${t.mullion?"0.8":"0.3"}, far);
          return mix(c, avg, far);
        }`).replace("#include <color_fragment>",`#include <color_fragment>
        diffuseColor.rgb = facadeAA(diffuseColor.rgb);`).replace("#include <roughnessmap_fragment>",`#include <roughnessmap_fragment>
        roughnessFactor = fRough;`).replace("#include <metalnessmap_fragment>",`#include <metalnessmap_fragment>
        metalnessFactor = fMetal;`).replace("#include <emissivemap_fragment>",`#include <emissivemap_fragment>
        vec3 fn = normalize(vWNrm);
        vec4 cm = cityMap(vWPos.xz + fn.xz * 1.2);
        float low = exp(-max(vWPos.y, 0.0) / 2.2);
        float fAO = abs(fn.y) > 0.5 ? 1.0 : mix(1.0, cm.r, low * 0.8) * mix(0.62, 1.0, smoothstep(0.0, 2.6, vWPos.y));
        totalEmissiveRadiance += fEmit + diffuseColor.rgb * LAMP * cm.g * uNight * 3.0 * exp(-max(vWPos.y - 0.5, 0.0) / 4.0);`).replace("#include <aomap_fragment>",`#include <aomap_fragment>
        reflectedLight.indirectDiffuse *= fAO; reflectedLight.indirectSpecular *= mix(1.0, fAO, 0.5);
        reflectedLight.directDiffuse *= mix(1.0, fAO, 0.35);`)},s.customProgramCacheKey=()=>"city-facade-"+h+(e.height??""),e.height&&(s.color=new L.Color(...t.wall)),s}var ci=Object.fromEntries(Object.entries(hi).map(([h,e])=>[h,e.wall])),ti=new Map;function J(h,e){let t=ti.get(h);return t||(t=e(),ti.set(h,t)),t}var I={concrete:()=>J("concrete",()=>new L.MeshStandardMaterial({color:9078658,roughness:.9})),darkConcrete:()=>J("dconcrete",()=>new L.MeshStandardMaterial({color:4868166,roughness:.95})),plaster:()=>J("plaster",()=>new L.MeshStandardMaterial({color:11050892,roughness:.9})),metal:()=>J("metal",()=>new L.MeshStandardMaterial({color:9212054,roughness:.35,metalness:.9})),darkMetal:()=>J("dmetal",()=>new L.MeshStandardMaterial({color:2763824,roughness:.45,metalness:.8})),wood:()=>J("wood",()=>new L.MeshStandardMaterial({color:9067059,roughness:.75})),rubber:()=>J("rubber",()=>new L.MeshStandardMaterial({color:1315860,roughness:.9})),glass:()=>J("glass",()=>new L.MeshPhysicalMaterial({color:726040,roughness:.05,metalness:.2,transmission:0,transparent:!0,opacity:.55,envMapIntensity:1.6})),foliage:()=>J("foliage",()=>new L.MeshStandardMaterial({color:3104543,roughness:.85,flatShading:!0})),trunk:()=>J("trunk",()=>new L.MeshStandardMaterial({color:4863268,roughness:.95})),lampOn:()=>J("lamp",()=>{let h=new L.MeshStandardMaterial({color:2236962,emissive:16767392,emissiveIntensity:0});return h.userData.night=6,h}),tile:()=>J("tile",()=>{let h=new L.MeshStandardMaterial({color:16777215,roughness:.35});return h.map=ce(256,256,(e,t,s)=>{e.fillStyle="#b9b2a6",e.fillRect(0,0,t,s);for(let i=0;i<4;i++)for(let a=0;a<4;a++){let o=160+(a+i)%2*30+Math.random()*10;e.fillStyle=`rgb(${o},${o-6},${o-14})`,e.fillRect(a*64+2,i*64+2,60,60)}},4),h})};function ce(h,e,t,s=1){let i=document.createElement("canvas");i.width=h,i.height=e,t(i.getContext("2d"),h,e);let a=new L.CanvasTexture(i);return a.colorSpace=L.SRGBColorSpace,a.wrapS=a.wrapT=L.RepeatWrapping,a.repeat.set(s,s),a.anisotropy=8,a}var Zi=8,ys=null;function ui(){if(!ys){let h=Ms.atlas(Zi,{w:512,rh:256,group:"billboards"}),e=new L.CanvasTexture(h.canvas);e.colorSpace=L.SRGBColorSpace,e.anisotropy=8,h.onRedraw=()=>{e.needsUpdate=!0},ys={atlas:h,map:e}}return ys}var si=["STARLINE","NIGHT OWL","BLUE ROUTE","EXPRESS 9","CITY HOPPER","FASTLANE"];function di(h){let e=[["#ffd60a","#e63946","#1d3557"],["#06d6a0","#118ab2","#073b4c"],["#ff006e","#8338ec","#ffbe0b"],["#f77f00","#fcbf49","#003049"]],[t,s,i]=e[h%e.length];return ce(512,128,(a,o,n)=>{a.fillStyle=t,a.fillRect(0,0,o,n),a.fillStyle=s,a.beginPath(),a.moveTo(0,n*.55),a.bezierCurveTo(o*.3,n*.2,o*.6,n*.95,o,n*.45),a.lineTo(o,n),a.lineTo(0,n),a.fill(),a.fillStyle=i,a.fillRect(0,n*.88,o,n*.12),a.font="italic 900 54px system-ui, sans-serif",a.fillStyle="#fff",a.strokeStyle=i,a.lineWidth=6;let r=si[h%si.length];a.font="italic 900 34px system-ui, sans-serif",a.strokeText(r,22,44),a.fillText(r,22,44);let l=Ms.plan(6,"vans","vehicle")[h%6];l&&(a.fillStyle="rgba(0,0,0,.35)",a.fillRect(196,56,300,52),Ms.draw(a,l,198,58,296,48))})}function Es(){return J("soft",()=>ce(64,64,(h,e,t)=>{let s=h.createRadialGradient(e/2,t/2,0,e/2,t/2,e/2);s.addColorStop(0,"rgba(255,255,255,1)"),s.addColorStop(.4,"rgba(255,255,255,0.55)"),s.addColorStop(1,"rgba(255,255,255,0)"),h.fillStyle=s,h.fillRect(0,0,e,t)}))}var Ss=144,Rs=class{constructor(){this.parts=new Map}part(e){let t=this.parts.get(e);return t||(t={pos:[],nrm:[],uv:[],idx:[]},this.parts.set(e,t)),t}quad(e,t,s,i,a,o,n=2){let r=Math.floor((t[0]+i[0])/2/Ss),l=Math.floor((t[2]+i[2])/2/Ss),c=this.part(e+"@"+r+","+l),u=c.pos.length/3;for(let d of[t,s,i,a])c.pos.push(d[0],d[1],d[2]),c.nrm.push(o[0],o[1],o[2]),Math.abs(o[0])>.5?c.uv.push(d[2]/n,d[1]/n):Math.abs(o[1])>.5?c.uv.push(d[0]/n,d[2]/n):c.uv.push(d[0]/n,d[1]/n);c.idx.push(u,u+1,u+2,u,u+2,u+3)}box(e,t,s,i,a,o,n,r=2){let l=typeof n=="string"?{px:n,nx:n,py:n,ny:n,pz:n,nz:n}:n;l.px&&this.quad(l.px,[i,t,o],[i,t,s],[i,a,s],[i,a,o],[1,0,0],r),l.nx&&this.quad(l.nx,[e,t,s],[e,t,o],[e,a,o],[e,a,s],[-1,0,0],r),l.py&&this.quad(l.py,[e,a,o],[i,a,o],[i,a,s],[e,a,s],[0,1,0],r),l.ny&&this.quad(l.ny,[e,t,s],[i,t,s],[i,t,o],[e,t,o],[0,-1,0],r),l.pz&&this.quad(l.pz,[e,t,o],[i,t,o],[i,a,o],[e,a,o],[0,0,1],r),l.nz&&this.quad(l.nz,[i,t,s],[e,t,s],[e,a,s],[i,a,s],[0,0,-1],r)}slope(e,t,s,i,a,o=2){let n=new T.Vector3(...s).sub(new T.Vector3(...t)),r=new T.Vector3(...a).sub(new T.Vector3(...t)),l=new T.Vector3().crossVectors(r,n).normalize();this.quad(e,t,s,i,a,[l.x,l.y,l.z],o)}meshes(e){let t=[];for(let[s,i]of this.parts){let a=s.split("@")[0],o=new T.BufferGeometry;o.setAttribute("position",new T.Float32BufferAttribute(i.pos,3)),o.setAttribute("normal",new T.Float32BufferAttribute(i.nrm,3)),o.setAttribute("uv",new T.Float32BufferAttribute(i.uv,2)),o.setIndex(i.idx),o.computeBoundingSphere();let n=new T.Mesh(o,e[a]??I.concrete());n.castShadow=n.receiveShadow=!0,n.name=a,t.push(n)}return t}},De=class{constructor(e,t,s,i={}){this.i=e.three.instances(t,s,{shadow:i.shadow!==!1,far:i.far??300,near:i.near??35}),this.farK=i.farK??1}add(e,t,s,i=1,a=1,o=1,n=0,r=null){this.i.add(e,t,s,{scale:[i,a,o],rotY:n,color:r??void 0})}setView(e){this.i.opts.far=e*this.farK}},Ue=()=>{let h=new T.BoxGeometry(1,1,1);return h.translate(0,.5,0),h},zt=class{constructor(e,t,s,i){this.g=e,this.scene=t,this.plan=s,this.sky=i,this.root=new T.Group,this.three=e.three.scene,this.b=new Rs,this.r=Ji(s.seed),this.surfaces=[],this.covers=[],this.interiors=[],this.spots={},this.pickupSpots=[],this.parking=[],this.sidewalkLoops=[],this.lampLights=[],this.colliders=[],this.inst={glass:new De(e,Ue(),Me("glass"),{farK:1.15,near:90}),concrete:new De(e,Ue(),Me("concrete"),{farK:1.15,near:90}),plaster:new De(e,Ue(),Me("plaster"),{farK:1.15,near:90}),brick:new De(e,Ue(),Me("brick"),{farK:1.15,near:90})},this.statics=new T.Group,this.props={},this.build()}solid(e,t,s,i,a,o,n=["wall"]){let r=i-e,l=a-t,c=o-s;if(r<=0||l<=0||c<=0)return null;let u=this.scene.add({at:[(e+i)/2,(t+a)/2,(s+o)/2],box:[r,l,c],tags:n,solid:!0,static:!0,hidden:!0});return this.colliders.push({x0:e,y0:t,z0:s,x1:i,y1:a,z1:o,e:u}),l>=.9&&t<.5&&r<14&&c<14&&this.addCover(e,s,i,o),u}slab(e,t,s,i,a,o){return this.scene.add({at:[(e+i)/2,(t+a)/2,(s+o)/2],box:[i-e,a-t,o-s],tags:["prop","slab"],static:!0,hidden:!0})}post(e,t,s,i=4,a=["prop"]){return this.scene.add({at:[e,i/2,t],radius:s,capsule:[s,i],height:i/2,tags:a,solid:!0,static:!0,hidden:!0})}addCover(e,t,s,i){let a=(e+s)/2,o=(t+i)/2,n=.7;this.covers.push([e-n,o,-1,0],[s+n,o,1,0],[a,t-n,0,-1],[a,i+n,0,1])}groundAt(e,t,s=0,i=.75){let a=0;for(let o of this.surfaces){if(e<o.x0||e>o.x1||t<o.z0||t>o.z1)continue;let n=o.y;if(o.ramp){let r=o.ramp==="z"?(t-o.z0)/(o.z1-o.z0):(e-o.x0)/(o.x1-o.x0);n=o.y0+(o.y1-o.y0)*Math.max(0,Math.min(1,r))}n<=s+i&&n>a&&(a=n)}return a}build(){let{three:e}=this,t=new T.Mesh(new T.PlaneGeometry(1600,1600,1,1),li(this.plan));t.rotation.x=-Math.PI/2,t.receiveShadow=!0,e.add(t),this.ground=t;for(let a=0;a<G;a++)for(let o=0;o<G;o++)this.block(a,o,this.plan.use[a][o]);this.streets(),this.edges(),this.mountains();let s={concrete:I.concrete(),dark:I.darkConcrete(),plaster:I.plaster(),metal:I.metal(),darkMetal:I.darkMetal(),wood:I.wood(),tile:I.tile(),glass:I.glass(),shopFacade:Me("plaster",{height:5.2}),brickFacade:Me("brick",{height:8.5}),lobbyFacade:Me("concrete",{height:6.5}),lamp:I.lampOn(),ceilLamp:(()=>{let a=I.lampOn().clone();return a.userData.night=3,a.emissive.set(16773590),a})(),corrugated:new T.MeshStandardMaterial({color:10133670,roughness:.5,metalness:.7,map:ce(64,64,(a,o,n)=>{for(let r=0;r<o;r+=8){let l=a.createLinearGradient(r,0,r+8,0);l.addColorStop(0,"#777"),l.addColorStop(.5,"#ddd"),l.addColorStop(1,"#777"),a.fillStyle=l,a.fillRect(r,0,8,n)}})})};this.sky.lamps.push(s.lamp,s.ceilLamp);for(let a of this.b.meshes(s))e.add(a);e.add(this.statics),this.baked=this.g.three.bake(this.statics,{cell:Ss});let i=new Set(["metal","darkMetal","wood","tile","lamp","ceilLamp","corrugated"]);this.detail=[...e.children.filter(a=>a.isMesh&&i.has(a.name)),...this.baked.meshes.filter(a=>a.material.userData.detail)],this.detailFar=160,this.buildNav(),this.cityMap=ni(this)}cullDetail(e){let t=e.position,s=this.detailFar;for(let i of this.detail){let a=i.geometry.boundingSphere,o=Math.hypot(a.center.x-t.x,a.center.z-t.z)-a.radius;i.visible=o<s}}setView(e){this.detailFar=Math.min(200,e*.6);for(let t of Object.values(this.inst))t.setView(e);for(let t of Object.values(this.props))t.setView(e)}prop(e,t,s,i={}){return this.props[e]||(this.props[e]=new De(this.g,t(),typeof s=="function"?s():s,{farK:.6,near:75,...i})),this.props[e]}tower(e,t,s,i,a,o,n=0){let r=s-e,l=i-t,c=ci[o],u=.85+this.r.next()*.3,d=o==="glass"?[c[0]*u,c[1]*u,c[2]*u]:c.map(g=>Math.min(1,g*u));if(this.inst[o].add((e+s)/2,n,(t+i)/2,r,a,l,0,d),this.solid(e,n,t,s,n+a,i,["wall","building"]),a<45&&r>8&&l>8){let g=this.prop("ac",()=>Ue(),I.metal(),{farK:.5}),v=1+Math.floor(this.r.next()*3);for(let m=0;m<v;m++)g.add(e+2+this.r.next()*(r-4),n+a,t+2+this.r.next()*(l-4),1.6,1.1,1.2);this.r.next()<.45&&this.prop("tank",()=>{let x=new T.CylinderGeometry(.9,.9,1.8,14);return x.translate(0,.9,0),x},new T.MeshStandardMaterial({color:2042422,roughness:.6})).add(e+3,n+a,i-3)}else a>=45&&(this.prop("antenna",()=>{let m=new T.CylinderGeometry(.08,.15,1,6);return m.translate(0,.5,0),m},I.darkMetal()).add((e+s)/2,n+a,(t+i)/2,1,6+this.r.next()*8,1),this.prop("beacon",()=>new T.SphereGeometry(.25,8,6),()=>{let m=new T.MeshStandardMaterial({color:3342336,emissive:16719904,emissiveIntensity:0});return m.userData.night=8,this.sky.lamps.push(m),m},{shadow:!1}).add((e+s)/2,n+a+14,(t+i)/2));let f=a>10&&a<40,p=f?this.r.next():1;p<.18&&this.r.next(),(p<.18||f&&le(Math.round(e),Math.round(t))<.16)&&this.billboard((e+s)/2,n+a,t+1)}billboard(e,t,s){let i=new T.Group,{atlas:a,map:o}=ui();this.adMat||(this.adMat=new T.MeshStandardMaterial({map:o,emissive:16777215,emissiveMap:o,emissiveIntensity:0,roughness:.5}),this.adMat.userData.night=.9,this.sky.lamps.push(this.adMat),this.adSlots=[],this.adNext=0);let n=this.adNext++,[r,l]=a.row(n),c=new T.PlaneGeometry(10,5),u=c.attributes.uv;for(let v=0;v<u.count;v++)u.setY(v,r+(l-r)*u.getY(v));let d=new T.Mesh(c,this.adMat);d.name="billboard",this.adSlots.push({x:e,y:t+4.5,z:s,nx:0,ny:0,nz:-1,w:10,h:5,placement:"billboard",get creative(){return a.creatives[n%a.rows]}}),d.position.set(0,4.5,0),d.rotation.y=Math.PI;let f=new T.Mesh(new T.BoxGeometry(10.4,5.4,.3),I.darkMetal());f.position.set(0,4.5,.2);let p=new T.Mesh(new T.BoxGeometry(.3,2,.3),I.darkMetal());p.position.set(-3,1,.2);let g=p.clone();g.position.x=3,i.add(d,f,p,g),i.position.set(e,t,s),i.traverse(v=>{v.castShadow=!0}),this.statics.add(i)}room(e,t,s,i,a,o,n={}){let l=n.facade??"shopFacade",c=n.inside??"plaster",u={s:{a:[e,t],b:[s,t],out:"nz"},n:{a:[e,i],b:[s,i],out:"pz"},w:{a:[e,t],b:[e,i],out:"nx"},e:{a:[s,t],b:[s,i],out:"px"}};for(let[v,m]of Object.entries(u)){let x=v==="s"||v==="n",b=x?s-e:i-t,M=o.filter(y=>y.side===v).map(y=>[b/2+(y.at??0)-y.width/2,b/2+(y.at??0)+y.width/2,y]);M.sort((y,R)=>y[0]-R[0]);let w=[],E=0;for(let[y,R]of M)y>E&&w.push([E,y]),E=R;E<b&&w.push([E,b]);let S=y=>({px:y==="px"?l:c,nx:y==="nx"?l:c,pz:y==="pz"?l:c,nz:y==="nz"?l:c,py:"dark",ny:null});for(let[y,R]of w){let k,z,D,_;if(x?(k=m.a[0]+y,D=m.a[0]+R,z=m.a[1]-.35/2,_=m.a[1]+.35/2):(z=m.a[1]+y,_=m.a[1]+R,k=m.a[0]-.35/2,D=m.a[0]+.35/2),n.glassSide===v){this.b.box(k,0,z,D,a,_,{px:"glass",nx:"glass",pz:"glass",nz:"glass",py:"dark"});for(let oe=0;oe<=(R-y)/3;oe++){let te=y+oe*3;x?this.b.box(m.a[0]+te-.08,0,z-.05,m.a[0]+te+.08,a,_+.05,"darkMetal"):this.b.box(k-.05,0,m.a[1]+te-.08,D+.05,a,m.a[1]+te+.08,"darkMetal")}}else this.b.box(k,0,z,D,a,_,S(m.out));this.solid(k,0,z,D,a,_,["wall"])}for(let[y,R,k]of M){let z=k.height??Math.min(a,k.width>4?4.6:2.8);z<a&&(x?this.b.box(m.a[0]+y,z,m.a[1]-.35/2,m.a[0]+R,a,m.a[1]+.35/2,S(m.out)):this.b.box(m.a[0]-.35/2,z,m.a[1]+y,m.a[0]+.35/2,a,m.a[1]+R,S(m.out))),k.width>4&&(x?this.b.box(m.a[0]+y,z-.6,m.a[1]-.35,m.a[0]+R,z,m.a[1]+.35,"corrugated"):this.b.box(m.a[0]-.35,z-.6,m.a[1]+y,m.a[0]+.35,z,m.a[1]+R,"corrugated"));let D=(y+R)/2,_=x?[m.a[0]+D,m.a[1]]:[m.a[0],m.a[1]+D];(this.doors??=[]).push(_)}}this.b.box(e,0,t,s,.03,i,{py:n.floor??"tile"},2),this.b.box(e-.35/2,a,t-.35/2,s+.35/2,a+.4,i+.35/2,{py:"dark",ny:"plaster",px:l,nx:l,pz:l,nz:l});let d=[],f=Math.max(1,Math.round((s-e)/8)),p=Math.max(1,Math.round((i-t)/8));for(let v=0;v<f;v++)for(let m=0;m<p;m++){let x=e+(v+.5)*(s-e)/f,b=t+(m+.5)*(i-t)/p;this.b.box(x-.6,a-.08,b-.25,x+.6,a,b+.25,{ny:"ceilLamp",px:"metal",nx:"metal",pz:"metal",nz:"metal"}),d.push([x,a-.4,b])}let g={x0:e,z0:t,x1:s,z1:i,h:a,lamps:d,name:n.name};return this.interiors.push(g),g}crate(e,t,s=1.2,i=1,a=["prop","cover"]){let o=this.prop("crate",()=>{let n=new be(1,1,1,1,.04);return n.translate(0,.5,0),n},I.wood());for(let n=0;n<i;n++)o.add(e,n*s,t,s,s,s,(le(e,t+n)-.5)*.4);this.solid(e-s/2,0,t-s/2,e+s/2,s*i,t+s/2,a)}container(e,t,s,i){let a=this.prop("container",()=>Ue(),()=>new T.MeshStandardMaterial({color:16777215,roughness:.55,metalness:.5,map:ce(128,64,(r,l,c)=>{r.fillStyle="#ddd",r.fillRect(0,0,l,c);for(let u=0;u<l;u+=6)r.fillStyle=u%12?"#bbb":"#f2f2f2",r.fillRect(u,0,3,c)})})),[o,n]=s?[6,2.5]:[2.5,6];a.add(e,0,t,o,2.6,n,0,i),this.solid(e-o/2,0,t-n/2,e+o/2,2.6,t+n/2,["wall","cover"])}barrier(e,t,s){let i=this.prop("barrier",()=>{let n=new T.CylinderGeometry(.25,.4,.9,4,1);return n.rotateY(Math.PI/4),n.scale(1,1,1),n.translate(0,.45,0),n},I.concrete()),[a,o]=s?[2.2,.6]:[.6,2.2];i.add(e,0,t,a*1.4,1,o*1.4),this.solid(e-a/2,0,t-o/2,e+a/2,.95,t+o/2,["prop","cover"])}tree(e,t,s=1){this.prop("trunk",()=>{let o=new T.CylinderGeometry(.16,.26,1,7);return o.translate(0,.5,0),o},I.trunk()).add(e,0,t,s,3.2*s,s),this.prop("crown",()=>{let o=[];for(let r=0;r<3;r++){let l=new T.IcosahedronGeometry(1,1),c=l.attributes.position;for(let u=0;u<c.count;u++){let d=.8+.35*le(u*7+r,u*3);c.setXYZ(u,c.getX(u)*d,c.getY(u)*d*.6,c.getZ(u)*d)}l.translate((r-1)*.9,r===1?.35:0,r%2*.6-.3),o.push(l.index?l.toNonIndexed():l)}let n=he(o);return n.computeVertexNormals(),n.translate(0,3.6,0),n},I.foliage()).add(e,0,t,s*1.25,s,s*1.25,le(e,t)*6.28,[.75+le(t,e)*.4,.85+le(e+1,t)*.3,.7]),this.post(e,t,.3*s,3.5,["prop","tree"]),(this.treeSpots??=[]).push([e,t,s])}lamp(e,t,s){this.prop("lampPole",()=>{let o=new T.CylinderGeometry(.07,.11,7,8);o.translate(0,3.5,0);let n=new T.BoxGeometry(1.8,.1,.12);return n.translate(.85,7,0),he([o,n])},I.darkMetal()).add(e,0,t,1,1,1,s),this.prop("lampHead",()=>{let o=new T.BoxGeometry(.6,.12,.3);return o.translate(1.6,6.9,0),o},I.lampOn(),{shadow:!1}).add(e,0,t,1,1,1,s),this.lampLights.push([e+Math.cos(-s)*1.6,6.6,t+Math.sin(-s)*1.6]),this.post(e,t,.15,7,["prop","pole"])}bench(e,t,s){this.prop("bench",()=>{let a=new T.BoxGeometry(1.8,.08,.45);a.translate(0,.45,0);let o=new T.BoxGeometry(1.8,.4,.06);o.translate(0,.75,-.2);let n=new T.BoxGeometry(.08,.45,.45);n.translate(-.8,.22,0);let r=n.clone();return r.translate(1.6,0,0),he([a,o,n,r])},I.wood()).add(e,0,t,1,1,1,s)}kiosk(e,t,s,i){let a=new T.Group,o=new T.Mesh(new T.BoxGeometry(3,1.05,1.4),I.wood());o.position.y=.52;let n=new T.Mesh(new T.BoxGeometry(3.6,.06,2.6),J("kioskRoof"+i,()=>{let l=new T.MeshStandardMaterial({color:i,roughness:.45,metalness:.6});return l.userData.detail=!0,l}));n.position.set(0,2.5,.2),n.rotation.x=.15,a.add(o,n);for(let l of[-1.6,1.6])for(let c of[-.9,1.2]){let u=new T.Mesh(new T.CylinderGeometry(.05,.05,2.5,6),I.darkMetal());u.position.set(l,1.25,c),a.add(u)}for(let l=0;l<6;l++){let c=Math.floor(le(e+l,t)*8)/8,u=new T.Mesh(new T.BoxGeometry(.3,.25,.3),J("goods"+c,()=>{let d=new T.MeshStandardMaterial({color:new T.Color().setHSL(c,.7,.5),roughness:.6});return d.userData.detail=!0,d}));u.position.set(-1.2+l*.48,1.18,-.2),a.add(u)}a.position.set(e,0,t),a.rotation.y=s,a.traverse(l=>{l.castShadow=l.receiveShadow=!0}),this.statics.add(a);let r=Math.abs(Math.sin(s))>.5;this.solid(e-(r?.7:1.5),0,t-(r?1.5:.7),e+(r?.7:1.5),1.05,t+(r?1.5:.7),["prop","cover"])}block(e,t,s){let i=Rt(e),a=Rt(t),o=i-we/2,n=i+we/2,r=a-we/2,l=a+we/2,c=this.r,u=`${e},${t}`,d=p=>tt[p][0]===e&&tt[p][1]===t,f=se/2-st+2;if(this.sidewalkLoops.push([[i-f,a-f],[i+f,a-f],[i+f,a+f],[i-f,a+f]]),s===F.towers)if(c.next()<.5){let g=o+we*(.4+c.next()*.2);this.tower(o,r,g-3,l,40+c.next()*60,c.pick(["glass","glass","concrete"])),this.tower(g+3,r,n,l,30+c.next()*50,c.pick(["glass","concrete"]))}else{let g=4+c.next()*6;this.tower(o+g,r+g,n-g,l-g,55+c.next()*50,"glass"),this.parking.push([o+2,r+1.5,0],[n-6,r+1.5,0])}else if(s===F.midrise||s===F.lowrise){let p=s===F.midrise?2:3,g=we/p;for(let v=0;v<p;v++)for(let m=0;m<p;m++){if(s===F.lowrise&&c.next()<.2){this.tree(o+(v+.5)*g,r+(m+.5)*g,1.2);continue}let x=s===F.midrise?2.5:3,b=s===F.midrise?12+c.next()*22:5+c.next()*6;this.tower(o+v*g+x,r+m*g+x,o+(v+1)*g-x,r+(m+1)*g-x,b,c.pick(s===F.midrise?["concrete","plaster","brick"]:["plaster","plaster","brick"]))}}else if(s===F.park){for(let p=0;p<14;p++){let g=c.next()*Math.PI*2,v=6+c.next()*18,m=i+Math.cos(g)*v,x=a+Math.sin(g)*v;Math.abs(m-i)<3||Math.abs(x-a)<3||Math.abs(Math.hypot(m-i,x-a)-12)<2.5||this.tree(m,x,.9+c.next()*.7)}for(let p=0;p<6;p++){let g=p/6*Math.PI*2;this.bench(i+Math.cos(g)*14.2,a+Math.sin(g)*14.2,-g-Math.PI/2)}this.fountain(i,a,3.5)}else s===F.plaza?this.plaza(i,a):s===F.compound?this.compound(i,a,o,r,n,l,d("compound")):s===F.shops?this.shopRow(i,a,o,r,n,l,d("safehouse"),d("market")):s===F.garage?this.garage(i,a,o,r,n,l):s===F.gangTower&&this.gangTower(i,a,o,r,n,l)}fountain(e,t,s){let i=new T.Mesh(new T.TorusGeometry(s,.35,10,40),I.concrete());i.rotation.x=Math.PI/2,i.position.set(e,.45,t);let a=new T.Mesh(new T.CircleGeometry(s,40),new T.MeshStandardMaterial({color:1920875,roughness:.05,metalness:.3,envMapIntensity:1.5}));a.rotation.x=-Math.PI/2,a.position.set(e,.55,t);let o=new T.Mesh(new T.CylinderGeometry(.35,.6,2.4,12),I.concrete());o.position.set(e,1.2,t);for(let n of[i,a,o])n.castShadow=n.receiveShadow=!0,this.statics.add(n);this.solid(e-s,0,t-s,e+s,.8,t+s,["prop"]),this.post(e,t,.6,2.4,["prop"]),this.fountains=[...this.fountains??[],[e,t]]}plaza(e,t){let s=new T.Mesh(new T.CylinderGeometry(3,3.4,1.2,8),I.concrete());s.position.set(e,.6,t);let i=new T.Mesh(new T.CylinderGeometry(.4,1.1,14,4),new T.MeshStandardMaterial({color:12035466,roughness:.7}));i.position.set(e,8.2,t),i.rotation.y=Math.PI/4;let a=new T.Mesh(new T.OctahedronGeometry(.9),(()=>{let n=new T.MeshStandardMaterial({color:16765286,emissive:16765286,emissiveIntensity:0,metalness:.8,roughness:.2});return n.userData.night=3,this.sky.lamps.push(n),n})());a.position.set(e,15.8,t);for(let n of[s,i,a])n.castShadow=n.receiveShadow=!0,this.statics.add(n);this.solid(e-3,0,t-3,e+3,1.2,t+3,["prop","cover"]),this.post(e,t,1.1,15,["prop"]);let o=[14034984,2792847,16032353,4553629,15320170,6966419];for(let n=0;n<6;n++){let r=n/6*Math.PI*2+.3;this.kiosk(e+Math.cos(r)*19,t+Math.sin(r)*19,-r+Math.PI/2,o[n])}for(let n=0;n<8;n++){let r=n/8*Math.PI*2;this.barrier(e+Math.cos(r)*11,t+Math.sin(r)*11,Math.abs(Math.cos(r))<.5)}for(let[n,r]of[[-20,-20],[20,-20],[-20,20],[20,20]])this.b.box(e+n-1.6,0,t+r-1.6,e+n+1.6,.7,t+r+1.6,"concrete"),this.solid(e+n-1.6,0,t+r-1.6,e+n+1.6,.7,t+r+1.6,["prop","cover"]),this.tree(e+n,t+r,1.1);this.spots.plaza=[e,t]}compound(e,t,s,i,a,o,n){this.b.box(s,0,o-.4,a,2.8,o,"dark"),this.solid(s,0,o-.4,a,2.8,o),this.b.box(s,0,i,s+.4,2.8,o,"dark"),this.solid(s,0,i,s+.4,2.8,o),this.b.box(a-.4,0,i,a,2.8,o,"dark"),this.solid(a-.4,0,i,a,2.8,o),this.b.box(s,0,i,e-9/2,2.8,i+.4,"dark"),this.solid(s,0,i,e-9/2,2.8,i+.4),this.b.box(e+9/2,0,i,a,2.8,i+.4,"dark"),this.solid(e+9/2,0,i,a,2.8,i+.4);let u=e-15,d=e+15,f=t+2,p=t+22,g=this.room(u,f,d,p,8.5,[{side:"s",at:-6,width:7},{side:"e",at:4,width:2.2}],{facade:"brickFacade",inside:"concrete",floor:"concrete",name:"warehouse"});for(let x of[-9,-3,3,9])this.b.box(e+x-.6,0,t+9,e+x+.6,3.2,t+17,{px:"metal",nx:"metal",py:"wood",pz:"metal",nz:"metal"}),this.solid(e+x-.6,0,t+9,e+x+.6,3.2,t+17,["wall","cover"]);this.crate(e-11,t+5,1.2,2),this.crate(e+12,t+6,1.2,1),this.crate(e+1,t+5.5,1.4,1);let v=[[.75,.2,.15],[.15,.35,.65],[.2,.5,.3],[.8,.55,.1]];this.container(e-18,t-10,!1,v[0]),this.container(e-13,t-14,!0,v[1]),this.container(e+16,t-8,!1,v[2]),this.container(e+10,t-15,!0,v[3]),this.crate(e-6,t-8),this.crate(e+5,t-6,1.2,2),this.crate(e-2,t-15),this.barrier(e,t-19,!0);let m={center:[e,t],gate:[e,i-2],inside:[e,t+12],yard:[e,t-9],room:g};n&&(this.spots.compound=m),(this.spots.compounds??=[]).push(m),this.pickupSpots.push([e+13,t+20],[e-13,t+4])}shopRow(e,t,s,i,a,o,n,r){let l=we/4;for(let c=0;c<4;c++){let u=s+c*l+.6,d=s+(c+1)*l-.6,f=n&&c===3,p=[{side:"s",at:0,width:f?2.2:3}];f&&p.push({side:"e",at:-1,width:4.2});let g=this.room(u,i,d,i+14,5.2,p,{name:f?"safehouse":r?"market":"shop"}),v=(u+d)/2;f?(this.b.box(u+.4,0,i+11.4,u+3.6,2.4,i+13.6,{px:"darkMetal",nx:"darkMetal",py:"darkMetal",pz:"darkMetal",nz:"darkMetal"}),this.solid(u+.4,0,i+11.4,u+3.6,2.4,i+13.6,["wall","locker"]),this.b.box(d-3.5,0,i+10.5,d-.6,.8,i+12.2,"wood"),this.solid(d-3.5,0,i+10.5,d-.6,.8,i+12.2,["prop","cover"]),this.spots.safehouse={door:[v,i-2],inside:[v,i+6],locker:[u+2,i+10.4],garage:[d+4,i+6],room:g}):(this.b.box(u+1,0,i+6,d-1,1.05,i+7,{px:"wood",nx:"wood",py:"wood",pz:"wood",nz:"wood"}),this.solid(u+1,0,i+6,d-1,1.05,i+7,["prop","cover"]),this.b.box(u+.4,0,i+12.6,d-.4,2.6,i+13.6,{pz:"wood",nz:"wood",py:"wood",px:"wood",nx:"wood"}),this.solid(u+.4,0,i+12.6,d-.4,2.6,i+13.6),this.pickupSpots.push([v,i+10])),r&&(this.spots.market??=[]).push([v,i-2])}this.b.box(s,3.3,i-2.2,a,3.45,i,{py:"darkMetal",ny:"darkMetal",nz:"darkMetal"}),this.tower(s+2,i+18,e-2,o-2,14+this.r.next()*14,this.r.pick(["concrete","plaster"])),this.tower(e+2,i+18,a-2,o-2,10+this.r.next()*18,this.r.pick(["brick","plaster"])),this.parking.push([s+4,i-5.4,0],[a-12,i-5.4,0])}garage(e,t,s,i,a,o){let r=s+2,l=a-2,c=i+2,u=o-2,d=7,f=l-d,p=c+4,g=u-2;this.b.box(r,8-.5,c,f,8,u,{py:"concrete",ny:"dark",px:"concrete",nx:"concrete",pz:"concrete",nz:"concrete"},4),this.b.box(f,8-.5,c,l,8,p,{py:"concrete",ny:"dark",px:"concrete",nz:"concrete",pz:"concrete"},4),this.b.box(f,8-.5,g,l,8,u,{py:"concrete",ny:"dark",px:"concrete",nz:"concrete",pz:"concrete"},4),this.surfaces.push({x0:r,x1:f,z0:c,z1:u,y:8},{x0:f,x1:l,z0:c,z1:p,y:8},{x0:f,x1:l,z0:g,z1:u,y:8}),this.slab(r,8-.5,c,f,8,u),this.slab(f,8-.5,c,l,8,p),this.slab(f,8-.5,g,l,8,u),this.b.slope("concrete",[f,8,p],[l,8,p],[l,.02,g],[f,.02,g],4),this.surfaces.push({x0:f,x1:l,z0:p,z1:g,ramp:"z",y0:8,y1:0}),this.b.box(f-.3,0,g-14,f,2.2,g,"concrete"),this.solid(f-.3,0,g-14,f,2.2,g,["wall"]);for(let x=r+1;x<f-1;x+=8)for(let b=c+1;b<u;b+=9)this.b.box(x-.35,0,b-.35,x+.35,8-.5,b+.35,"concrete"),this.solid(x-.35,0,b-.35,x+.35,8-.5,b+.35,["wall","cover"]);let v=1.1,m=(x,b,M,w)=>{this.b.box(x,8,b,M,8+v,w,"concrete"),this.solid(x,8,b,M,8+v,w,["wall","cover"])};m(r,c,l,c+.3),m(r,u-.3,l,u),m(r,c,r+.3,u),m(l-.3,c,l,p),m(f-.3,p,f,g);for(let[x,b]of[[r+4,c+4],[r+4,u-4],[f-6,u-4]])this.b.box(x-.08,8,b-.08,x+.08,12,b+.08,"darkMetal"),this.b.box(x-.4,12,b-.2,x+.4,8+4.15,b+.2,{ny:"lamp",py:"darkMetal"}),this.lampLights.push([x,8+3.8,b]);this.spots.garage={roof:[e-8,t],rampFoot:[l-d/2,u+4],center:[e,t]},this.parking.push([r+5,c+6,Math.PI/2],[r+13,c+6,Math.PI/2],[r+5,u-6,Math.PI/2])}gangTower(e,t,s,i,a,o){let n=e-15,r=e+15,l=t-12,c=t+14,u=6.5,d=this.room(n,l,r,c,u,[{side:"s",at:0,width:4},{side:"n",at:8,width:2.4}],{facade:"lobbyFacade",inside:"concrete",floor:"tile",glassSide:"s",name:"lobby"});this.tower(n,l,r,c,70,"glass",u+.4);for(let[f,p]of[[-8,-4],[8,-4],[-8,6],[8,6]])this.b.box(e+f-.6,0,t+p-.6,e+f+.6,u,t+p+.6,{px:"lobbyFacade",nx:"lobbyFacade",pz:"lobbyFacade",nz:"lobbyFacade"}),this.solid(e+f-.6,0,t+p-.6,e+f+.6,u,t+p+.6,["wall","cover"]);this.b.box(e-4,0,t+9,e+4,1.1,t+10.5,{px:"darkMetal",nx:"darkMetal",py:"wood",pz:"darkMetal",nz:"darkMetal"}),this.solid(e-4,0,t+9,e+4,1.1,t+10.5,["prop","cover"]);for(let f of[-10,-4,4,10])this.barrier(e+f,i+3,!0);this.spots.gangTower={door:[e,l-3],inside:[e,t],court:[e,i+6],room:d},this.parking.push([s+3,i+1.5,0],[a-7,i+1.5,0])}streets(){for(let e=0;e<=G;e++){let t=N(e);for(let s=0;s<G;s++){let i=N(s)+st+4,a=N(s+1)-st-4;for(let o=i;o<=a;o+=22)Math.abs(t)<Q+1&&(this.lamp(t-8.2,o,0),this.lamp(t+8.2,o+11,Math.PI),this.lamp(o+11,t-8.2,-Math.PI/2),this.lamp(o,t+8.2,Math.PI/2));for(let o=i+6;o<=a-4;o+=33)this.tree(t-9.6,o,.85),this.tree(t+9.6,o+8,.85),this.tree(o+8,t-9.6,.85),this.tree(o,t+9.6,.85)}}for(let[e,t]of[[2,3],[4,5],[5,2],[3,6],[6,4]]){let s=N(e)+9,i=Rt(t);this.b.box(s-.6,0,i-3,s+.6,.1,i+3,"metal"),this.b.box(s+.4,0,i-3,s+.5,2.6,i+3,"glass"),this.b.box(s-.9,2.6,i-3.2,s+.7,2.75,i+3.2,{py:"darkMetal",ny:"darkMetal",px:"darkMetal",nx:"darkMetal",pz:"darkMetal",nz:"darkMetal"}),this.bench(s+.1,i,-Math.PI/2),(this.spots.stages??=[]).push([s-2,i])}}edges(){let e=Q+30,t=2;for(let[s,i,a,o]of[[-e,-e-t,e,-e],[-e,e,e,e+t],[-e-t,-e,-e,e],[e,-e,e+t,e]])this.b.box(s,0,i,a,3,o,"dark"),this.solid(s,0,i,a,6,o,["wall","edge"])}mountains(){let e=new T.BufferGeometry,t=[],s=1500,i=1900,a=90;for(let n=0;n<a;n++){let r=n/a*Math.PI*2,l=(n+1)/a*Math.PI*2,c=120+220*Math.pow(le(n,7),2)+80*Math.sin(n*.7),u=120+220*Math.pow(le(n+1,7),2)+80*Math.sin((n+1)*.7),d=(f,p,g)=>[Math.cos(f)*p,g,Math.sin(f)*p];t.push(...d(r,s,-5),...d(l,s,-5),...d(l,i,u),...d(r,s,-5),...d(l,i,u),...d(r,i,c))}e.setAttribute("position",new T.Float32BufferAttribute(t,3)),e.computeVertexNormals();let o=new T.Mesh(e,new T.MeshBasicMaterial({color:5267568,fog:!1,side:T.DoubleSide}));this.hills=o,this.three.add(o)}buildNav(){let t=Math.ceil((Q*2+60)/2);this.nav={C:2,S:t,off:Q+30,grid:new Uint8Array(t*t)};let s=this.nav.grid;for(let i of this.colliders){if(i.y0>1.5)continue;let a=Math.floor((i.x0+this.nav.off-.45)/2),o=Math.floor((i.x1+this.nav.off+.45)/2),n=Math.floor((i.z0+this.nav.off-.45)/2),r=Math.floor((i.z1+this.nav.off+.45)/2);for(let l=Math.max(0,a);l<=Math.min(t-1,o);l++)for(let c=Math.max(0,n);c<=Math.min(t-1,r);c++)s[c*t+l]=1}for(let[i,a]of this.doors??[]){let o=Math.floor((i+this.nav.off)/2),n=Math.floor((a+this.nav.off)/2);for(let r=-1;r<=1;r++)for(let l=-1;l<=1;l++){let c=(n+l)*t+(o+r);c>=0&&c<s.length&&Math.abs(r)+Math.abs(l)<2&&(s[c]=0)}}}navCell(e,t){return[Math.floor((e+this.nav.off)/this.nav.C),Math.floor((t+this.nav.off)/this.nav.C)]}navFree(e,t){let{S:s,grid:i}=this.nav;return e>=0&&t>=0&&e<s&&t<s&&i[t*s+e]===0}cellCentre(e,t){let{C:s,off:i}=this.nav;return[e*s-i+s/2,t*s-i+s/2]}path(e,t,s=6e3){let{S:i}=this.nav,[a,o]=this.navCell(e[0],e[1]),[n,r]=this.navCell(t[0],t[1]),l=(w,E)=>{for(let S=0;S<4;S++)for(let y=-S;y<=S;y++)for(let R=-S;R<=S;R++)if(this.navFree(w+y,E+R))return[w+y,E+R];return null},c=l(a,o),u=l(n,r);if(!c||!u)return null;[a,o]=c,[n,r]=u;let d=o*i+a,f=r*i+n,p=new Map([[d,0]]),g=new Map,v=[[0,d]],m=(w,E)=>{v.push([w,E]);let S=v.length-1;for(;S>0;){let y=S-1>>1;if(v[y][0]<=v[S][0])break;[v[y],v[S]]=[v[S],v[y]],S=y}},x=()=>{let w=v[0],E=v.pop();if(v.length){v[0]=E;let S=0;for(;;){let y=2*S+1,R=y+1,k=S;if(y<v.length&&v[y][0]<v[k][0]&&(k=y),R<v.length&&v[R][0]<v[k][0]&&(k=R),k===S)break;[v[k],v[S]]=[v[S],v[k]],S=k}}return w},b=new Set,M=0;for(;v.length&&M++<s;){let[,w]=x();if(w===f){let y=[],R=w;for(;R!==void 0;)y.unshift(this.cellCentre(R%i,Math.floor(R/i))),R=g.get(R);return this.smooth(y)}if(b.has(w))continue;b.add(w);let E=w%i,S=Math.floor(w/i);for(let[y,R,k]of[[1,0,1],[-1,0,1],[0,1,1],[0,-1,1],[1,1,1.414],[1,-1,1.414],[-1,1,1.414],[-1,-1,1.414]]){let z=E+y,D=S+R;if(!this.navFree(z,D)||y&&R&&(!this.navFree(E+y,S)||!this.navFree(E,S+R)))continue;let _=D*i+z,W=p.get(w)+k;W<(p.get(_)??1/0)&&(p.set(_,W),g.set(_,w),m(W+Math.hypot(z-n,D-r),_))}}return null}clearLine(e,t){let s=Math.hypot(t[0]-e[0],t[1]-e[1]),i=Math.ceil(s/1);for(let a=0;a<=i;a++){let o=a/Math.max(1,i),[n,r]=this.navCell(e[0]+(t[0]-e[0])*o,e[1]+(t[1]-e[1])*o);if(!this.navFree(n,r))return!1}return!0}smooth(e){if(e.length<3)return e;let t=[e[0]],s=0;for(;s<e.length-1;){let i=s+1;for(let a=e.length-1;a>s+1;a--)if(this.clearLine(e[s],e[a])){i=a;break}t.push(e[i]),s=i}return t}indoors(e,t){return this.interiors.find(s=>e>s.x0&&e<s.x1&&t>s.z0&&t<s.z1)??null}sidewalkSpot(e,t,s=0){for(let i=0;i<30;i++){let a=e.pick(this.sidewalkLoops),o=e.int(0,3),n=(o+1)%4,r=e.rand(),l=[a[o][0]+(a[n][0]-a[o][0])*r,a[o][1]+(a[n][1]-a[o][1])*r];if(!t||Math.hypot(l[0]-t[0],l[1]-t[1])>s)return l}return[0,0]}};import*as H from"three";var eo="varying vec3 vDir; void main(){ vDir = normalize((modelMatrix * vec4(position, 0.0)).xyz); vec4 p = projectionMatrix * modelViewMatrix * vec4(position, 1.0); gl_Position = p.xyww; }",to=`
uniform vec3 uSun, uZenith, uHorizon, uSunCol, uCloud; uniform float uNight, uTime; uniform sampler2D uNoise; varying vec3 vDir;
float fbm(vec2 p){ return texture2D(uNoise, p * 0.0625).r * 0.8 + texture2D(uNoise, p * 0.25 + 0.37).b * 0.2; }
void main(){
  vec3 d = normalize(vDir);
  float h = d.y;
  vec3 col = mix(uHorizon, uZenith, pow(clamp(h, 0.0, 1.0), 0.45));
  col = mix(col, uHorizon * 0.55, smoothstep(0.0, -0.25, h));             // below the horizon
  float sd = max(dot(d, normalize(uSun)), 0.0);
  col += uSunCol * (pow(sd, 18.0) * 0.35 + pow(sd, 400.0) * 1.2);         // glow
  col += uSunCol * smoothstep(0.99955, 0.9998, sd) * 12.0 * (1.0 - uNight); // disc
  if (h > 0.0) {                                                            // clouds
    vec2 p = d.xz / (h + 0.12) * 0.55 + vec2(uTime * 0.004, uTime * 0.0015);
    float c = fbm(p * 1.4);
    float cov = smoothstep(0.52, 0.78, c) * smoothstep(0.02, 0.22, h);
    float lit = 0.75 + 0.25 * fbm(p * 2.8 + 4.0) + pow(sd, 6.0) * 0.6;
    col = mix(col, uCloud * lit, cov * 0.85);
  }
  gl_FragColor = vec4(col, 1.0);
}`,Ht=class extends H.Mesh{constructor(){super(new H.SphereGeometry(1,32,16),new H.ShaderMaterial({vertexShader:eo,fragmentShader:to,side:H.BackSide,depthWrite:!1,depthTest:!0,uniforms:{uSun:{value:new H.Vector3(0,1,0)},uZenith:{value:new H.Color},uHorizon:{value:new H.Color},uSunCol:{value:new H.Color},uCloud:{value:new H.Color},uNight:{value:0},uTime:{value:0},uNoise:{value:kt}}})),this.frustumCulled=!1,this.renderOrder=-10}},so=16,Ct=class{constructor(e,t){this.scene=e,this.renderer=t,this.hour=16.5,this.sky=new Ht,this.sky.scale.setScalar(4e3),e.add(this.sky),this.sun=new H.DirectionalLight(16777215,3),this.sun.castShadow=!0,this.sun.shadow.bias=-4e-4,this.sun.shadow.normalBias=.04;let s=this.sun.shadow.camera;s.near=1,s.far=400,this.setShadowSize(70),e.add(this.sun,this.sun.target),this.hemi=new H.HemisphereLight(12572927,3812898,.6),e.add(this.hemi);let i=2200,a=new Float32Array(i*3);for(let n=0;n<i;n++){let r=Math.random(),l=Math.random()*Math.PI*2,c=.05+r*.95,u=Math.sqrt(1-c*c);a.set([Math.cos(l)*u*3e3,c*3e3,Math.sin(l)*u*3e3],n*3)}let o=new H.BufferGeometry;o.setAttribute("position",new H.BufferAttribute(a,3)),this.stars=new H.Points(o,new H.PointsMaterial({color:16777215,size:1.6,sizeAttenuation:!1,transparent:!0,opacity:0,fog:!1,depthWrite:!1})),e.add(this.stars),this.moon=new H.Mesh(new H.SphereGeometry(60,24,16),new H.MeshBasicMaterial({color:14542591,fog:!1,transparent:!0,opacity:0})),e.add(this.moon),e.fog=null,this.fogColor=new H.Color(11057352),this.scatterColor=new H.Color,this.fogDensity=.003,this.warm=0,this.pmrem=new H.PMREMGenerator(t),this.envScene=new H.Scene,this.envSky=new Ht,this.envSky.scale.setScalar(1e3),this.envSky.material=this.sky.material,this.envScene.add(this.envSky),this.envTarget=null,this.envHour=-99,this.sunDir=new H.Vector3,this.lamps=[],this.update(0,new H.Vector3)}setCached(e,t){this.cached=e,this.refresh=t,this.lastFocus=null;let s=this.sun.shadow.camera.layers;s.set(0),e||s.enable(1)}setShadowSize(e){let t=this.sun.shadow.camera;t.left=t.bottom=-e,t.right=t.top=e,t.updateProjectionMatrix()}get night(){return ye.uNight.value}get timeText(){let e=Math.floor(this.hour),t=Math.floor((this.hour-e)*60);return`${String(e).padStart(2,"0")}:${String(t).padStart(2,"0")}`}update(e,t){this.hour=(this.hour+e/60*(24/so))%24;let s=(this.hour-6)/12*Math.PI,i=Math.sin(s),a=i>-.05;this.sunDir.set(Math.cos(s)*.9,i,.35).normalize();let o=H.MathUtils.smoothstep(-i,-.02,.22);ye.uNight.value=o;let n=1-H.MathUtils.smoothstep(i,.02,.4),r=this.sky.material.uniforms;r.uSun.value.copy(this.sunDir),r.uNight.value=o,r.uTime.value+=e;let l=(v,m,x)=>new H.Color(...v).lerp(new H.Color(...m),x),c=l([.16,.38,.95],[.22,.25,.6],n).lerp(new H.Color(.004,.008,.025),o),u=l([.62,.78,1],[1.15,.6,.35],n).lerp(new H.Color(.03,.04,.08),o);r.uZenith.value.copy(c).multiplyScalar(1.5),r.uHorizon.value.copy(u).multiplyScalar(1.5),r.uSunCol.value.copy(l([1,.95,.85],[1,.5,.2],n)).multiplyScalar(1-o*.9),r.uCloud.value.copy(l([1.25,1.25,1.3],[1.3,.75,.55],n)).lerp(new H.Color(.05,.06,.09),o);let d=a?this.sunDir:new H.Vector3(-this.sunDir.x,-this.sunDir.y,.2).normalize();this.shadowAge=(this.shadowAge??0)+e,(!this.cached||!this.lastFocus||this.lastFocus.distanceToSquared(t)>144||this.lastLight.angleTo(d)>.009||this.shadowAge>4)&&(this.sun.position.copy(t).addScaledVector(d,200),this.sun.target.position.copy(t),this.cached&&((this.lastFocus??=new H.Vector3).copy(t),(this.lastLight??=new H.Vector3).copy(d),this.shadowAge=0,this.refresh?.()));let p=H.MathUtils.smoothstep(i,0,.35),g=new H.Color(1,.55+.4*p,.32+.6*p);a?(this.sun.color.copy(g),this.sun.intensity=.25+4.1*H.MathUtils.smoothstep(i,-.05,.25)):(this.sun.color.setRGB(.55,.68,1),this.sun.intensity=.9),this.hemi.color.setRGB(.62+.12*p,.66+.08*p,.78).lerp(new H.Color(.3,.38,.6),o),this.hemi.groundColor.setRGB(.3,.24,.17).lerp(new H.Color(.12,.1,.1),o),this.hemi.intensity=.5+.22*(1-o)*(.6+.4*p),this.fogColor.copy(u).multiplyScalar(.62),this.scatterColor.copy(r.uSunCol.value).multiplyScalar(.55*(1-o)*(.5+.5*n)),this.fogDensity=.0022+.0016*n+.0018*o,this.warm=n*(1-o),this.renderer.toneMappingExposure=.42+.12*(1-o)+o*.5,this.stars.material.opacity=o*.9,this.stars.position.copy(t),this.moon.material.opacity=o,this.moon.position.copy(t).addScaledVector(new H.Vector3(-this.sunDir.x,Math.abs(this.sunDir.y)+.25,-.4).normalize(),2600),this.sky.position.copy(t),this.hills&&this.hills.material.color.copy(u).multiplyScalar(.42+.1*o).lerp(new H.Color(.12,.16,.12),.25*(1-o));for(let v of this.lamps)v.emissiveIntensity=o*(v.userData.night??4);(Math.abs(this.hour-this.envHour)>.35||this.envTarget===null)&&(this.envHour=this.hour,this.envTarget?.dispose(),this.envTarget=this.pmrem.fromScene(this.envScene,0,.1,1100),this.scene.environment=this.envTarget.texture,this.scene.environmentIntensity=.14+.34*(1-o))}};import*as B from"three";import{BufferGeometry as io,Float32BufferAttribute as pi,OrthographicCamera as oo,Mesh as ao}from"three";var Ge=class{constructor(){this.isPass=!0,this.enabled=!0,this.needsSwap=!0,this.clear=!1,this.renderToScreen=!1}setSize(){}render(){console.error("THREE.Pass: .render() must be implemented in derived pass.")}dispose(){}},no=new oo(-1,1,1,-1,0,1),ks=class extends io{constructor(){super(),this.setAttribute("position",new pi([-1,3,0,-1,-1,0,3,-1,0],3)),this.setAttribute("uv",new pi([0,2,0,0,2,0],2))}},ro=new ks,pe=class{constructor(e){this._mesh=new ao(ro,e)}dispose(){this._mesh.geometry.dispose()}render(e){e.render(this._mesh,no)}get material(){return this._mesh.material}set material(e){this._mesh.material=e}};import{AdditiveBlending as ho,Color as mi,HalfFloatType as zs,MeshBasicMaterial as co,ShaderMaterial as Dt,UniformsUtils as gi,Vector2 as Ee,Vector3 as at,WebGLRenderTarget as Hs}from"three";var Te={name:"CopyShader",uniforms:{tDiffuse:{value:null},opacity:{value:1}},vertexShader:`

		varying vec2 vUv;

		void main() {

			vUv = uv;
			gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 );

		}`,fragmentShader:`

		uniform float opacity;

		uniform sampler2D tDiffuse;

		varying vec2 vUv;

		void main() {

			vec4 texel = texture2D( tDiffuse, vUv );
			gl_FragColor = opacity * texel;


		}`};import{Color as lo}from"three";var fi={name:"LuminosityHighPassShader",uniforms:{tDiffuse:{value:null},luminosityThreshold:{value:1},smoothWidth:{value:1},defaultColor:{value:new lo(0)},defaultOpacity:{value:0}},vertexShader:`

		varying vec2 vUv;

		void main() {

			vUv = uv;

			gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 );

		}`,fragmentShader:`

		uniform sampler2D tDiffuse;
		uniform vec3 defaultColor;
		uniform float defaultOpacity;
		uniform float luminosityThreshold;
		uniform float smoothWidth;

		varying vec2 vUv;

		void main() {

			vec4 texel = texture2D( tDiffuse, vUv );

			float v = luminance( texel.xyz );

			vec4 outputColor = vec4( defaultColor.rgb, defaultOpacity );

			float alpha = smoothstep( luminosityThreshold, luminosityThreshold + smoothWidth, v );

			gl_FragColor = mix( outputColor, texel, alpha );

		}`};var Ne=class h extends Ge{constructor(e,t=1,s,i){super(),this.strength=t,this.radius=s,this.threshold=i,this.resolution=e!==void 0?new Ee(e.x,e.y):new Ee(256,256),this.clearColor=new mi(0,0,0),this.needsSwap=!1,this.renderTargetsHorizontal=[],this.renderTargetsVertical=[],this.nMips=5;let a=Math.round(this.resolution.x/2),o=Math.round(this.resolution.y/2);this.renderTargetBright=new Hs(a,o,{type:zs,depthBuffer:!1}),this.renderTargetBright.texture.name="UnrealBloomPass.bright",this.renderTargetBright.texture.generateMipmaps=!1;for(let c=0;c<this.nMips;c++){let u=new Hs(a,o,{type:zs,depthBuffer:!1});u.texture.name="UnrealBloomPass.h"+c,u.texture.generateMipmaps=!1,this.renderTargetsHorizontal.push(u);let d=new Hs(a,o,{type:zs,depthBuffer:!1});d.texture.name="UnrealBloomPass.v"+c,d.texture.generateMipmaps=!1,this.renderTargetsVertical.push(d),a=Math.round(a/2),o=Math.round(o/2)}let n=fi;this.highPassUniforms=gi.clone(n.uniforms),this.highPassUniforms.luminosityThreshold.value=i,this.highPassUniforms.smoothWidth.value=.01,this.materialHighPassFilter=new Dt({uniforms:this.highPassUniforms,vertexShader:n.vertexShader,fragmentShader:n.fragmentShader}),this.separableBlurMaterials=[];let r=[6,10,14,18,22];a=Math.round(this.resolution.x/2),o=Math.round(this.resolution.y/2);for(let c=0;c<this.nMips;c++)this.separableBlurMaterials.push(this._getSeparableBlurMaterial(r[c])),this.separableBlurMaterials[c].uniforms.invSize.value=new Ee(1/a,1/o),a=Math.round(a/2),o=Math.round(o/2);this.compositeMaterial=this._getCompositeMaterial(this.nMips),this.compositeMaterial.uniforms.blurTexture1.value=this.renderTargetsVertical[0].texture,this.compositeMaterial.uniforms.blurTexture2.value=this.renderTargetsVertical[1].texture,this.compositeMaterial.uniforms.blurTexture3.value=this.renderTargetsVertical[2].texture,this.compositeMaterial.uniforms.blurTexture4.value=this.renderTargetsVertical[3].texture,this.compositeMaterial.uniforms.blurTexture5.value=this.renderTargetsVertical[4].texture,this.compositeMaterial.uniforms.bloomStrength.value=t,this.compositeMaterial.uniforms.bloomRadius.value=.1;let l=[1,.8,.6,.4,.2];this.compositeMaterial.uniforms.bloomFactors.value=l,this.bloomTintColors=[new at(1,1,1),new at(1,1,1),new at(1,1,1),new at(1,1,1),new at(1,1,1)],this.compositeMaterial.uniforms.bloomTintColors.value=this.bloomTintColors,this.copyUniforms=gi.clone(Te.uniforms),this.blendMaterial=new Dt({uniforms:this.copyUniforms,vertexShader:Te.vertexShader,fragmentShader:Te.fragmentShader,premultipliedAlpha:!0,blending:ho,depthTest:!1,depthWrite:!1,transparent:!0}),this._oldClearColor=new mi,this._oldClearAlpha=1,this._basic=new co,this._fsQuad=new pe(null)}dispose(){for(let e=0;e<this.renderTargetsHorizontal.length;e++)this.renderTargetsHorizontal[e].dispose();for(let e=0;e<this.renderTargetsVertical.length;e++)this.renderTargetsVertical[e].dispose();this.renderTargetBright.dispose();for(let e=0;e<this.separableBlurMaterials.length;e++)this.separableBlurMaterials[e].dispose();this.compositeMaterial.dispose(),this.blendMaterial.dispose(),this._basic.dispose(),this._fsQuad.dispose()}setSize(e,t){let s=Math.round(e/2),i=Math.round(t/2);this.renderTargetBright.setSize(s,i);for(let a=0;a<this.nMips;a++)this.renderTargetsHorizontal[a].setSize(s,i),this.renderTargetsVertical[a].setSize(s,i),this.separableBlurMaterials[a].uniforms.invSize.value=new Ee(1/s,1/i),s=Math.round(s/2),i=Math.round(i/2)}render(e,t,s,i,a){e.getClearColor(this._oldClearColor),this._oldClearAlpha=e.getClearAlpha();let o=e.autoClear;e.autoClear=!1,e.setClearColor(this.clearColor,0),a&&e.state.buffers.stencil.setTest(!1),this.renderToScreen&&(this._fsQuad.material=this._basic,this._basic.map=s.texture,e.setRenderTarget(null),e.clear(),this._fsQuad.render(e)),this.highPassUniforms.tDiffuse.value=s.texture,this.highPassUniforms.luminosityThreshold.value=this.threshold,this._fsQuad.material=this.materialHighPassFilter,e.setRenderTarget(this.renderTargetBright),e.clear(),this._fsQuad.render(e);let n=this.renderTargetBright;for(let r=0;r<this.nMips;r++)this._fsQuad.material=this.separableBlurMaterials[r],this.separableBlurMaterials[r].uniforms.colorTexture.value=n.texture,this.separableBlurMaterials[r].uniforms.direction.value=h.BlurDirectionX,e.setRenderTarget(this.renderTargetsHorizontal[r]),e.clear(),this._fsQuad.render(e),this.separableBlurMaterials[r].uniforms.colorTexture.value=this.renderTargetsHorizontal[r].texture,this.separableBlurMaterials[r].uniforms.direction.value=h.BlurDirectionY,e.setRenderTarget(this.renderTargetsVertical[r]),e.clear(),this._fsQuad.render(e),n=this.renderTargetsVertical[r];this._fsQuad.material=this.compositeMaterial,this.compositeMaterial.uniforms.bloomStrength.value=this.strength,this.compositeMaterial.uniforms.bloomRadius.value=this.radius,this.compositeMaterial.uniforms.bloomTintColors.value=this.bloomTintColors,e.setRenderTarget(this.renderTargetsHorizontal[0]),e.clear(),this._fsQuad.render(e),this._fsQuad.material=this.blendMaterial,this.copyUniforms.tDiffuse.value=this.renderTargetsHorizontal[0].texture,a&&e.state.buffers.stencil.setTest(!0),this.renderToScreen?(e.setRenderTarget(null),this._fsQuad.render(e)):(e.setRenderTarget(s),this._fsQuad.render(e)),e.setClearColor(this._oldClearColor,this._oldClearAlpha),e.autoClear=o}_getSeparableBlurMaterial(e){let t=[],s=e/3;for(let o=0;o<e;o++)t.push(.39894*Math.exp(-.5*o*o/(s*s))/s);let i=[],a=[];for(let o=1;o<e;o+=2){let n=t[o],r=o+1<e?t[o+1]:0,l=n+r;i.push((o*n+(o+1)*r)/l),a.push(l)}return new Dt({defines:{KERNEL_PAIRS:i.length},uniforms:{colorTexture:{value:null},invSize:{value:new Ee(.5,.5)},direction:{value:new Ee(.5,.5)},centerWeight:{value:t[0]},gaussianOffsets:{value:i},gaussianWeights:{value:a}},vertexShader:`

				varying vec2 vUv;

				void main() {

					vUv = uv;
					gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 );

				}`,fragmentShader:`

				#include <common>

				varying vec2 vUv;

				uniform sampler2D colorTexture;
				uniform vec2 invSize;
				uniform vec2 direction;
				uniform float centerWeight;
				uniform float gaussianOffsets[KERNEL_PAIRS];
				uniform float gaussianWeights[KERNEL_PAIRS];

				void main() {

					vec3 diffuseSum = texture2D( colorTexture, vUv ).rgb * centerWeight;

					for ( int i = 0; i < KERNEL_PAIRS; i ++ ) {

						vec2 uvOffset = direction * invSize * gaussianOffsets[ i ];
						vec3 sample1 = texture2D( colorTexture, vUv + uvOffset ).rgb;
						vec3 sample2 = texture2D( colorTexture, vUv - uvOffset ).rgb;
						diffuseSum += ( sample1 + sample2 ) * gaussianWeights[ i ];

					}

					gl_FragColor = vec4( diffuseSum, 1.0 );

				}`})}_getCompositeMaterial(e){return new Dt({defines:{NUM_MIPS:e},uniforms:{blurTexture1:{value:null},blurTexture2:{value:null},blurTexture3:{value:null},blurTexture4:{value:null},blurTexture5:{value:null},bloomStrength:{value:1},bloomFactors:{value:null},bloomTintColors:{value:null},bloomRadius:{value:0}},vertexShader:`

				varying vec2 vUv;

				void main() {

					vUv = uv;
					gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 );

				}`,fragmentShader:`

				varying vec2 vUv;

				uniform sampler2D blurTexture1;
				uniform sampler2D blurTexture2;
				uniform sampler2D blurTexture3;
				uniform sampler2D blurTexture4;
				uniform sampler2D blurTexture5;
				uniform float bloomStrength;
				uniform float bloomRadius;
				uniform float bloomFactors[NUM_MIPS];
				uniform vec3 bloomTintColors[NUM_MIPS];

				float lerpBloomFactor( const in float factor ) {

					float mirrorFactor = 1.2 - factor;
					return mix( factor, mirrorFactor, bloomRadius );

				}

				void main() {

					// 3.0 for backwards compatibility with previous alpha-based intensity
					vec3 bloom = 3.0 * bloomStrength * (
						lerpBloomFactor( bloomFactors[ 0 ] ) * bloomTintColors[ 0 ] * texture2D( blurTexture1, vUv ).rgb +
						lerpBloomFactor( bloomFactors[ 1 ] ) * bloomTintColors[ 1 ] * texture2D( blurTexture2, vUv ).rgb +
						lerpBloomFactor( bloomFactors[ 2 ] ) * bloomTintColors[ 2 ] * texture2D( blurTexture3, vUv ).rgb +
						lerpBloomFactor( bloomFactors[ 3 ] ) * bloomTintColors[ 3 ] * texture2D( blurTexture4, vUv ).rgb +
						lerpBloomFactor( bloomFactors[ 4 ] ) * bloomTintColors[ 4 ] * texture2D( blurTexture5, vUv ).rgb
					);

					float bloomAlpha = max( bloom.r, max( bloom.g, bloom.b ) );
					gl_FragColor = vec4( bloom, bloomAlpha );

				}`})}};Ne.BlurDirectionX=new Ee(1,0);Ne.BlurDirectionY=new Ee(0,1);import{AddEquation as Lt,Color as wo,CustomBlending as bo,DataTexture as yo,DepthTexture as Mo,DepthStencilFormat as To,DstAlphaFactor as wi,DstColorFactor as bi,HalfFloatType as yi,MeshNormalMaterial as Eo,NearestFilter as Mi,NoBlending as Se,RepeatWrapping as Ti,RGBAFormat as So,ShaderMaterial as ht,UniformsUtils as ct,UnsignedByteType as Ro,UnsignedInt248Type as ko,WebGLRenderTarget as Ei,ZeroFactor as Ft}from"three";import{DataTexture as uo,Matrix4 as Cs,RepeatWrapping as vi,Vector2 as po,Vector3 as Ds}from"three";var nt={name:"GTAOShader",defines:{PERSPECTIVE_CAMERA:1,SAMPLES:16,NORMAL_VECTOR_TYPE:1,SCREEN_SPACE_RADIUS:0,SCREEN_SPACE_RADIUS_SCALE:100,SCENE_CLIP_BOX:0},uniforms:{tNormal:{value:null},tDepth:{value:null},tNoise:{value:null},resolution:{value:new po},cameraNear:{value:null},cameraFar:{value:null},cameraProjectionMatrix:{value:new Cs},cameraProjectionMatrixInverse:{value:new Cs},cameraWorldMatrix:{value:new Cs},radius:{value:.25},distanceExponent:{value:1},thickness:{value:1},distanceFallOff:{value:1},scale:{value:1},sceneBoxMin:{value:new Ds(-1,-1,-1)},sceneBoxMax:{value:new Ds(1,1,1)}},vertexShader:`

		varying vec2 vUv;

		void main() {
			vUv = uv;
			gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 );
		}`,fragmentShader:`
		varying vec2 vUv;
		uniform highp sampler2D tNormal;
		uniform highp sampler2D tDepth;
		uniform sampler2D tNoise;
		uniform vec2 resolution;
		uniform float cameraNear;
		uniform float cameraFar;
		uniform mat4 cameraProjectionMatrix;
		uniform mat4 cameraProjectionMatrixInverse;
		uniform mat4 cameraWorldMatrix;
		uniform float radius;
		uniform float distanceExponent;
		uniform float thickness;
		uniform float distanceFallOff;
		uniform float scale;
		#if SCENE_CLIP_BOX == 1
			uniform vec3 sceneBoxMin;
			uniform vec3 sceneBoxMax;
		#endif

		#include <common>
		#include <packing>

		#ifndef FRAGMENT_OUTPUT
		#define FRAGMENT_OUTPUT vec4(vec3(ao), 1.)
		#endif

		vec3 getViewPosition( const in vec2 screenPosition, const in float depth ) {
			#ifdef USE_REVERSED_DEPTH_BUFFER
				vec4 clipSpacePosition = vec4( vec2( screenPosition ) * 2.0 - 1.0, depth, 1.0 );
			#else
				vec4 clipSpacePosition = vec4( vec3( screenPosition, depth ) * 2.0 - 1.0, 1.0 );
			#endif
			vec4 viewSpacePosition = cameraProjectionMatrixInverse * clipSpacePosition;
			return viewSpacePosition.xyz / viewSpacePosition.w;
		}

		float getDepth(const vec2 uv) {
			return textureLod(tDepth, uv.xy, 0.0).r;
		}

		float fetchDepth(const ivec2 uv) {
			return texelFetch(tDepth, uv.xy, 0).r;
		}

		float getViewZ(const in float depth) {
			#if PERSPECTIVE_CAMERA == 1
				return perspectiveDepthToViewZ(depth, cameraNear, cameraFar);
			#else
				return orthographicDepthToViewZ(depth, cameraNear, cameraFar);
			#endif
		}

		vec3 computeNormalFromDepth(const vec2 uv) {
			vec2 size = vec2(textureSize(tDepth, 0));
			ivec2 p = ivec2(uv * size);
			float c0 = fetchDepth(p);
			float l2 = fetchDepth(p - ivec2(2, 0));
			float l1 = fetchDepth(p - ivec2(1, 0));
			float r1 = fetchDepth(p + ivec2(1, 0));
			float r2 = fetchDepth(p + ivec2(2, 0));
			float b2 = fetchDepth(p - ivec2(0, 2));
			float b1 = fetchDepth(p - ivec2(0, 1));
			float t1 = fetchDepth(p + ivec2(0, 1));
			float t2 = fetchDepth(p + ivec2(0, 2));
			float dl = abs((2.0 * l1 - l2) - c0);
			float dr = abs((2.0 * r1 - r2) - c0);
			float db = abs((2.0 * b1 - b2) - c0);
			float dt = abs((2.0 * t1 - t2) - c0);
			vec3 ce = getViewPosition(uv, c0).xyz;
			vec3 dpdx = (dl < dr) ? ce - getViewPosition((uv - vec2(1.0 / size.x, 0.0)), l1).xyz : -ce + getViewPosition((uv + vec2(1.0 / size.x, 0.0)), r1).xyz;
			vec3 dpdy = (db < dt) ? ce - getViewPosition((uv - vec2(0.0, 1.0 / size.y)), b1).xyz : -ce + getViewPosition((uv + vec2(0.0, 1.0 / size.y)), t1).xyz;
			return normalize(cross(dpdx, dpdy));
		}

		vec3 getViewNormal(const vec2 uv) {
			#if NORMAL_VECTOR_TYPE == 2
				return normalize(textureLod(tNormal, uv, 0.).rgb);
			#elif NORMAL_VECTOR_TYPE == 1
				return unpackRGBToNormal(textureLod(tNormal, uv, 0.).rgb);
			#else
				return computeNormalFromDepth(uv);
			#endif
		}

		vec3 getSceneUvAndDepth(vec3 sampleViewPos) {
			vec4 sampleClipPos = cameraProjectionMatrix * vec4(sampleViewPos, 1.);
			vec2 sampleUv = sampleClipPos.xy / sampleClipPos.w * 0.5 + 0.5;
			float sampleSceneDepth = getDepth(sampleUv);
			return vec3(sampleUv, sampleSceneDepth);
		}

		void main() {
			float depth = getDepth(vUv.xy);

			#ifdef USE_REVERSED_DEPTH_BUFFER
				if (depth <= 0.0) {
					discard;
					return;
				}
			#else
				if (depth >= 1.0) {
					discard;
					return;
				}
			#endif
			
			vec3 viewPos = getViewPosition(vUv, depth);
			vec3 viewNormal = getViewNormal(vUv);

			float radiusToUse = radius;
			float distanceFalloffToUse = thickness;
			#if SCREEN_SPACE_RADIUS == 1
				float radiusScale = getViewPosition(vec2(0.5 + float(SCREEN_SPACE_RADIUS_SCALE) / resolution.x, 0.0), depth).x;
				radiusToUse *= radiusScale;
				distanceFalloffToUse *= radiusScale;
			#endif

			#if SCENE_CLIP_BOX == 1
				vec3 worldPos = (cameraWorldMatrix * vec4(viewPos, 1.0)).xyz;
				float boxDistance = length(max(vec3(0.0), max(sceneBoxMin - worldPos, worldPos - sceneBoxMax)));
				if (boxDistance > radiusToUse) {
					discard;
					return;
				}
			#endif

			vec2 noiseResolution = vec2(textureSize(tNoise, 0));
			vec2 noiseUv = vUv * resolution / noiseResolution;
			vec4 noiseTexel = textureLod(tNoise, noiseUv, 0.0);
			vec3 randomVec = noiseTexel.xyz * 2.0 - 1.0;
			vec3 tangent = normalize(vec3(randomVec.xy, 0.));
			vec3 bitangent = vec3(-tangent.y, tangent.x, 0.);
			mat3 kernelMatrix = mat3(tangent, bitangent, vec3(0., 0., 1.));

			const int DIRECTIONS = SAMPLES < 30 ? 3 : 5;
			const int STEPS = (SAMPLES + DIRECTIONS - 1) / DIRECTIONS;
			float ao = 0.0;
			for (int i = 0; i < DIRECTIONS; ++i) {

				float angle = float(i) / float(DIRECTIONS) * PI;
				vec4 sampleDir = vec4(cos(angle), sin(angle), 0., 0.5 + 0.5 * noiseTexel.w);
				sampleDir.xyz = normalize(kernelMatrix * sampleDir.xyz);

				#if PERSPECTIVE_CAMERA == 1
					vec3 viewDir = normalize(-viewPos.xyz);
				#else
					vec3 viewDir = vec3(0., 0., 1.);
				#endif
				vec3 sliceBitangent = normalize(cross(sampleDir.xyz, viewDir));
				vec3 sliceTangent = cross(sliceBitangent, viewDir);
				vec3 normalInSlice = normalize(viewNormal - sliceBitangent * dot(viewNormal, sliceBitangent));

				vec3 tangentToNormalInSlice = cross(normalInSlice, sliceBitangent);
				vec2 cosHorizons = vec2(dot(viewDir, tangentToNormalInSlice), dot(viewDir, -tangentToNormalInSlice));

				for (int j = 0; j < STEPS; ++j) {
					vec3 sampleViewOffset = sampleDir.xyz * radiusToUse * sampleDir.w * pow(float(j + 1) / float(STEPS), distanceExponent);

					vec3 sampleSceneUvDepth = getSceneUvAndDepth(viewPos + sampleViewOffset);
					vec3 sampleSceneViewPos = getViewPosition(sampleSceneUvDepth.xy, sampleSceneUvDepth.z);
					vec3 viewDelta = sampleSceneViewPos - viewPos;
					if (abs(viewDelta.z) < thickness) {
						float sampleCosHorizon = dot(viewDir, normalize(viewDelta));
						cosHorizons.x += max(0., (sampleCosHorizon - cosHorizons.x) * mix(1., 2. / float(j + 2), distanceFallOff));
					}

					sampleSceneUvDepth = getSceneUvAndDepth(viewPos - sampleViewOffset);
					sampleSceneViewPos = getViewPosition(sampleSceneUvDepth.xy, sampleSceneUvDepth.z);
					viewDelta = sampleSceneViewPos - viewPos;
					if (abs(viewDelta.z) < thickness) {
						float sampleCosHorizon = dot(viewDir, normalize(viewDelta));
						cosHorizons.y += max(0., (sampleCosHorizon - cosHorizons.y) * mix(1., 2. / float(j + 2), distanceFallOff));
					}
				}

				vec2 sinHorizons = sqrt(1. - cosHorizons * cosHorizons);
				float nx = dot(normalInSlice, sliceTangent);
				float ny = dot(normalInSlice, viewDir);
				float nxb = 1. / 2. * (acos(cosHorizons.y) - acos(cosHorizons.x) + sinHorizons.x * cosHorizons.x - sinHorizons.y * cosHorizons.y);
				float nyb = 1. / 2. * (2. - cosHorizons.x * cosHorizons.x - cosHorizons.y * cosHorizons.y);
				float occlusion = nx * nxb + ny * nyb;
				ao += occlusion;
			}

			ao = clamp(ao / float(DIRECTIONS), 0., 1.);
		#if SCENE_CLIP_BOX == 1
			ao = mix(ao, 1., smoothstep(0., radiusToUse, boxDistance));
		#endif
			ao = pow(ao, scale);

			gl_FragColor = FRAGMENT_OUTPUT;
		}`},rt={name:"GTAODepthShader",defines:{PERSPECTIVE_CAMERA:1},uniforms:{tDepth:{value:null},cameraNear:{value:null},cameraFar:{value:null}},vertexShader:`
		varying vec2 vUv;

		void main() {
			vUv = uv;
			gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 );
		}`,fragmentShader:`
		uniform sampler2D tDepth;
		uniform float cameraNear;
		uniform float cameraFar;
		varying vec2 vUv;

		#include <packing>

		float getLinearDepth( const in vec2 screenPosition ) {
			#if PERSPECTIVE_CAMERA == 1
				float fragCoordZ = texture2D( tDepth, screenPosition ).x;
				float viewZ = perspectiveDepthToViewZ( fragCoordZ, cameraNear, cameraFar );
				return viewZToOrthographicDepth( viewZ, cameraNear, cameraFar );
			#else
				return texture2D( tDepth, screenPosition ).x;
			#endif
		}

		void main() {
			float depth = getLinearDepth( vUv );
			gl_FragColor = vec4( vec3( 1.0 - depth ), 1.0 );

		}`},Pt={name:"GTAOBlendShader",uniforms:{tDiffuse:{value:null},intensity:{value:1}},vertexShader:`
		varying vec2 vUv;

		void main() {
			vUv = uv;
			gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 );
		}`,fragmentShader:`
		uniform float intensity;
		uniform sampler2D tDiffuse;
		varying vec2 vUv;

		void main() {
			vec4 texel = texture2D( tDiffuse, vUv );
			gl_FragColor = vec4(mix(vec3(1.), texel.rgb, intensity), texel.a);
		}`};function xi(h=5){let e=Math.floor(h)%2===0?Math.floor(h)+1:Math.floor(h),t=fo(e),s=t.length,i=new Uint8Array(s*4);for(let o=0;o<s;++o){let n=t[o],r=2*Math.PI*n/s,l=new Ds(Math.cos(r),Math.sin(r),0).normalize();i[o*4]=(l.x*.5+.5)*255,i[o*4+1]=(l.y*.5+.5)*255,i[o*4+2]=127,i[o*4+3]=255}let a=new uo(i,e,e);return a.wrapS=vi,a.wrapT=vi,a.needsUpdate=!0,a}function fo(h){let e=Math.floor(h)%2===0?Math.floor(h)+1:Math.floor(h),t=e*e,s=Array(t).fill(0),i=Math.floor(e/2),a=e-1;for(let o=1;o<=t;){if(i===-1&&a===e?(a=e-2,i=0):(a===e&&(a=0),i<0&&(i=e-1)),s[i*e+a]!==0){a-=2,i++;continue}else s[i*e+a]=o++;a++,i--}return s}import{Matrix4 as mo,Vector2 as go,Vector3 as vo}from"three";var lt={name:"PoissonDenoiseShader",defines:{SAMPLES:16,SAMPLE_VECTORS:Ps(16,2,1),NORMAL_VECTOR_TYPE:1},uniforms:{tDiffuse:{value:null},tNormal:{value:null},tDepth:{value:null},tNoise:{value:null},resolution:{value:new go},cameraProjectionMatrixInverse:{value:new mo},lumaPhi:{value:5},depthPhi:{value:5},normalPhi:{value:5},radius:{value:4},index:{value:0}},vertexShader:`

		varying vec2 vUv;

		void main() {
			vUv = uv;
			gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 );
		}`,fragmentShader:`

		varying vec2 vUv;

		uniform sampler2D tDiffuse;
		uniform sampler2D tNormal;
		uniform sampler2D tDepth;
		uniform sampler2D tNoise;
		uniform vec2 resolution;
		uniform mat4 cameraProjectionMatrixInverse;
		uniform float lumaPhi;
		uniform float depthPhi;
		uniform float normalPhi;
		uniform float radius;
		uniform int index;

		#include <common>
		#include <packing>

		#ifndef SAMPLE_LUMINANCE
		#define SAMPLE_LUMINANCE dot(vec3(0.2125, 0.7154, 0.0721), a)
		#endif

		#ifndef FRAGMENT_OUTPUT
		#define FRAGMENT_OUTPUT vec4(denoised, 1.)
		#endif

		float getLuminance(const in vec3 a) {
			return SAMPLE_LUMINANCE;
		}

		const vec3 poissonDisk[SAMPLES] = SAMPLE_VECTORS;

		vec3 getViewPosition( const in vec2 screenPosition, const in float depth ) {
			#ifdef USE_REVERSED_DEPTH_BUFFER
				vec4 clipSpacePosition = vec4( vec2( screenPosition ) * 2.0 - 1.0, depth, 1.0 );
			#else
				vec4 clipSpacePosition = vec4( vec3( screenPosition, depth ) * 2.0 - 1.0, 1.0 );
			#endif
			vec4 viewSpacePosition = cameraProjectionMatrixInverse * clipSpacePosition;
			return viewSpacePosition.xyz / viewSpacePosition.w;
		}

		float getDepth(const vec2 uv) {
			return textureLod(tDepth, uv.xy, 0.0).r;
		}

		float fetchDepth(const ivec2 uv) {
			return texelFetch(tDepth, uv.xy, 0).r;
		}

		vec3 computeNormalFromDepth(const vec2 uv) {
			vec2 size = vec2(textureSize(tDepth, 0));
			ivec2 p = ivec2(uv * size);
			float c0 = fetchDepth(p);
			float l2 = fetchDepth(p - ivec2(2, 0));
			float l1 = fetchDepth(p - ivec2(1, 0));
			float r1 = fetchDepth(p + ivec2(1, 0));
			float r2 = fetchDepth(p + ivec2(2, 0));
			float b2 = fetchDepth(p - ivec2(0, 2));
			float b1 = fetchDepth(p - ivec2(0, 1));
			float t1 = fetchDepth(p + ivec2(0, 1));
			float t2 = fetchDepth(p + ivec2(0, 2));
			float dl = abs((2.0 * l1 - l2) - c0);
			float dr = abs((2.0 * r1 - r2) - c0);
			float db = abs((2.0 * b1 - b2) - c0);
			float dt = abs((2.0 * t1 - t2) - c0);
			vec3 ce = getViewPosition(uv, c0).xyz;
			vec3 dpdx = (dl < dr) ?  ce - getViewPosition((uv - vec2(1.0 / size.x, 0.0)), l1).xyz
									: -ce + getViewPosition((uv + vec2(1.0 / size.x, 0.0)), r1).xyz;
			vec3 dpdy = (db < dt) ?  ce - getViewPosition((uv - vec2(0.0, 1.0 / size.y)), b1).xyz
									: -ce + getViewPosition((uv + vec2(0.0, 1.0 / size.y)), t1).xyz;
			return normalize(cross(dpdx, dpdy));
		}

		vec3 getViewNormal(const vec2 uv) {
		#if NORMAL_VECTOR_TYPE == 2
			return normalize(textureLod(tNormal, uv, 0.).rgb);
		#elif NORMAL_VECTOR_TYPE == 1
			return unpackRGBToNormal(textureLod(tNormal, uv, 0.).rgb);
		#else
			return computeNormalFromDepth(uv);
		#endif
		}

		void denoiseSample(in vec3 center, in vec3 viewNormal, in vec3 viewPos, in vec2 sampleUv, inout vec3 denoised, inout float totalWeight) {
			vec4 sampleTexel = textureLod(tDiffuse, sampleUv, 0.0);
			float sampleDepth = getDepth(sampleUv);
			vec3 sampleNormal = getViewNormal(sampleUv);
			vec3 neighborColor = sampleTexel.rgb;
			vec3 viewPosSample = getViewPosition(sampleUv, sampleDepth);

			float normalDiff = dot(viewNormal, sampleNormal);
			float normalSimilarity = pow(max(normalDiff, 0.), normalPhi);
			float lumaDiff = abs(getLuminance(neighborColor) - getLuminance(center));
			float lumaSimilarity = max(1.0 - lumaDiff / lumaPhi, 0.0);
			float depthDiff = abs(dot(viewPos - viewPosSample, viewNormal));
			float depthSimilarity = max(1. - depthDiff / depthPhi, 0.);
			float w = lumaSimilarity * depthSimilarity * normalSimilarity;

			denoised += w * neighborColor;
			totalWeight += w;
		}

		void main() {
			float depth = getDepth(vUv.xy);
			vec3 viewNormal = getViewNormal(vUv);
			if (depth == 1. || dot(viewNormal, viewNormal) == 0.) {
				discard;
				return;
			}
			vec4 texel = textureLod(tDiffuse, vUv, 0.0);
			vec3 center = texel.rgb;
			vec3 viewPos = getViewPosition(vUv, depth);

			vec2 noiseResolution = vec2(textureSize(tNoise, 0));
			vec2 noiseUv = vUv * resolution / noiseResolution;
			vec4 noiseTexel = textureLod(tNoise, noiseUv, 0.0);
      		vec2 noiseVec = vec2(sin(noiseTexel[index % 4] * 2. * PI), cos(noiseTexel[index % 4] * 2. * PI));
    		mat2 rotationMatrix = mat2(noiseVec.x, -noiseVec.y, noiseVec.x, noiseVec.y);

			float totalWeight = 1.0;
			vec3 denoised = texel.rgb;
			for (int i = 0; i < SAMPLES; i++) {
				vec3 sampleDir = poissonDisk[i];
				vec2 offset = rotationMatrix * (sampleDir.xy * (1. + sampleDir.z * (radius - 1.)) / resolution);
				vec2 sampleUv = vUv + offset;
				denoiseSample(center, viewNormal, viewPos, sampleUv, denoised, totalWeight);
			}

			if (totalWeight > 0.) {
				denoised /= totalWeight;
			}
			gl_FragColor = FRAGMENT_OUTPUT;
		}`};function Ps(h,e,t){let s=xo(h,e,t),i="vec3[SAMPLES](";for(let a=0;a<h;a++){let o=s[a];i+=`vec3(${o.x}, ${o.y}, ${o.z})${a<h-1?",":")"}`}return i}function xo(h,e,t){let s=[];for(let i=0;i<h;i++){let a=2*Math.PI*e*i/h,o=Math.pow(i/(h-1),t);s.push(new vo(Math.cos(a),Math.sin(a),o))}return s}var At=class{constructor(e=Math){this.grad3=[[1,1,0],[-1,1,0],[1,-1,0],[-1,-1,0],[1,0,1],[-1,0,1],[1,0,-1],[-1,0,-1],[0,1,1],[0,-1,1],[0,1,-1],[0,-1,-1]],this.grad4=[[0,1,1,1],[0,1,1,-1],[0,1,-1,1],[0,1,-1,-1],[0,-1,1,1],[0,-1,1,-1],[0,-1,-1,1],[0,-1,-1,-1],[1,0,1,1],[1,0,1,-1],[1,0,-1,1],[1,0,-1,-1],[-1,0,1,1],[-1,0,1,-1],[-1,0,-1,1],[-1,0,-1,-1],[1,1,0,1],[1,1,0,-1],[1,-1,0,1],[1,-1,0,-1],[-1,1,0,1],[-1,1,0,-1],[-1,-1,0,1],[-1,-1,0,-1],[1,1,1,0],[1,1,-1,0],[1,-1,1,0],[1,-1,-1,0],[-1,1,1,0],[-1,1,-1,0],[-1,-1,1,0],[-1,-1,-1,0]],this.p=[];for(let t=0;t<256;t++)this.p[t]=Math.floor(e.random()*256);this.perm=[];for(let t=0;t<512;t++)this.perm[t]=this.p[t&255];this.simplex=[[0,1,2,3],[0,1,3,2],[0,0,0,0],[0,2,3,1],[0,0,0,0],[0,0,0,0],[0,0,0,0],[1,2,3,0],[0,2,1,3],[0,0,0,0],[0,3,1,2],[0,3,2,1],[0,0,0,0],[0,0,0,0],[0,0,0,0],[1,3,2,0],[0,0,0,0],[0,0,0,0],[0,0,0,0],[0,0,0,0],[0,0,0,0],[0,0,0,0],[0,0,0,0],[0,0,0,0],[1,2,0,3],[0,0,0,0],[1,3,0,2],[0,0,0,0],[0,0,0,0],[0,0,0,0],[2,3,0,1],[2,3,1,0],[1,0,2,3],[1,0,3,2],[0,0,0,0],[0,0,0,0],[0,0,0,0],[2,0,3,1],[0,0,0,0],[2,1,3,0],[0,0,0,0],[0,0,0,0],[0,0,0,0],[0,0,0,0],[0,0,0,0],[0,0,0,0],[0,0,0,0],[0,0,0,0],[2,0,1,3],[0,0,0,0],[0,0,0,0],[0,0,0,0],[3,0,1,2],[3,0,2,1],[0,0,0,0],[3,1,2,0],[2,1,0,3],[0,0,0,0],[0,0,0,0],[0,0,0,0],[3,1,0,2],[0,0,0,0],[3,2,0,1],[3,2,1,0]]}noise(e,t){let s,i,a,o=.5*(Math.sqrt(3)-1),n=(e+t)*o,r=Math.floor(e+n),l=Math.floor(t+n),c=(3-Math.sqrt(3))/6,u=(r+l)*c,d=r-u,f=l-u,p=e-d,g=t-f,v,m;p>g?(v=1,m=0):(v=0,m=1);let x=p-v+c,b=g-m+c,M=p-1+2*c,w=g-1+2*c,E=r&255,S=l&255,y=this.perm[E+this.perm[S]]%12,R=this.perm[E+v+this.perm[S+m]]%12,k=this.perm[E+1+this.perm[S+1]]%12,z=.5-p*p-g*g;z<0?s=0:(z*=z,s=z*z*this._dot(this.grad3[y],p,g));let D=.5-x*x-b*b;D<0?i=0:(D*=D,i=D*D*this._dot(this.grad3[R],x,b));let _=.5-M*M-w*w;return _<0?a=0:(_*=_,a=_*_*this._dot(this.grad3[k],M,w)),70*(s+i+a)}noise3d(e,t,s){let i,a,o,n,l=(e+t+s)*.3333333333333333,c=Math.floor(e+l),u=Math.floor(t+l),d=Math.floor(s+l),f=1/6,p=(c+u+d)*f,g=c-p,v=u-p,m=d-p,x=e-g,b=t-v,M=s-m,w,E,S,y,R,k;x>=b?b>=M?(w=1,E=0,S=0,y=1,R=1,k=0):x>=M?(w=1,E=0,S=0,y=1,R=0,k=1):(w=0,E=0,S=1,y=1,R=0,k=1):b<M?(w=0,E=0,S=1,y=0,R=1,k=1):x<M?(w=0,E=1,S=0,y=0,R=1,k=1):(w=0,E=1,S=0,y=1,R=1,k=0);let z=x-w+f,D=b-E+f,_=M-S+f,W=x-y+2*f,oe=b-R+2*f,te=M-k+2*f,fe=x-1+3*f,We=b-1+3*f,Z=M-1+3*f,ze=c&255,He=u&255,Ce=d&255,Mt=this.perm[ze+this.perm[He+this.perm[Ce]]]%12,Tt=this.perm[ze+w+this.perm[He+E+this.perm[Ce+S]]]%12,Et=this.perm[ze+y+this.perm[He+R+this.perm[Ce+k]]]%12,St=this.perm[ze+1+this.perm[He+1+this.perm[Ce+1]]]%12,me=.6-x*x-b*b-M*M;me<0?i=0:(me*=me,i=me*me*this._dot3(this.grad3[Mt],x,b,M));let ge=.6-z*z-D*D-_*_;ge<0?a=0:(ge*=ge,a=ge*ge*this._dot3(this.grad3[Tt],z,D,_));let ve=.6-W*W-oe*oe-te*te;ve<0?o=0:(ve*=ve,o=ve*ve*this._dot3(this.grad3[Et],W,oe,te));let xe=.6-fe*fe-We*We-Z*Z;return xe<0?n=0:(xe*=xe,n=xe*xe*this._dot3(this.grad3[St],fe,We,Z)),32*(i+a+o+n)}noise4d(e,t,s,i){let a=this.grad4,o=this.simplex,n=this.perm,r=(Math.sqrt(5)-1)/4,l=(5-Math.sqrt(5))/20,c,u,d,f,p,g=(e+t+s+i)*r,v=Math.floor(e+g),m=Math.floor(t+g),x=Math.floor(s+g),b=Math.floor(i+g),M=(v+m+x+b)*l,w=v-M,E=m-M,S=x-M,y=b-M,R=e-w,k=t-E,z=s-S,D=i-y,_=R>k?32:0,W=R>z?16:0,oe=k>z?8:0,te=R>D?4:0,fe=k>D?2:0,We=z>D?1:0,Z=_+W+oe+te+fe+We,ze=o[Z][0]>=3?1:0,He=o[Z][1]>=3?1:0,Ce=o[Z][2]>=3?1:0,Mt=o[Z][3]>=3?1:0,Tt=o[Z][0]>=2?1:0,Et=o[Z][1]>=2?1:0,St=o[Z][2]>=2?1:0,me=o[Z][3]>=2?1:0,ge=o[Z][0]>=1?1:0,ve=o[Z][1]>=1?1:0,xe=o[Z][2]>=1?1:0,Qs=o[Z][3]>=1?1:0,os=R-ze+l,as=k-He+l,ns=z-Ce+l,rs=D-Mt+l,ls=R-Tt+2*l,hs=k-Et+2*l,cs=z-St+2*l,us=D-me+2*l,ds=R-ge+3*l,ps=k-ve+3*l,fs=z-xe+3*l,ms=D-Qs+3*l,gs=R-1+4*l,vs=k-1+4*l,xs=z-1+4*l,ws=D-1+4*l,$e=v&255,qe=m&255,Ye=x&255,Ke=b&255,Vi=n[$e+n[qe+n[Ye+n[Ke]]]]%32,Oi=n[$e+ze+n[qe+He+n[Ye+Ce+n[Ke+Mt]]]]%32,ji=n[$e+Tt+n[qe+Et+n[Ye+St+n[Ke+me]]]]%32,Wi=n[$e+ge+n[qe+ve+n[Ye+xe+n[Ke+Qs]]]]%32,$i=n[$e+1+n[qe+1+n[Ye+1+n[Ke+1]]]]%32,Xe=.6-R*R-k*k-z*z-D*D;Xe<0?c=0:(Xe*=Xe,c=Xe*Xe*this._dot4(a[Vi],R,k,z,D));let Qe=.6-os*os-as*as-ns*ns-rs*rs;Qe<0?u=0:(Qe*=Qe,u=Qe*Qe*this._dot4(a[Oi],os,as,ns,rs));let Ze=.6-ls*ls-hs*hs-cs*cs-us*us;Ze<0?d=0:(Ze*=Ze,d=Ze*Ze*this._dot4(a[ji],ls,hs,cs,us));let Je=.6-ds*ds-ps*ps-fs*fs-ms*ms;Je<0?f=0:(Je*=Je,f=Je*Je*this._dot4(a[Wi],ds,ps,fs,ms));let et=.6-gs*gs-vs*vs-xs*xs-ws*ws;return et<0?p=0:(et*=et,p=et*et*this._dot4(a[$i],gs,vs,xs,ws)),27*(c+u+d+f+p)}_dot(e,t,s){return e[0]*t+e[1]*s}_dot3(e,t,s,i){return e[0]*t+e[1]*s+e[2]*i}_dot4(e,t,s,i,a){return e[0]*t+e[1]*s+e[2]*i+e[3]*a}};var Be=class h extends Ge{constructor(e,t,s=512,i=512,a,o,n){super(),this.width=s,this.height=i,this.clear=!0,this.camera=t,this.scene=e,this.output=0,this._renderGBuffer=!0,this._visibilityCache=[],this.blendIntensity=1,this.pdRings=2,this.pdRadiusExponent=2,this.pdSamples=16,this.gtaoNoiseTexture=xi(),this.pdNoiseTexture=this._generateNoise(),this.gtaoRenderTarget=new Ei(this.width,this.height,{type:yi,depthBuffer:!1}),this.pdRenderTarget=this.gtaoRenderTarget.clone(),this.gtaoMaterial=new ht({defines:Object.assign({},nt.defines),uniforms:ct.clone(nt.uniforms),vertexShader:nt.vertexShader,fragmentShader:nt.fragmentShader,blending:Se,depthTest:!1,depthWrite:!1}),this.gtaoMaterial.defines.PERSPECTIVE_CAMERA=this.camera.isPerspectiveCamera?1:0,this.gtaoMaterial.uniforms.tNoise.value=this.gtaoNoiseTexture,this.gtaoMaterial.uniforms.resolution.value.set(this.width,this.height),this.gtaoMaterial.uniforms.cameraNear.value=this.camera.near,this.gtaoMaterial.uniforms.cameraFar.value=this.camera.far,this.normalMaterial=new Eo,this.normalMaterial.blending=Se,this.pdMaterial=new ht({defines:Object.assign({},lt.defines),uniforms:ct.clone(lt.uniforms),vertexShader:lt.vertexShader,fragmentShader:lt.fragmentShader,depthTest:!1,depthWrite:!1}),this.pdMaterial.uniforms.tDiffuse.value=this.gtaoRenderTarget.texture,this.pdMaterial.uniforms.tNoise.value=this.pdNoiseTexture,this.pdMaterial.uniforms.resolution.value.set(this.width,this.height),this.pdMaterial.uniforms.lumaPhi.value=10,this.pdMaterial.uniforms.depthPhi.value=2,this.pdMaterial.uniforms.normalPhi.value=3,this.pdMaterial.uniforms.radius.value=8,this.depthRenderMaterial=new ht({defines:Object.assign({},rt.defines),uniforms:ct.clone(rt.uniforms),vertexShader:rt.vertexShader,fragmentShader:rt.fragmentShader,blending:Se}),this.depthRenderMaterial.uniforms.cameraNear.value=this.camera.near,this.depthRenderMaterial.uniforms.cameraFar.value=this.camera.far,this.copyMaterial=new ht({uniforms:ct.clone(Te.uniforms),vertexShader:Te.vertexShader,fragmentShader:Te.fragmentShader,transparent:!0,depthTest:!1,depthWrite:!1,blendSrc:bi,blendDst:Ft,blendEquation:Lt,blendSrcAlpha:wi,blendDstAlpha:Ft,blendEquationAlpha:Lt}),this.blendMaterial=new ht({uniforms:ct.clone(Pt.uniforms),vertexShader:Pt.vertexShader,fragmentShader:Pt.fragmentShader,transparent:!0,depthTest:!1,depthWrite:!1,blending:bo,blendSrc:bi,blendDst:Ft,blendEquation:Lt,blendSrcAlpha:wi,blendDstAlpha:Ft,blendEquationAlpha:Lt}),this._fsQuad=new pe(null),this._originalClearColor=new wo,this.setGBuffer(a?a.depthTexture:void 0,a?a.normalTexture:void 0),o!==void 0&&this.updateGtaoMaterial(o),n!==void 0&&this.updatePdMaterial(n)}setSize(e,t){this.width=e,this.height=t,this.gtaoRenderTarget.setSize(e,t),this.normalRenderTarget&&this.normalRenderTarget.setSize(e,t),this.pdRenderTarget.setSize(e,t),this.gtaoMaterial.uniforms.resolution.value.set(e,t),this.gtaoMaterial.uniforms.cameraProjectionMatrix.value.copy(this.camera.projectionMatrix),this.gtaoMaterial.uniforms.cameraProjectionMatrixInverse.value.copy(this.camera.projectionMatrixInverse),this.pdMaterial.uniforms.resolution.value.set(e,t),this.pdMaterial.uniforms.cameraProjectionMatrixInverse.value.copy(this.camera.projectionMatrixInverse)}dispose(){this.gtaoNoiseTexture.dispose(),this.pdNoiseTexture.dispose(),this.normalRenderTarget&&this.normalRenderTarget.dispose(),this.gtaoRenderTarget.dispose(),this.pdRenderTarget.dispose(),this.normalMaterial.dispose(),this.pdMaterial.dispose(),this.copyMaterial.dispose(),this.depthRenderMaterial.dispose(),this._fsQuad.dispose()}get gtaoMap(){return this.pdRenderTarget.texture}setGBuffer(e,t){if(e!==void 0)this.depthTexture=e,this.normalTexture=t,this._renderGBuffer=!1;else{if(this.normalRenderTarget===void 0){let i=new Mo;i.format=To,i.type=ko,this.normalRenderTarget=new Ei(this.width,this.height,{minFilter:Mi,magFilter:Mi,type:yi,depthTexture:i})}this.depthTexture=this.normalRenderTarget.depthTexture,this.normalTexture=this.normalRenderTarget.texture,this._renderGBuffer=!0}let s=this.normalTexture?1:0;this.gtaoMaterial.defines.NORMAL_VECTOR_TYPE=s,this.gtaoMaterial.needsUpdate=!0,this.gtaoMaterial.uniforms.tNormal.value=this.normalTexture,this.gtaoMaterial.uniforms.tDepth.value=this.depthTexture,this.pdMaterial.defines.NORMAL_VECTOR_TYPE=s,this.pdMaterial.needsUpdate=!0,this.pdMaterial.uniforms.tNormal.value=this.normalTexture,this.pdMaterial.uniforms.tDepth.value=this.depthTexture,this.depthRenderMaterial.uniforms.tDepth.value=this.depthTexture}setSceneClipBox(e){e?(this.gtaoMaterial.needsUpdate=this.gtaoMaterial.defines.SCENE_CLIP_BOX!==1,this.gtaoMaterial.defines.SCENE_CLIP_BOX=1,this.gtaoMaterial.uniforms.sceneBoxMin.value.copy(e.min),this.gtaoMaterial.uniforms.sceneBoxMax.value.copy(e.max)):(this.gtaoMaterial.needsUpdate=this.gtaoMaterial.defines.SCENE_CLIP_BOX===0,this.gtaoMaterial.defines.SCENE_CLIP_BOX=0)}updateGtaoMaterial(e){e.radius!==void 0&&(this.gtaoMaterial.uniforms.radius.value=e.radius),e.distanceExponent!==void 0&&(this.gtaoMaterial.uniforms.distanceExponent.value=e.distanceExponent),e.thickness!==void 0&&(this.gtaoMaterial.uniforms.thickness.value=e.thickness),e.distanceFallOff!==void 0&&(this.gtaoMaterial.uniforms.distanceFallOff.value=e.distanceFallOff,this.gtaoMaterial.needsUpdate=!0),e.scale!==void 0&&(this.gtaoMaterial.uniforms.scale.value=e.scale),e.samples!==void 0&&e.samples!==this.gtaoMaterial.defines.SAMPLES&&(this.gtaoMaterial.defines.SAMPLES=e.samples,this.gtaoMaterial.needsUpdate=!0),e.screenSpaceRadius!==void 0&&(e.screenSpaceRadius?1:0)!==this.gtaoMaterial.defines.SCREEN_SPACE_RADIUS&&(this.gtaoMaterial.defines.SCREEN_SPACE_RADIUS=e.screenSpaceRadius?1:0,this.gtaoMaterial.needsUpdate=!0)}updatePdMaterial(e){let t=!1;e.lumaPhi!==void 0&&(this.pdMaterial.uniforms.lumaPhi.value=e.lumaPhi),e.depthPhi!==void 0&&(this.pdMaterial.uniforms.depthPhi.value=e.depthPhi),e.normalPhi!==void 0&&(this.pdMaterial.uniforms.normalPhi.value=e.normalPhi),e.radius!==void 0&&e.radius!==this.radius&&(this.pdMaterial.uniforms.radius.value=e.radius),e.radiusExponent!==void 0&&e.radiusExponent!==this.pdRadiusExponent&&(this.pdRadiusExponent=e.radiusExponent,t=!0),e.rings!==void 0&&e.rings!==this.pdRings&&(this.pdRings=e.rings,t=!0),e.samples!==void 0&&e.samples!==this.pdSamples&&(this.pdSamples=e.samples,t=!0),t&&(this.pdMaterial.defines.SAMPLES=this.pdSamples,this.pdMaterial.defines.SAMPLE_VECTORS=Ps(this.pdSamples,this.pdRings,this.pdRadiusExponent),this.pdMaterial.needsUpdate=!0)}render(e,t,s){switch(this._renderGBuffer&&(this._overrideVisibility(),this._renderOverride(e,this.normalMaterial,this.normalRenderTarget,7829503,1),this._restoreVisibility()),this.gtaoMaterial.uniforms.cameraNear.value=this.camera.near,this.gtaoMaterial.uniforms.cameraFar.value=this.camera.far,this.gtaoMaterial.uniforms.cameraProjectionMatrix.value.copy(this.camera.projectionMatrix),this.gtaoMaterial.uniforms.cameraProjectionMatrixInverse.value.copy(this.camera.projectionMatrixInverse),this.gtaoMaterial.uniforms.cameraWorldMatrix.value.copy(this.camera.matrixWorld),this._renderPass(e,this.gtaoMaterial,this.gtaoRenderTarget,16777215,1),this.pdMaterial.uniforms.cameraProjectionMatrixInverse.value.copy(this.camera.projectionMatrixInverse),this._renderPass(e,this.pdMaterial,this.pdRenderTarget,16777215,1),this.output){case h.OUTPUT.Off:break;case h.OUTPUT.Diffuse:this.copyMaterial.uniforms.tDiffuse.value=s.texture,this.copyMaterial.blending=Se,this._renderPass(e,this.copyMaterial,this.renderToScreen?null:t);break;case h.OUTPUT.AO:this.copyMaterial.uniforms.tDiffuse.value=this.gtaoRenderTarget.texture,this.copyMaterial.blending=Se,this._renderPass(e,this.copyMaterial,this.renderToScreen?null:t);break;case h.OUTPUT.Denoise:this.copyMaterial.uniforms.tDiffuse.value=this.pdRenderTarget.texture,this.copyMaterial.blending=Se,this._renderPass(e,this.copyMaterial,this.renderToScreen?null:t);break;case h.OUTPUT.Depth:this.depthRenderMaterial.uniforms.cameraNear.value=this.camera.near,this.depthRenderMaterial.uniforms.cameraFar.value=this.camera.far,this._renderPass(e,this.depthRenderMaterial,this.renderToScreen?null:t);break;case h.OUTPUT.Normal:this.copyMaterial.uniforms.tDiffuse.value=this.normalTexture||null,this.copyMaterial.blending=Se,this._renderPass(e,this.copyMaterial,this.renderToScreen?null:t);break;case h.OUTPUT.Default:this.copyMaterial.uniforms.tDiffuse.value=s.texture,this.copyMaterial.blending=Se,this._renderPass(e,this.copyMaterial,this.renderToScreen?null:t),this.blendMaterial.uniforms.intensity.value=this.blendIntensity,this.blendMaterial.uniforms.tDiffuse.value=this.pdRenderTarget.texture,this._renderPass(e,this.blendMaterial,this.renderToScreen?null:t);break;default:console.warn("THREE.GTAOPass: Unknown output type.")}}_renderPass(e,t,s,i,a){e.getClearColor(this._originalClearColor);let o=e.getClearAlpha(),n=e.autoClear;e.setRenderTarget(s),e.autoClear=!1,i!=null&&(e.setClearColor(i),e.setClearAlpha(a||0),e.clear()),this._fsQuad.material=t,this._fsQuad.render(e),e.autoClear=n,e.setClearColor(this._originalClearColor),e.setClearAlpha(o)}_renderOverride(e,t,s,i,a){e.getClearColor(this._originalClearColor);let o=e.getClearAlpha(),n=e.autoClear;e.setRenderTarget(s),e.autoClear=!1,i=t.clearColor||i,a=t.clearAlpha||a,i!=null&&(e.setClearColor(i),e.setClearAlpha(a||0),e.clear()),this.scene.overrideMaterial=t,e.render(this.scene,this.camera),this.scene.overrideMaterial=null,e.autoClear=n,e.setClearColor(this._originalClearColor),e.setClearAlpha(o)}_overrideVisibility(){let e=this.scene,t=this._visibilityCache;e.traverse(function(s){(s.isPoints||s.isLine||s.isLine2)&&s.visible&&(s.visible=!1,t.push(s))})}_restoreVisibility(){let e=this._visibilityCache;for(let t=0;t<e.length;t++)e[t].visible=!0;e.length=0}_generateNoise(e=64){let t=new At,s=e*e*4,i=new Uint8Array(s);for(let o=0;o<e;o++)for(let n=0;n<e;n++){let r=o,l=n;i[(o*e+n)*4]=(t.noise(r,l)*.5+.5)*255,i[(o*e+n)*4+1]=(t.noise(r+e,l)*.5+.5)*255,i[(o*e+n)*4+2]=(t.noise(r,l+e)*.5+.5)*255,i[(o*e+n)*4+3]=(t.noise(r+e,l+e)*.5+.5)*255}let a=new yo(i,e,e,So,Ro);return a.wrapS=Ti,a.wrapT=Ti,a.needsUpdate=!0,a}};Be.OUTPUT={Off:-1,Default:0,Diffuse:1,Depth:2,Normal:3,AO:4,Denoise:5};import{Vector2 as zo}from"three";var As={name:"FXAAShader",uniforms:{tDiffuse:{value:null},resolution:{value:new zo(1/1024,1/512)}},vertexShader:`

		varying vec2 vUv;

		void main() {

			vUv = uv;
			gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 );

		}`,fragmentShader:`

		uniform sampler2D tDiffuse;
		uniform vec2 resolution;
		varying vec2 vUv;

		#define EDGE_STEP_COUNT 6
		#define EDGE_GUESS 8.0
		#define EDGE_STEPS 1.0, 1.5, 2.0, 2.0, 2.0, 4.0
		const float edgeSteps[EDGE_STEP_COUNT] = float[EDGE_STEP_COUNT]( EDGE_STEPS );

		float _ContrastThreshold = 0.0312;
		float _RelativeThreshold = 0.063;
		float _SubpixelBlending = 1.0;

		vec4 Sample( sampler2D  tex2D, vec2 uv ) {

			return texture( tex2D, uv );

		}

		float SampleLuminance( sampler2D tex2D, vec2 uv ) {

			return dot( Sample( tex2D, uv ).rgb, vec3( 0.3, 0.59, 0.11 ) );

		}

		float SampleLuminance( sampler2D tex2D, vec2 texSize, vec2 uv, float uOffset, float vOffset ) {

			uv += texSize * vec2(uOffset, vOffset);
			return SampleLuminance(tex2D, uv);

		}

		struct LuminanceData {

			float m, n, e, s, w;
			float ne, nw, se, sw;
			float highest, lowest, contrast;

		};

		LuminanceData SampleLuminanceNeighborhood( sampler2D tex2D, vec2 texSize, vec2 uv ) {

			LuminanceData l;
			l.m = SampleLuminance( tex2D, uv );
			l.n = SampleLuminance( tex2D, texSize, uv,  0.0,  1.0 );
			l.e = SampleLuminance( tex2D, texSize, uv,  1.0,  0.0 );
			l.s = SampleLuminance( tex2D, texSize, uv,  0.0, -1.0 );
			l.w = SampleLuminance( tex2D, texSize, uv, -1.0,  0.0 );

			l.ne = SampleLuminance( tex2D, texSize, uv,  1.0,  1.0 );
			l.nw = SampleLuminance( tex2D, texSize, uv, -1.0,  1.0 );
			l.se = SampleLuminance( tex2D, texSize, uv,  1.0, -1.0 );
			l.sw = SampleLuminance( tex2D, texSize, uv, -1.0, -1.0 );

			l.highest = max( max( max( max( l.n, l.e ), l.s ), l.w ), l.m );
			l.lowest = min( min( min( min( l.n, l.e ), l.s ), l.w ), l.m );
			l.contrast = l.highest - l.lowest;
			return l;

		}

		bool ShouldSkipPixel( LuminanceData l ) {

			float threshold = max( _ContrastThreshold, _RelativeThreshold * l.highest );
			return l.contrast < threshold;

		}

		float DeterminePixelBlendFactor( LuminanceData l ) {

			float f = 2.0 * ( l.n + l.e + l.s + l.w );
			f += l.ne + l.nw + l.se + l.sw;
			f *= 1.0 / 12.0;
			f = abs( f - l.m );
			f = clamp( f / l.contrast, 0.0, 1.0 );

			float blendFactor = smoothstep( 0.0, 1.0, f );
			return blendFactor * blendFactor * _SubpixelBlending;

		}

		struct EdgeData {

			bool isHorizontal;
			float pixelStep;
			float oppositeLuminance, gradient;

		};

		EdgeData DetermineEdge( vec2 texSize, LuminanceData l ) {

			EdgeData e;
			float horizontal =
				abs( l.n + l.s - 2.0 * l.m ) * 2.0 +
				abs( l.ne + l.se - 2.0 * l.e ) +
				abs( l.nw + l.sw - 2.0 * l.w );
			float vertical =
				abs( l.e + l.w - 2.0 * l.m ) * 2.0 +
				abs( l.ne + l.nw - 2.0 * l.n ) +
				abs( l.se + l.sw - 2.0 * l.s );
			e.isHorizontal = horizontal >= vertical;

			float pLuminance = e.isHorizontal ? l.n : l.e;
			float nLuminance = e.isHorizontal ? l.s : l.w;
			float pGradient = abs( pLuminance - l.m );
			float nGradient = abs( nLuminance - l.m );

			e.pixelStep = e.isHorizontal ? texSize.y : texSize.x;

			if (pGradient < nGradient) {

				e.pixelStep = -e.pixelStep;
				e.oppositeLuminance = nLuminance;
				e.gradient = nGradient;

			} else {

				e.oppositeLuminance = pLuminance;
				e.gradient = pGradient;

			}

			return e;

		}

		float DetermineEdgeBlendFactor( sampler2D  tex2D, vec2 texSize, LuminanceData l, EdgeData e, vec2 uv ) {

			vec2 uvEdge = uv;
			vec2 edgeStep;
			if (e.isHorizontal) {

				uvEdge.y += e.pixelStep * 0.5;
				edgeStep = vec2( texSize.x, 0.0 );

			} else {

				uvEdge.x += e.pixelStep * 0.5;
				edgeStep = vec2( 0.0, texSize.y );

			}

			float edgeLuminance = ( l.m + e.oppositeLuminance ) * 0.5;
			float gradientThreshold = e.gradient * 0.25;

			vec2 puv = uvEdge + edgeStep * edgeSteps[0];
			float pLuminanceDelta = SampleLuminance( tex2D, puv ) - edgeLuminance;
			bool pAtEnd = abs( pLuminanceDelta ) >= gradientThreshold;

			for ( int i = 1; i < EDGE_STEP_COUNT && !pAtEnd; i++ ) {

				puv += edgeStep * edgeSteps[i];
				pLuminanceDelta = SampleLuminance( tex2D, puv ) - edgeLuminance;
				pAtEnd = abs( pLuminanceDelta ) >= gradientThreshold;

			}

			if ( !pAtEnd ) {

				puv += edgeStep * EDGE_GUESS;

			}

			vec2 nuv = uvEdge - edgeStep * edgeSteps[0];
			float nLuminanceDelta = SampleLuminance( tex2D, nuv ) - edgeLuminance;
			bool nAtEnd = abs( nLuminanceDelta ) >= gradientThreshold;

			for ( int i = 1; i < EDGE_STEP_COUNT && !nAtEnd; i++ ) {

				nuv -= edgeStep * edgeSteps[i];
				nLuminanceDelta = SampleLuminance( tex2D, nuv ) - edgeLuminance;
				nAtEnd = abs( nLuminanceDelta ) >= gradientThreshold;

			}

			if ( !nAtEnd ) {

				nuv -= edgeStep * EDGE_GUESS;

			}

			float pDistance, nDistance;
			if ( e.isHorizontal ) {

				pDistance = puv.x - uv.x;
				nDistance = uv.x - nuv.x;

			} else {

				pDistance = puv.y - uv.y;
				nDistance = uv.y - nuv.y;

			}

			float shortestDistance;
			bool deltaSign;
			if ( pDistance <= nDistance ) {

				shortestDistance = pDistance;
				deltaSign = pLuminanceDelta >= 0.0;

			} else {

				shortestDistance = nDistance;
				deltaSign = nLuminanceDelta >= 0.0;

			}

			if ( deltaSign == ( l.m - edgeLuminance >= 0.0 ) ) {

				return 0.0;

			}

			return 0.5 - shortestDistance / ( pDistance + nDistance );

		}

		vec4 ApplyFXAA( sampler2D  tex2D, vec2 texSize, vec2 uv ) {

			LuminanceData luminance = SampleLuminanceNeighborhood( tex2D, texSize, uv );
			if ( ShouldSkipPixel( luminance ) ) {

				return Sample( tex2D, uv );

			}

			float pixelBlend = DeterminePixelBlendFactor( luminance );
			EdgeData edge = DetermineEdge( texSize, luminance );
			float edgeBlend = DetermineEdgeBlendFactor( tex2D, texSize, luminance, edge, uv );
			float finalBlend = max( pixelBlend, edgeBlend );

			if (edge.isHorizontal) {

				uv.y += edge.pixelStep * finalBlend;

			} else {

				uv.x += edge.pixelStep * finalBlend;

			}

			return Sample( tex2D, uv );

		}

		void main() {

			gl_FragColor = ApplyFXAA( tDiffuse, resolution.xy, vUv );

		}`};var ut=[170,260,360,520],Si={uniforms:{tDiffuse:{value:null},tDepth:{value:null},uProjInv:{value:new B.Matrix4},uViewInv:{value:new B.Matrix4},uCam:{value:new B.Vector3},uFogCol:{value:new B.Color},uSunDir:{value:new B.Vector3(0,1,0)},uSunCol:{value:new B.Color},uFogNear:{value:60},uFogFar:{value:300},uFogDen:{value:.006},uFogFall:{value:.035},uExposure:{value:1},uSat:{value:1.16},uCon:{value:1.12},uVig:{value:.3},uHurt:{value:0},uTime:{value:0},uWarm:{value:0},uTexel:{value:new B.Vector2(1/1024,1/1024)},uSharp:{value:0}},vertexShader:"varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }",fragmentShader:`
    uniform sampler2D tDiffuse, tDepth;
    uniform mat4 uProjInv, uViewInv; uniform vec3 uCam;
    uniform vec3 uFogCol, uSunDir, uSunCol; uniform float uFogNear, uFogFar, uFogDen, uFogFall;
    uniform float uExposure, uSat, uCon, uVig, uHurt, uTime, uWarm, uSharp; uniform vec2 uTexel;
    varying vec2 vUv;
    vec3 aces(vec3 x) { // Hill's fitted ACES
      const mat3 i = mat3(0.59719, 0.07600, 0.02840, 0.35458, 0.90834, 0.13383, 0.04823, 0.01566, 0.83777);
      const mat3 o = mat3(1.60475, -0.10208, -0.00327, -0.53108, 1.10813, -0.07276, -0.07367, -0.00605, 1.07602);
      x = i * x;
      vec3 a = x * (x + 0.0245786) - 0.000090537, b = x * (0.983729 * x + 0.4329510) + 0.238081;
      return clamp(o * (a / b), 0.0, 1.0);
    }
    vec3 toSRGB(vec3 c) { return mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c)); }
    void main() {
      vec3 c = texture2D(tDiffuse, vUv).rgb;
      if (uSharp > 0.0) { // drawn below full resolution: a little contrast-adaptive sharpening
        vec3 n = texture2D(tDiffuse, vUv + vec2(0.0, uTexel.y)).rgb, s = texture2D(tDiffuse, vUv - vec2(0.0, uTexel.y)).rgb;
        vec3 e = texture2D(tDiffuse, vUv + vec2(uTexel.x, 0.0)).rgb, w = texture2D(tDiffuse, vUv - vec2(uTexel.x, 0.0)).rgb;
        vec3 mn = min(c, min(min(n, s), min(e, w))), mx = max(c, max(max(n, s), max(e, w)));
        vec3 amp = clamp(min(mn, 2.0 - mx) / max(mx, 1e-4), 0.0, 1.0);
        vec3 k = -sqrt(amp) * uSharp * 0.2;
        c = max((c + (n + s + e + w) * k) / (1.0 + 4.0 * k), 0.0);
      }
      float d = texture2D(tDepth, vUv).x;
      if (d < 1.0) {
        vec4 v = uProjInv * vec4(vUv * 2.0 - 1.0, d * 2.0 - 1.0, 1.0);
        v.xyz /= v.w;
        float dist = length(v.xyz);
        if (dist < 1200.0) {                       // the hills and the moon are a backdrop: no fog
          vec3 dir = normalize((uViewInv * vec4(v.xyz, 0.0)).xyz);
          // height fog: thick in the streets, thin above the roofs (analytic integral along the ray)
          float k = uFogFall * dir.y * dist;
          float amount = uFogDen * exp(-uFogFall * max(uCam.y, 0.0)) * dist * (abs(k) > 1e-3 ? (1.0 - exp(-k)) / k : 1.0);
          float f = 1.0 - exp(-amount);
          f = max(f, smoothstep(uFogNear, uFogFar, dist)); // and nothing past the view distance
          vec3 fc = uFogCol + uSunCol * pow(max(dot(dir, uSunDir), 0.0), 7.0) * 0.8;
          c = mix(c, fc, clamp(f, 0.0, 1.0));
        }
      }
      c = toSRGB(aces(c * uExposure));
      // grading on the display image (as a colourist would)
      float l = dot(c, vec3(0.299, 0.587, 0.114));
      c = mix(vec3(l), c, uSat);
      c = clamp((c - 0.5) * uCon + 0.5, 0.0, 1.0);
      c *= vec3(1.0 + uWarm * 0.05, 1.0, 1.0 - uWarm * 0.04);
      vec2 q = vUv - 0.5;
      float r = dot(q, q);
      c *= 1.0 - uVig * smoothstep(0.1, 0.6, r);
      float edge = smoothstep(0.12, 0.5, r) * uHurt * (0.75 + 0.25 * sin(uTime * 9.0));
      c = mix(c, vec3(0.55, 0.0, 0.03), edge);
      float nz = fract(sin(dot(gl_FragCoord.xy + uTime, vec2(12.9898, 78.233))) * 43758.5453);
      c += (nz - 0.5) / 255.0;
      gl_FragColor = vec4(c, 1.0);
    }`},_t=class{constructor(e,t){this.g=e,this.sky=t;let s=e.three;this.renderer=s.renderer,this.scene=s.scene,this.camera=s.camera,this.camera.near=.08,this.camera.far=6e3,this.quality=-1,this.scale=1,this.fogNear=60,this.fogFar=260,this.final=new B.ShaderMaterial({...Si,uniforms:B.UniformsUtils.clone(Si.uniforms),depthTest:!1,depthWrite:!1}),this.finalQuad=new pe(this.final),this.fxaa=new B.ShaderMaterial({...As,uniforms:B.UniformsUtils.clone(As.uniforms),depthTest:!1,depthWrite:!1}),this.fxaaQuad=new pe(this.fxaa),this.onQualityFns=[],this.renderer.autoClear=!0,s.setPipeline(i=>this.render(i)),s.onQuality(i=>this.build(i)),s.onScale(i=>{this.scale=i,this.quality>=0&&this.resize()}),new ResizeObserver(()=>this.resize()).observe(e.root)}size(){return[this.g.root.clientWidth||innerWidth,this.g.root.clientHeight||innerHeight]}outRatio(e){let t=devicePixelRatio||1;return[1,1,Math.min(t,1.25),Math.min(t,1.5)][e]}build(e){this.quality=e;let t=this.renderer;t.setPixelRatio(this.outRatio(e)),t.shadowMap.enabled=e>=1,t.shadowMap.type=B.PCFShadowMap;let s=this.sky.sun,i=[512,1024,2048,4096][e];s.shadow.mapSize.x!==i&&(s.shadow.mapSize.set(i,i),s.shadow.map?.dispose(),s.shadow.map=null),s.castShadow=e>=1,this.sky.setShadowSize([45,50,65,85][e]),this.fogFar=ut[e],this.fogNear=ut[e]*.35,t.shadowMap.needsUpdate=!0,this.msaa=e>=2?4:0,this.useFxaa=e<2,this.bloomOn=e>=1,this.gtaoOn=e>=3,this.rtKey="",this.resize();for(let a of this.onQualityFns)a(e)}onQuality(e){this.onQualityFns.push(e),this.quality>=0&&e(this.quality)}resize(){if(this.quality<0)return;let[e,t]=this.size(),s=this.renderer;s.setSize(e,t),this.camera.aspect=e/t,this.camera.updateProjectionMatrix();let i=s.getPixelRatio(),a=Math.max(1,Math.floor(e*i)),o=Math.max(1,Math.floor(t*i)),n=Math.max(1,Math.round(a*this.scale)),r=Math.max(1,Math.round(o*this.scale)),l=`${n}x${r}x${this.msaa}x${this.bloomOn}x${this.gtaoOn}x${this.useFxaa}x${a}x${o}x${this.quality}`;if(l===this.rtKey)return;this.rtKey=l,this.sceneRT?.dispose(),this.sceneRT?.depthTexture?.dispose();let c=new B.DepthTexture(n,r);if(this.sceneRT=new B.WebGLRenderTarget(n,r,{type:B.HalfFloatType,samples:this.msaa,depthTexture:c}),this.bloomOn){let u=this.quality>=2?1:.5;this.bloom||(this.bloom=new Ne(new B.Vector2(n,r),.25,.4,.93)),this.bloom.setSize(Math.max(1,Math.round(n*u)),Math.max(1,Math.round(r*u)))}this.aoRT?.dispose(),this.aoRT=null,this.gtaoOn&&(this.gtao?.dispose?.(),this.gtao=new Be(this.scene,this.camera,n,r),this.gtao.output=Be.OUTPUT.Default,this.gtao.blendIntensity=.85,this.gtao.updateGtaoMaterial({radius:.6,distanceExponent:1.5,thickness:1,scale:1,samples:12}),this.aoRT=new B.WebGLRenderTarget(n,r,{type:B.HalfFloatType})),this.outRT?.dispose(),this.outRT=null,this.useFxaa&&(this.outRT=new B.WebGLRenderTarget(a,o)),this.final.uniforms.uTexel.value.set(1/n,1/r),this.final.uniforms.uSharp.value=this.scale<.95?1-this.scale:0,this.fxaa.uniforms.resolution.value.set(1/a,1/o)}set hurt(e){this.final.uniforms.uHurt.value=e}render(e){if(this.beforeRender?.(e),!this.sceneRT)return;let t=this.renderer,s=this.camera,i=this.sky,a=this.final.uniforms;t.setRenderTarget(this.sceneRT),t.render(this.scene,s);let o=this.sceneRT;this.gtao&&this.gtaoOn&&(this.gtao.render(t,this.aoRT,o,e,!1),o=this.aoRT),this.bloom&&this.bloomOn&&(this.bloom.strength=.12+.3*i.night,this.bloom.render(t,null,o,e,!1)),s.updateMatrixWorld(),a.tDiffuse.value=o.texture,a.tDepth.value=this.sceneRT.depthTexture,a.uProjInv.value.copy(s.projectionMatrixInverse),a.uViewInv.value.copy(s.matrixWorld),a.uCam.value.copy(s.position),a.uFogCol.value.copy(i.fogColor),a.uSunDir.value.copy(i.sunDir),a.uSunCol.value.copy(i.scatterColor),a.uFogNear.value=this.fogNear,a.uFogFar.value=this.fogFar,a.uFogDen.value=i.fogDensity,a.uExposure.value=t.toneMappingExposure/.6,a.uTime.value+=e,a.uWarm.value=i.warm??0,t.setRenderTarget(this.useFxaa?this.outRT:null),this.finalQuad.render(t),this.useFxaa&&(this.fxaa.uniforms.tDiffuse.value=this.outRT.texture,t.setRenderTarget(null),this.fxaaQuad.render(t))}};import*as C from"three";var Ho=`
attribute float aSize; attribute vec4 aCol; varying vec4 vCol;
void main(){ vCol = aCol; vec4 mv = modelViewMatrix * vec4(position, 1.0); gl_PointSize = aSize * (600.0 / -mv.z); gl_Position = projectionMatrix * mv; }`,Co=`
uniform sampler2D map; varying vec4 vCol;
void main(){ vec4 t = texture2D(map, gl_PointCoord); gl_FragColor = vec4(vCol.rgb, vCol.a * t.a); }`,It=class{constructor(e,t,s){this.max=t,this.n=0,this.pos=new Float32Array(t*3),this.vel=new Float32Array(t*3),this.col=new Float32Array(t*4),this.size=new Float32Array(t),this.life=new Float32Array(t),this.maxLife=new Float32Array(t),this.grow=new Float32Array(t),this.base=new Float32Array(t),this.rgb=new Float32Array(t*3),this.alpha=new Float32Array(t);let i=new C.BufferGeometry;i.setAttribute("position",new C.BufferAttribute(this.pos,3).setUsage(C.DynamicDrawUsage)),i.setAttribute("aCol",new C.BufferAttribute(this.col,4).setUsage(C.DynamicDrawUsage)),i.setAttribute("aSize",new C.BufferAttribute(this.size,1).setUsage(C.DynamicDrawUsage)),this.geo=i;let a=new C.ShaderMaterial({uniforms:{map:{value:Es()}},vertexShader:Ho,fragmentShader:Co,transparent:!0,depthWrite:!1,blending:s?C.AdditiveBlending:C.NormalBlending,fog:!1});this.points=new C.Points(i,a),this.points.frustumCulled=!1,this.points.renderOrder=s?3:2,e.add(this.points)}add(e,t,s,i,a,o,n){let r=this.n<this.max?this.n++:Math.floor(Math.random()*this.max);this.pos.set(e,r*3),this.vel.set(t,r*3),this.life[r]=this.maxLife[r]=s,this.base[r]=i,this.grow[r]=a,this.rgb.set(o,r*3),this.alpha[r]=n}update(e,t){for(let s=0;s<this.n;s++){if(this.life[s]-=e,this.life[s]<=0){let r=--this.n;if(s!==r){for(let[l,c]of[[this.pos,3],[this.vel,3],[this.rgb,3]])l.copyWithin(s*c,r*c,r*c+c);for(let l of[this.life,this.maxLife,this.base,this.grow,this.alpha])l[s]=l[r];s--}continue}let i=s*3,a=1-this.life[s]/this.maxLife[s];this.vel[i+1]+=t*e;let o=Math.exp(-1.5*e);this.vel[i]*=o,this.vel[i+2]*=o,this.vel[i+1]*=o,this.pos[i]+=this.vel[i]*e,this.pos[i+1]+=this.vel[i+1]*e,this.pos[i+2]+=this.vel[i+2]*e,this.size[s]=this.base[s]*(1+this.grow[s]*a);let n=this.alpha[s]*(a<.1?a/.1:1-(a-.1)/.9);this.col.set([this.rgb[i],this.rgb[i+1],this.rgb[i+2],n],s*4)}this.geo.setDrawRange(0,this.n);for(let s of["position","aCol","aSize"])this.geo.attributes[s].needsUpdate=!0}},dt=class{constructor(e,t,s,i,a=.9){this.max=t,this.i=0;let o=new C.MeshStandardMaterial({map:s,color:i,transparent:!0,opacity:a,depthWrite:!1,polygonOffset:!0,polygonOffsetFactor:-4,roughness:.9});this.mesh=new C.InstancedMesh(new C.PlaneGeometry(1,1),o,t),this.mesh.count=0,this.mesh.frustumCulled=!1,this.mesh.receiveShadow=!0,e.add(this.mesh),this.m=new C.Matrix4,this.q=new C.Quaternion,this.v=new C.Vector3,this.s=new C.Vector3}add(e,t,s){this.q.setFromUnitVectors(new C.Vector3(0,0,1),this.v.set(t[0],t[1],t[2]).normalize()),this.q.multiply(new C.Quaternion().setFromAxisAngle(new C.Vector3(0,0,1),Math.random()*6.28)),this.m.compose(new C.Vector3(e[0]+t[0]*.015,e[1]+t[1]*.015,e[2]+t[2]*.015),this.q,this.s.set(s,s,s)),this.mesh.setMatrixAt(this.i%this.max,this.m),this.i++,this.mesh.count=Math.min(this.i,this.max),this.mesh.instanceMatrix.needsUpdate=!0}},Ls=class{constructor(e,t=160){let s=ce(64,64,(a,o,n)=>{let r=a.createRadialGradient(o/2,n/2,0,o/2,n/2,o/2);r.addColorStop(0,"rgba(0,0,0,0.85)"),r.addColorStop(.55,"rgba(0,0,0,0.45)"),r.addColorStop(1,"rgba(0,0,0,0)"),a.fillStyle=r,a.fillRect(0,0,o,n)});s.repeat.set(1,1);let i=new C.MeshBasicMaterial({map:s,color:0,transparent:!0,depthWrite:!1,polygonOffset:!0,polygonOffsetFactor:-3,polygonOffsetUnits:-3});i.toneMapped=!1,this.mesh=new C.InstancedMesh(new C.PlaneGeometry(1,1).rotateX(-Math.PI/2),i,t),this.mesh.frustumCulled=!1,this.mesh.instanceMatrix.setUsage(C.DynamicDrawUsage),this.mesh.count=0,this.mesh.renderOrder=1,e.add(this.mesh),this.n=0,this._m=new C.Matrix4,this._q=new C.Quaternion,this._p=new C.Vector3,this._s=new C.Vector3,this._e=new C.Euler}begin(){this.n=0}add(e,t,s,i,a,o){this.n>=this.mesh.instanceMatrix.count||(this._q.setFromEuler(this._e.set(0,-o,0)),this.mesh.setMatrixAt(this.n++,this._m.compose(this._p.set(e,t+.03,s),this._q,this._s.set(i,1,a))))}end(){let e=this.mesh;e.count=this.n,e.instanceMatrix.clearUpdateRanges(),e.instanceMatrix.addUpdateRange(0,this.n*16),e.instanceMatrix.needsUpdate=!0}},Ut=class{constructor(e,t){this.g=e,this.three=e.three.scene,this.smoke=new It(this.three,1400,!1),this.fire=new It(this.three,900,!0);let s=ce(64,64,(a,o,n)=>{let r=a.createRadialGradient(o/2,n/2,1,o/2,n/2,o/2);r.addColorStop(0,"rgba(10,10,10,1)"),r.addColorStop(.25,"rgba(20,18,16,0.95)"),r.addColorStop(.5,"rgba(60,55,50,0.4)"),r.addColorStop(1,"rgba(0,0,0,0)"),a.fillStyle=r,a.fillRect(0,0,o,n)});this.holes=new dt(this.three,300,s,16777215),this.scorch=new dt(this.three,40,s,2236962,.85),this.blood=new dt(this.three,80,Es(),4850435,.8),this.lights=[];for(let a=0;a<4;a++){let o=new C.PointLight(16755285,0,18,1.6);o.userData.life=0,o.userData.max=1,o.userData.peak=0,this.three.add(o),this.lights.push(o)}let i=new C.MeshBasicMaterial({map:this.starTexture(),color:new C.Color(3,2.2,1.2),transparent:!0,blending:C.AdditiveBlending,depthWrite:!1,toneMapped:!1,side:C.DoubleSide});this.flashes=[];for(let a=0;a<6;a++){let o=new C.Mesh(new C.PlaneGeometry(.5,.5),i);o.visible=!1,o.userData.t=0,this.three.add(o),this.flashes.push(o)}this.burning=[],this.cam=e.three.camera,this.contact=new Ls(this.three)}setQuality(e){let t=[1,1,3,4][e];this.lights.forEach((s,i)=>s.visible=i<t)}starTexture(){return ce(64,64,(e,t,s)=>{e.translate(t/2,s/2);let i=e.createRadialGradient(0,0,0,0,0,t/2);i.addColorStop(0,"rgba(255,255,230,1)"),i.addColorStop(.3,"rgba(255,200,90,0.8)"),i.addColorStop(1,"rgba(255,120,20,0)"),e.fillStyle=i;for(let a=0;a<5;a++)e.rotate(Math.PI*2/5),e.beginPath(),e.moveTo(0,-4),e.lineTo(t/2,0),e.lineTo(0,4),e.fill();e.beginPath(),e.arc(0,0,10,0,Math.PI*2),e.fill()})}light(e,t,s,i,a=18){let o=this.lights.reduce((n,r)=>n.userData.life<r.userData.life?n:r);o.position.set(e[0],e[1],e[2]),o.color.set(t),o.distance=a,o.userData.life=o.userData.max=i,o.userData.peak=s,o.intensity=s}muzzle(e,t,s=!1){let i=this.flashes.find(a=>!a.visible)??this.flashes[0];i.visible=!0,i.userData.t=.05,i.position.copy(e),i.lookAt(this.cam.position),i.scale.setScalar(s?1.8:1+Math.random()*.4),i.rotation.z=Math.random()*6.28,this.light([e.x,e.y,e.z],16756832,s?40:14,.06,10)}impact(e,t,s="wall"){let i=this.g.current;if(s==="flesh"){i.burst(e,{count:10,color:["#8a0b0b","#5a0505"],speed:3,life:.35,size:.12,gravity:9,up:.6});return}i.burst(e,{count:7,color:["#ffd27a","#ffffff"],speed:7,life:.18,size:.07,gravity:12,up:.8}),this.smoke.add(e,[t[0]*.8,t[1]*.8+.3,t[2]*.8],.6,.35,2.5,[.55,.52,.48],.45),s==="wall"&&this.holes.add(e,t,.16)}bloodPool(e){this.blood.add([e[0],.02,e[2]],[0,1,0],.8+Math.random()*.6)}explosion(e,t=1){let s=this.g.current;this.light(e,16748608,260*t,.5,30*t);for(let i=0;i<28*t;i++){let a=Math.random()*6.28,o=Math.random();this.fire.add(e,[Math.cos(a)*7*o*t,2+Math.random()*6*t,Math.sin(a)*7*o*t],.45+Math.random()*.4,1.6*t,2.2,[1,.45+Math.random()*.25,.12],.95)}for(let i=0;i<26*t;i++){let a=Math.random()*6.28,o=Math.random();this.smoke.add([e[0],e[1]+.5,e[2]],[Math.cos(a)*4*o*t,1.5+Math.random()*3,Math.sin(a)*4*o*t],2.5+Math.random()*2.5,2.4*t,3,[.07,.065,.06],.85)}s.burst(e,{count:60*t,color:["#ffd27a","#ff7a2a","#ffffff"],speed:22*t,life:.9,size:.12,gravity:14,up:1.2}),s.ring([e[0],e[1],e[2]],{color:"#ffb36b",radius:9*t,life:.45}),this.scorch.add([e[0],.02,e[2]],[0,1,0],4*t)}burn(e,t){this.burning.push({e,until:t})}update(e,t){this.smoke.update(e,1.1),this.fire.update(e,3.5);for(let s of this.lights)s.userData.life>0?(s.userData.life-=e,s.intensity=s.userData.peak*Math.max(0,s.userData.life/s.userData.max)):s.intensity=0;for(let s of this.flashes)s.visible&&(s.userData.t-=e,s.userData.t<=0&&(s.visible=!1));this.burning=this.burning.filter(s=>s.until>t);for(let s of this.burning)if(Math.random()<e*30){let i=s.e,a=[i.x+(Math.random()-.5)*2,i.y+.6,i.z+(Math.random()-.5)*2];this.fire.add(a,[0,1.5,0],.5+Math.random()*.4,.8,1.2,[1,.5,.15],.8),Math.random()<.5&&this.smoke.add([a[0],a[1]+1,a[2]],[.4,2,.2],3,1.2,3.5,[.1,.1,.1],.6)}}};import{sound as Do,stream as Po}from"kimi/game";var Gt=class{constructor(){this.ctx=null,this.volume=.8,this.listener={x:0,y:0,z:0,yaw:0},this.engines=new Map}start(){if(this.ctx){this.ctx.state==="suspended"&&this.ctx.resume();return}let e=window.AudioContext||window.webkitAudioContext;if(!e)return;this.ctx=new e;let t=this.ctx;this.comp=t.createDynamicsCompressor(),this.comp.threshold.value=-16,this.comp.ratio.value=5,this.master=t.createGain(),this.master.connect(this.comp).connect(t.destination),Po.tap(this.comp);let s=t.sampleRate*2;this.noise=t.createBuffer(1,s,t.sampleRate);let i=this.noise.getChannelData(0);for(let l=0;l<s;l++)i[l]=Math.random()*2-1;this.brown=t.createBuffer(1,s,t.sampleRate);let a=this.brown.getChannelData(0),o=0;for(let l=0;l<s;l++)o=(o+.02*(Math.random()*2-1))/1.02,a[l]=o*3.5;let n=t.createBufferSource();n.buffer=this.brown,n.loop=!0;let r=t.createBiquadFilter();r.type="lowpass",r.frequency.value=380,this.humGain=t.createGain(),this.humGain.gain.value=.05,n.connect(r).connect(this.humGain).connect(this.master),n.start()}get ready(){return!!this.ctx&&this.ctx.state==="running"}setListener(e,t,s,i){Object.assign(this.listener,{x:e,y:t,z:s,yaw:i})}update(){this.ctx&&this.master.gain.setTargetAtTime(Do.muted?0:this.volume,this.ctx.currentTime,.05)}place(e,t=120){let s=this.ctx,i=s.createGain(),a=s.createStereoPanner();if(!e)i.gain.value=1,a.pan.value=0;else{let o=e[0]-this.listener.x,n=e[2]-this.listener.z,r=Math.hypot(o,n,(e[1]??0)-this.listener.y);i.gain.value=1/(1+(r/(t*.18))**1.6);let l=Math.atan2(n,o)-this.listener.yaw;a.pan.value=Math.max(-1,Math.min(1,Math.sin(l)*Math.min(1,r/4)))}return i.connect(a).connect(this.master),i}burst(e,t,s,i,a,o="lowpass",n=0,r=this.noise,l=.7){let c=this.ctx,u=c.currentTime+n,d=c.createBufferSource();d.buffer=r;let f=c.createBiquadFilter();f.type=o,f.Q.value=l,f.frequency.setValueAtTime(s,u),f.frequency.exponentialRampToValueAtTime(Math.max(30,i),u+t);let p=c.createGain();p.gain.setValueAtTime(a,u),p.gain.exponentialRampToValueAtTime(1e-4,u+t),d.connect(f).connect(p).connect(e),d.start(u,Math.random()*1.5),d.stop(u+t+.05)}tone(e,t,s,i,a,o="sine",n=0){let r=this.ctx,l=r.currentTime+n,c=r.createOscillator();c.type=o,c.frequency.setValueAtTime(t,l),c.frequency.exponentialRampToValueAtTime(Math.max(20,s),l+i);let u=r.createGain();u.gain.setValueAtTime(1e-4,l),u.gain.exponentialRampToValueAtTime(a,l+.005),u.gain.exponentialRampToValueAtTime(1e-4,l+i),c.connect(u).connect(e),c.start(l),c.stop(l+i+.05)}shot(e,t){if(!this.ready)return;let s=this.place(t,e==="sniper"?400:200),i={pistol:[.16,.5,2600],rifle:[.2,.55,2200],shotgun:[.38,.9,1500],sniper:[.55,1,1800],rocket:[.6,.6,900]}[e]??[.2,.5,2e3],[a,o,n]=i;this.burst(s,a*.35,n*2.2,n*.6,o,"bandpass",0,this.noise,.9),this.burst(s,a,n*.4,60,o*.9,"lowpass"),this.tone(s,e==="sniper"?90:130,40,a*.8,o*.7),e!=="rocket"&&t&&this.burst(s,a*2.5,900,200,o*.12,"lowpass",.08)}explosion(e,t=1){if(!this.ready)return;let s=this.place(e,400);this.burst(s,1.6*t,1800,40,1,"lowpass",0,this.brown),this.burst(s,.5,4e3,300,.6,"lowpass"),this.tone(s,70,25,1.4,.9)}impact(e,t="wall"){if(!this.ready)return;let s=this.place(e,60);t==="flesh"?this.burst(s,.08,900,200,.4,"lowpass"):t==="metal"?(this.tone(s,1800+Math.random()*900,900,.18,.15,"triangle"),this.burst(s,.05,6e3,2e3,.2,"highpass")):this.burst(s,.07,3e3,600,.3,"bandpass"),Math.random()<.15&&t!=="flesh"&&this.tone(s,2400,900,.25,.05,"sine",.02)}step(e,t){if(!this.ready)return;let s=this.place(e,25);this.burst(s,.06,t?1400:900,200,t?.16:.1,"lowpass")}click(){this.ready&&this.tone(this.place(null),2200,1800,.03,.08,"square")}reload(e){if(!this.ready)return;let t=this.place(null);this.tone(t,900,700,.05,.12,"square",.05),this.burst(t,.08,2500,900,.25,"bandpass",.25),this.tone(t,1300,1100,.04,.12,"square",e==="shotgun"?.4:.6)}pickup(){if(this.ready){let e=this.place(null);this.tone(e,880,880,.08,.12,"triangle"),this.tone(e,1320,1320,.12,.12,"triangle",.07)}}hit(){this.ready&&this.tone(this.place(null),1400,1200,.04,.12,"triangle")}thrown(e){this.ready&&this.burst(this.place(e,30),.15,600,2e3,.15,"bandpass")}engine(e,t,s,i,a=!0){if(!this.ready)return;let o=this.engines.get(e);if(!a){o&&(o.g.gain.setTargetAtTime(0,this.ctx.currentTime,.1),setTimeout(()=>{try{o.o.stop(),o.o2.stop(),o.n.stop()}catch{}},400),this.engines.delete(e));return}let n=this.ctx;if(!o){let v=n.createOscillator();v.type="sawtooth";let m=n.createOscillator();m.type="square";let x=n.createBufferSource();x.buffer=this.brown,x.loop=!0;let b=n.createBiquadFilter();b.type="lowpass",b.Q.value=2;let M=n.createGain();M.gain.value=0;let w=n.createGain();w.gain.value=.35;let E=n.createStereoPanner();v.connect(b),m.connect(w).connect(b),x.connect(b),b.connect(M).connect(E).connect(this.master),v.start(),m.start(),x.start(),o={o:v,o2:m,n:x,f:b,g:M,pan:E},this.engines.set(e,o)}let r=t==="bike",l=r?55:32,u=l+((r?210:120)-l)*i,d=n.currentTime;o.o.frequency.setTargetAtTime(u,d,.05),o.o2.frequency.setTargetAtTime(u*(r?2.01:.5),d,.05),o.f.frequency.setTargetAtTime(300+i*(r?2600:1400),d,.05);let f=s[0]-this.listener.x,p=s[2]-this.listener.z,g=Math.hypot(f,p);o.g.gain.setTargetAtTime((.05+i*.1)/(1+(g/18)**1.5),d,.05),o.pan.pan.setTargetAtTime(Math.max(-1,Math.min(1,Math.sin(Math.atan2(p,f)-this.listener.yaw)*Math.min(1,g/4))),d,.1)}stopEngines(){for(let e of[...this.engines.keys()])this.engine(e,"",[0,0,0],0,!1)}siren(e,t){if(!this.ready)return;let s=this.ctx;if(e&&!this.sir){let i=s.createOscillator();i.type="triangle";let a=s.createOscillator();a.frequency.value=.35;let o=s.createGain();o.gain.value=350,a.connect(o).connect(i.frequency),i.frequency.value=950;let n=s.createGain();n.gain.value=0,i.connect(n).connect(this.master),i.start(),a.start(),this.sir={o:i,lfo:a,g:n}}if(this.sir){let i=t?Math.hypot(t[0]-this.listener.x,t[2]-this.listener.z):999;if(this.sir.g.gain.setTargetAtTime(e?.07/(1+(i/40)**1.5):0,s.currentTime,.3),!e&&this.sir.g.gain.value<.001){try{this.sir.o.stop(),this.sir.lfo.stop()}catch{}this.sir=null}}}set heat(e){this.humGain&&(this.humGain.gain.value=.05+e*.01)}};import*as j from"three";var K={pistol:{id:"pistol",name:"Pistol",model:"pistol",slot:1,dmg:26,rpm:330,auto:!1,mag:12,reserve:72,spread:.014,aimSpread:.004,range:80,kick:.018,reload:1.15,headMul:2.2},rifle:{id:"rifle",name:"Nyundo AR",model:"rifle",slot:2,dmg:21,rpm:640,auto:!0,mag:30,reserve:210,spread:.022,aimSpread:.006,range:150,kick:.011,reload:1.9,headMul:2.2},shotgun:{id:"shotgun",name:"Pump shotgun",model:"shotgun",slot:3,dmg:14,pellets:9,rpm:72,auto:!1,mag:6,reserve:42,spread:.075,aimSpread:.055,range:38,kick:.06,reload:2.3,headMul:1.6},sniper:{id:"sniper",name:"Mbali sniper",model:"sniper",slot:4,dmg:115,rpm:42,auto:!1,mag:5,reserve:30,spread:.05,aimSpread:3e-4,range:600,kick:.07,reload:2.6,scope:7,headMul:3},rocket:{id:"rocket",name:"Rocket launcher",model:"rocket",slot:5,rpm:40,auto:!1,mag:1,reserve:6,projectile:"rocket",speed:58,splash:7.5,dmg:240,reload:2.6,kick:.05},grenade:{id:"grenade",name:"Grenades",model:"grenade",slot:6,rpm:70,auto:!1,mag:1,reserve:5,projectile:"grenade",splash:7.5,dmg:190,reload:.6}},Pe=["pistol","rifle","shotgun","sniper","rocket","grenade"],Nt=["wall","building","prop"],Ao=new j.Vector3,Bt=class{constructor(e){this.ctx=e,this.projectiles=[];let t=new j.MeshStandardMaterial({color:3816755,roughness:.5,metalness:.4}),s=new j.MeshBasicMaterial({color:new j.Color(4,2.2,.8),toneMapped:!1});this.makeRocket=()=>{let i=new j.Group,a=new j.Mesh(new j.CylinderGeometry(.06,.06,.7,8).rotateZ(Math.PI/2),t),o=new j.Mesh(new j.ConeGeometry(.06,.2,8).rotateZ(-Math.PI/2),t);o.position.x=.45;let n=new j.Mesh(new j.SphereGeometry(.09,8,6),s);return n.position.x=-.4,i.add(a,o,n),i},this.makeGrenade=()=>new j.Mesh(new j.SphereGeometry(.07,10,8),new j.MeshStandardMaterial({color:4016682,roughness:.6}))}clear(e,t,s){let i=this.ctx.g.current,a=[t[0]-e[0],t[1]-e[1],t[2]-e[2]],o=Math.hypot(...a);return!i.ray3(e,a,o,Nt,s)}fire(e,t,s,i,a,o={}){let{g:n,fx:r,audio:l,vehicles:c}=this.ctx,u=n.current,d=t.pellets??1,f=o.spread??t.spread,p=null;l.shot(t.id,[a.x,a.y,a.z]),r.muzzle(a,i,t.id==="shotgun"||t.id==="sniper"),this.ctx.noise([a.x,a.y,a.z],t.id==="sniper"?90:60,e);let g=[e,...o.ignore??[]];for(let v=0;v<d;v++){let m=Lo(i,f),x=[s.x,s.y,s.z],b=[m.x,m.y,m.z],M=u.ray3(x,b,t.range,[...Nt,"person"],g),w=c.ray(x,b,M?M.dist:t.range,o.ignoreVehicle);if(w&&(!M||w.dist<M.dist)&&(M=w),m.y<-1e-4){let S=-s.y/m.y;S<(M?M.dist:t.range)&&(M={ground:!0,dist:S,point:[s.x+m.x*S,.01,s.z+m.z*S],normal:[0,1,0]})}let E=M?M.point:[s.x+m.x*t.range,s.y+m.y*t.range,s.z+m.z*t.range];if((v===0||Math.random()<.3)&&(t.id!=="shotgun"||v<3)&&u.beam([a.x,a.y,a.z],E,{color:t.id==="sniper"?"#bfe3ff":"#ffcf7a",width:t.id==="sniper"?.03:.018,life:t.id==="sniper"?.25:.05}),M){if(M.vehicle)M.vehicle.damage(t.dmg*.5*(o.dmgScale??1),e),r.impact(M.point,M.normal,"metal"),l.impact(M.point,"metal");else if(M.entity?.has("person")){let S=M.part==="head";this.hurt(M.entity,t.dmg*(o.dmgScale??1)*(S?t.headMul??2:1),e,{head:S,dir:[m.x,m.y,m.z],weapon:t.id}),r.impact(M.point,M.normal,"flesh"),l.impact(M.point,"flesh")}else r.impact(M.point,M.normal,M.ground?"ground":"wall"),v<2&&l.impact(M.point,"wall");this.ctx.whiz?.(x,b,M.dist,e)}p||(p=M)}return p}hurt(e,t,s,i={}){if(!e.alive||e.invuln>0)return;let a=e.data;if(a.godMode)return;let o=t;if(a.armor>0){let n=Math.min(a.armor,o*.6);a.armor-=n,o-=n}if(a.lastHitBy=s,a.lastHitInfo=i,a.manualHp){e.hp-=o,a.onHurt?.(o,s,i),e.hp<=0&&a.onDeath?.(s,i);return}e.damage(o,s),e.flashT=0,a.onHurt?.(o,s,i),e.alive||this.ctx.onKill?.(e,s,i)}launch(e,t,s,i){let{g:a,audio:o}=this.ctx,n=a.current,r=t.projectile==="rocket",l=r?t.speed:17,c=[i.x*l,i.y*l+(r?0:4.5),i.z*l],u=r?this.makeRocket():this.makeGrenade(),d=n.add({at:[s.x,s.y,s.z],vel:c,radius:.1,mesh:u,tags:["projectile"],dies:r?6:10,face:"none"});return d.rot=Math.atan2(i.z,i.x),d.data={owner:e,def:t,fuse:r?99:2.4,rocket:r},r||o.thrown([s.x,s.y,s.z]),this.projectiles.push(d),d}update(e){let{g:t,fx:s,vehicles:i}=this.ctx,a=t.current;for(let o of this.projectiles){if(!o.alive)continue;let n=o.data;if(n.rocket){let r=[o.ox,o.oy,o.oz],l=[o.x-o.ox,o.y-o.oy,o.z-o.oz],c=Math.hypot(...l)||.001,u=a.ray3(r,l,c,[...Nt,"person"],[n.owner]),d=i.ray(r,l,u?u.dist:c,n.owner?.data?.vehicle);d&&(!u||d.dist<u.dist)&&(u=d);let f=this.ctx.world.groundAt(o.x,o.z,o.y+.5);o.y<=f+.05&&(u={point:[o.x,f+.05,o.z]}),Math.random()<.9&&s.smoke.add([o.x,o.y,o.z],[0,.2,0],1.2,.35,2.5,[.7,.68,.65],.4),u&&(o.die("hit"),this.explode(u.point,n.def,n.owner))}else{o.vy-=20*e;let r=this.ctx.world.groundAt(o.x,o.z,o.y);o.y<r+.07&&o.vy<0&&(o.y=r+.07,o.vy*=-.35,o.vx*=.6,o.vz*=.6);let l=[o.x-o.ox,o.y-o.oy,o.z-o.oz],c=Math.hypot(...l);if(c>.001){let u=a.ray3([o.ox,o.oy,o.oz],l,c+.08,Nt);if(u){let d=u.normal,f=o.vx*d[0]+o.vy*d[1]+o.vz*d[2];o.vx-=1.6*f*d[0],o.vy-=1.6*f*d[1],o.vz-=1.6*f*d[2],o.x=o.ox,o.y=o.oy,o.z=o.oz}}n.fuse-=e,n.fuse<=0&&(o.die("fuse"),this.explode([o.x,o.y+.2,o.z],n.def,n.owner))}}this.projectiles=this.projectiles.filter(o=>o.alive)}explode(e,t,s){let{g:i,fx:a,audio:o,vehicles:n}=this.ctx,r=i.current;a.explosion(e,t.id==="rocket"?1:.8),o.explosion(e,1),this.ctx.noise(e,140,s),this.ctx.shake?.(e,1.2);let l=t.splash;for(let c of r.within("person",[e[0],e[2]],l)){let u=Math.hypot(c.x-e[0],c.y-e[1],c.z-e[2]);if(u>l)continue;let d=1-u/l;this.clear(e,[c.x,c.y+.4,c.z],[c])&&(this.hurt(c,t.dmg*d*d+15*d,s,{blast:!0,dir:[c.x-e[0],.5,c.z-e[2]]}),c.data.knock=[(c.x-e[0])*d*4,5*d,(c.z-e[2])*d*4])}n.blast(e,l*1.3,t.dmg,s);for(let c of this.projectiles)c.alive&&Math.hypot(c.x-e[0],c.z-e[2])<3&&(c.data.fuse=Math.min(c.data.fuse,.05))}};function Lo(h,e){if(!e)return h.clone();let t=Math.random()*Math.PI*2,s=Math.sqrt(Math.random())*e,i=Math.abs(h.y)<.9?new j.Vector3(0,1,0):new j.Vector3(1,0,0),a=Ao.crossVectors(h,i).normalize(),o=new j.Vector3().crossVectors(h,a).normalize();return h.clone().addScaledVector(a,Math.cos(t)*s).addScaledVector(o,Math.sin(t)*s).normalize()}import*as P from"three";import*as A from"three";var ft=["hips","spine","chest","neck","head","shoulderL","upperArmL","foreArmL","handL","shoulderR","upperArmR","foreArmR","handR","thighL","shinL","footL","thighR","shinR","footR"],mt=Object.fromEntries(ft.map((h,e)=>[h,e])),Oe={hips:[0,.95,0],spine:[0,1.05,0],chest:[0,1.22,0],neck:[0,1.52,0],head:[0,1.62,0],shoulderL:[0,1.46,-.17],upperArmL:[0,1.46,-.23],foreArmL:[0,1.19,-.25],handL:[0,.94,-.26],shoulderR:[0,1.46,.17],upperArmR:[0,1.46,.23],foreArmR:[0,1.19,.25],handR:[0,.94,.26],thighL:[0,.93,-.1],shinL:[0,.5,-.1],footL:[0,.08,-.1],thighR:[0,.93,.1],shinR:[0,.5,.1],footR:[0,.08,.1]},Vt={spine:"hips",chest:"spine",neck:"chest",head:"neck",shoulderL:"chest",upperArmL:"shoulderL",foreArmL:"upperArmL",handL:"foreArmL",shoulderR:"chest",upperArmR:"shoulderR",foreArmR:"upperArmR",handR:"foreArmR",thighL:"hips",shinL:"thighL",footL:"shinL",thighR:"hips",shinR:"thighR",footR:"shinR"},ne={player:{skin:7029808,shirt:2846607,sleeve:"short",pants:2764602,shoes:1710618,hat:"cap",hatColor:2042422,vest:3951146},gang:{skin:5913128,shirt:1908002,sleeve:"long",pants:2829104,shoes:1118481,hat:"bandana",hatColor:11740702,vest:null},gangBoss:{skin:4861728,shirt:5902352,sleeve:"long",pants:1447446,shoes:855309,hat:"beret",hatColor:1118481,vest:2829099},police:{skin:7227955,shirt:2375790,sleeve:"short",pants:1450813,shoes:855309,hat:"police",hatColor:1450813,vest:3027512},civilian:{skin:8015928,shirt:12623968,sleeve:"short",pants:3820138,shoes:3811866,hat:null,hatColor:0,vest:null}},Fo=[4074014,5190436,7029808,8015928,9264963,11040086,13014137],Fs=[12597547,2719929,2600544,15965202,9323693,15528177,3426654,13849600,1482885,15259056,8359053,16740241],_o=[2899536,3426654,6111287,1779249,7171437,9141611];function Wt(h){return{skin:h.pick(Fo),shirt:h.pick(Fs),sleeve:h.chance(.6)?"short":"long",pants:h.pick(_o),shoes:h.pick([1710618,3811866,14606046]),hat:h.chance(.25)?h.pick(["cap","kofia"]):null,hatColor:h.pick(Fs),vest:null,dress:h.chance(.28)?h.pick(Fs):null}}function $t(h,e){let t=new A.Color(e),s=h.attributes.position.count,i=new Float32Array(s*3);for(let a=0;a<s;a++)i[a*3]=t.r,i[a*3+1]=t.g,i[a*3+2]=t.b;return h.setAttribute("color",new A.BufferAttribute(i,3)),h}function qt(h,e){let t=h.attributes.position.count,s=new Uint16Array(t*4),i=new Float32Array(t*4);for(let a=0;a<t;a++)s[a*4]=mt[e],i[a*4]=1;return h.setAttribute("skinIndex",new A.BufferAttribute(s,4)),h.setAttribute("skinWeight",new A.BufferAttribute(i,4)),h}var Yt=h=>(h.index&&(h=h.toNonIndexed()),h.deleteAttribute("uv"),h);function pt(h,e,t,s,i){let a=Math.hypot(e[0]-h[0],e[1]-h[1],e[2]-h[2]),o=new A.CapsuleGeometry(t,Math.max(.01,a-t),3,8),n=new A.Vector3(e[0]-h[0],e[1]-h[1],e[2]-h[2]).normalize();return o.applyQuaternion(new A.Quaternion().setFromUnitVectors(new A.Vector3(0,1,0),n)),o.translate((h[0]+e[0])/2,(h[1]+e[1])/2,(h[2]+e[2])/2),qt($t(Yt(o),s),i)}function ue(h,e,t,s,i,a,o,n,r=.04){let l=new be(h,e,t,2,Math.min(r,h/2,e/2,t/2));return l.translate(s,i,a),qt($t(Yt(l),o),n)}function Ve(h,e,t,s,i,a,o=1,n=1,r=1){let l=new A.SphereGeometry(h,14,10);return l.scale(o,n,r),l.translate(e,t,s),qt($t(Yt(l),i),a)}var _s=new Map;function Io(h){let e=JSON.stringify(h);if(_s.has(e))return _s.get(e);let t=Oe,s=[],i=h.sleeve==="long"?h.shirt:h.skin;for(let o of["L","R"])s.push(pt(t["thigh"+o],t["shin"+o],.078,h.dress??h.pants,"thigh"+o)),s.push(pt(t["shin"+o],t["foot"+o],.062,h.dress?h.skin:h.pants,"shin"+o)),s.push(ue(.25,.08,.11,t["foot"+o][0]+.06,.04,t["foot"+o][2],h.shoes,"foot"+o,.03)),s.push(pt(t["upperArm"+o],t["foreArm"+o],.058,h.shirt,"upperArm"+o)),s.push(pt(t["foreArm"+o],t["hand"+o],.05,i,"foreArm"+o)),s.push(ue(.08,.11,.06,0,t["hand"+o][1]-.05,t["hand"+o][2],h.skin,"hand"+o,.025));if(s.push(ue(.24,.22,.36,0,.97,0,h.dress??h.pants,"hips",.07)),s.push(ue(.24,.24,.38,0,1.17,0,h.shirt,"spine",.08)),s.push(ue(.26,.3,.44,0,1.38,0,h.shirt,"chest",.1)),h.dress&&s.push(ue(.34,.3,.42,0,.82,0,h.dress,"hips",.1)),h.vest&&s.push(ue(.3,.42,.42,0,1.31,0,h.vest,"chest",.06)),s.push(pt([0,1.52,0],[0,1.62,0],.055,h.skin,"neck")),s.push(Ve(.115,.01,1.73,0,h.skin,"head",1,1.15,.95)),s.push(ue(.04,.05,.04,.115,1.72,0,h.skin,"head",.015)),h.hat==="cap"||h.hat==="police")s.push(Ve(.122,0,1.79,0,h.hatColor,"head",1.05,.7,1)),s.push(ue(.12,.02,.2,.13,1.8,0,h.hatColor,"head",.01)),h.hat==="police"&&s.push(ue(.03,.05,.08,.1,1.84,0,13938487,"head",.01));else if(h.hat==="bandana")s.push(Ve(.121,0,1.78,0,h.hatColor,"head",1.04,.72,1));else if(h.hat==="beret")s.push(Ve(.13,-.02,1.83,.02,h.hatColor,"head",1.1,.45,1.05));else if(h.hat==="kofia"){let o=new A.CylinderGeometry(.115,.118,.1,14);o.translate(0,1.82,0),s.push(qt($t(Yt(o),h.hatColor),"head"))}else h.hat==="helmet"?s.push(Ve(.15,0,1.75,0,h.hatColor,"head",1.05,1,1)):s.push(Ve(.118,-.01,1.77,0,1380624,"head",1,.85,.96));let a=he(s);return a.computeBoundingSphere(),_s.set(e,a),a}var Uo=new A.MeshStandardMaterial({vertexColors:!0,roughness:.78,metalness:.02}),de=new A.MeshStandardMaterial({color:1842464,roughness:.35,metalness:.85}),Ot=new A.MeshStandardMaterial({color:2828838,roughness:.7,metalness:.1}),jt=new A.MeshStandardMaterial({color:5912608,roughness:.6}),Is=new A.MeshStandardMaterial({color:7037511,roughness:.6,metalness:.2}),Go=new A.MeshStandardMaterial({color:662058,roughness:.05,metalness:1,emissive:664640,emissiveIntensity:.4});function $(h,e,t,s,i,a=0){let o=new A.Mesh(h,e);return o.position.set(t,s,i),o.rotation.z=a,o.castShadow=!0,o}var ee=(h,e,t)=>new A.BoxGeometry(h,e,t),Ae=(h,e)=>{let t=new A.CylinderGeometry(h,h,e,10);return t.rotateZ(Math.PI/2),t},gt=1,Ri=new Map;function Us(h){let e=Ri.get(h);e||(e=No(h),Ri.set(h,e));let t=new A.Group;for(let[i,a]of e.parts){let o=new A.Mesh(i,a);o.castShadow=!0,o.layers.set(gt),t.add(o)}let s=new A.Object3D;return s.name="muzzle",s.position.copy(e.muzzle),t.add(s),t.userData.muzzle=s,t}function No(h){let e=new A.Group,t=new A.Object3D;t.name="muzzle",h==="pistol"?(e.add($(ee(.2,.05,.035),de,.06,.03,0),$(ee(.05,.11,.035),Ot,-.01,-.03,0,.25)),t.position.set(.17,.035,0)):h==="rifle"?(e.add($(ee(.42,.07,.05),de,.12,.02,0),$(Ae(.015,.3),de,.47,.035,0),$(ee(.22,.08,.045),jt,-.2,0,0),$(ee(.05,.16,.04),de,.12,-.08,0,-.35),$(ee(.05,.1,.04),Ot,-.02,-.06,0,.3),$(ee(.16,.05,.05),jt,.3,0,0)),t.position.set(.63,.035,0)):h==="shotgun"?(e.add($(Ae(.022,.6),de,.28,.035,0),$(Ae(.02,.45),de,.22,0,0),$(ee(.26,.08,.05),jt,-.2,0,0),$(ee(.14,.05,.05),jt,.2,-.01,0)),t.position.set(.59,.035,0)):h==="sniper"?(e.add($(ee(.4,.06,.05),Is,.05,0,0),$(Ae(.016,.55),de,.52,.02,0),$(ee(.3,.09,.045),Is,-.3,-.01,0),$(Ae(.032,.3),de,.08,.09,0),$(new A.CircleGeometry(.028,12).rotateY(Math.PI/2),Go,.235,.09,0),$(ee(.05,.13,.04),Ot,-.06,-.07,0,.3)),t.position.set(.8,.02,0)):h==="rocket"?(e.add($(Ae(.075,1),Is,.15,.06,0),$(Ae(.085,.12),de,.65,.06,0),$(ee(.05,.14,.04),Ot,.05,-.05,0,.2),$(ee(.12,.06,.05),de,.2,.15,0)),t.position.set(.72,.06,0)):h==="grenade"&&(e.add($(new A.SphereGeometry(.05,10,8),new A.MeshStandardMaterial({color:4016682,roughness:.6}),0,0,0)),t.position.set(.05,0,0));let s=new Map;for(let i of e.children){i.updateMatrix();let a=i.geometry.clone().applyMatrix4(i.matrix);s.has(i.material)||s.set(i.material,[]),s.get(i.material).push(a.index?a.toNonIndexed():a)}return{parts:[...s].map(([i,a])=>[he(a),i]),muzzle:t.position.clone()}}var ie=class{constructor(e){this.look=e,this.group=new A.Group;let t=ft.map(i=>{let a=new A.Bone;return a.name=i,a});for(let i of ft){let a=t[mt[i]],o=Oe[i],n=Vt[i]?Oe[Vt[i]]:[0,0,0];a.position.set(o[0]-n[0],o[1]-n[1],o[2]-n[2]),Vt[i]&&t[mt[Vt[i]]].add(a)}this.bones=Object.fromEntries(ft.map(i=>[i,t[mt[i]]]));let s=new A.SkinnedMesh(Io(e),Uo);s.add(t[mt.hips]),s.bind(new A.Skeleton(t)),s.castShadow=!0,s.receiveShadow=!0,s.frustumCulled=!1,s.position.y=-.9,this.mesh=s,this.body=new A.Group,this.body.add(s),this.group.add(this.body),s.layers.set(gt),this.phase=Math.random()*10,this.weapon=null,this.weaponKind=null,this.recoil=0,this.flinch=0,this.dead=0,this.deadDir=1,this.crouch=0,this.aimBlend=0}setWeapon(e){this.weaponKind!==e&&(this.weapon&&this.weapon.removeFromParent(),this.weaponKind=e,this.weapon=e?Us(e):null,this.weapon&&(this.weapon.rotation.set(0,0,-Math.PI/2),this.weapon.position.set(0,-.09,.02),this.bones.handR.add(this.weapon)))}muzzleWorld(e=new A.Vector3){return this.weapon?(this.group.updateWorldMatrix(!0,!0),this.weapon.userData.muzzle.getWorldPosition(e)):this.bones.handR.getWorldPosition(e)}animate(e,t){let s=this.bones,i=(w,E,S)=>w+(E-w)*Math.min(1,S);this.aimBlend=i(this.aimBlend,t.aim?1:0,e*12),this.crouch=i(this.crouch,t.crouch?1:0,e*10),this.recoil=Math.max(0,this.recoil-e*9),this.flinch=Math.max(0,this.flinch-e*4);for(let w of ft)s[w].rotation.set(0,0,0);if(s.hips.position.set(0,Oe.hips[1],0),t.dead){this.dead=Math.min(1,this.dead+e*2.4);let w=1-Math.pow(1-this.dead,3);this.body.rotation.z=-this.deadDir*w*1.5,this.body.position.y=-w*.75,s.thighL.rotation.z=.3*w,s.thighR.rotation.z=-.2*w,s.upperArmL.rotation.x=-1.2*w,s.upperArmR.rotation.x=1.2*w;return}if(this.dead=0,this.body.rotation.set(0,0,0),this.body.position.set(0,0,0),t.ride){s.hips.position.y=Oe.hips[1]-(t.ride==="bike"?.05:.38),s.thighL.rotation.z=s.thighR.rotation.z=1.45,s.shinL.rotation.z=s.shinR.rotation.z=t.ride==="bike"?-1.75:-1.45;let w=t.ride==="bike"?.35:.1;s.spine.rotation.z=-w,s.upperArmL.rotation.z=s.upperArmR.rotation.z=1+w,s.foreArmL.rotation.z=s.foreArmR.rotation.z=.4,s.upperArmL.rotation.x=.15,s.upperArmR.rotation.x=-.15,t.aim&&(s.upperArmR.rotation.z=1.5,s.foreArmR.rotation.z=0,s.chest.rotation.z=t.pitch*.6);return}let a=t.speed,o=t.sprint?2.1:1.45;this.phase+=a/o*Math.PI*e;let n=this.phase,r=Math.min(1,a/2.2)*(t.sprint?.95:.62),l=t.fwd<-.3?-1:1,c=Math.abs(t.side)>.5&&Math.abs(t.fwd)<.5,u=Math.sin(n)*r*l;c?(s.thighL.rotation.x=Math.sin(n)*r*.6*Math.sign(t.side),s.thighR.rotation.x=-Math.sin(n)*r*.6*Math.sign(t.side)):(s.thighL.rotation.z=u,s.thighR.rotation.z=-u),s.shinL.rotation.z=-Math.max(0,-Math.cos(n))*r*1.3,s.shinR.rotation.z=-Math.max(0,Math.cos(n))*r*1.3,s.footL.rotation.z=-u*.3,s.footR.rotation.z=u*.3;let d=Math.abs(Math.cos(n))*r*.06;s.hips.position.y=Oe.hips[1]-d-this.crouch*.32,s.hips.rotation.y=u*.15,s.spine.rotation.z=-(t.sprint?.22:.06)*Math.min(1,a/3)+this.crouch*.3,this.crouch>.01&&(s.thighL.rotation.z+=this.crouch*.95,s.thighR.rotation.z+=this.crouch*.75,s.shinL.rotation.z-=this.crouch*1.5,s.shinR.rotation.z-=this.crouch*1.25,s.footL.rotation.z+=this.crouch*.5,s.footR.rotation.z+=this.crouch*.5);let f={z:-u*.8,x:.12},p={z:u*.8,x:-.12},g=t.pitch??0,v=this.weaponKind&&this.weaponKind!=="pistol"&&this.weaponKind!=="grenade",m=this.weaponKind?Math.max(this.aimBlend,v?.35:0):0,x=this.recoil*(v?.12:.3),b={z:1.5+g*.8+x,x:0,y:.12,fz:0},M=v?{z:1.3+g*.8,x:0,y:-.6,fz:.25}:{z:1.45+g*.8,x:0,y:-.45,fz:.1};s.upperArmR.rotation.z=i(p.z,b.z,m),s.upperArmR.rotation.x=i(p.x,b.x,m),s.upperArmR.rotation.y=i(0,b.y,m),s.foreArmR.rotation.z=i(.15,b.fz,m),s.upperArmL.rotation.z=i(f.z,M.z,m),s.upperArmL.rotation.x=i(f.x,M.x,m),s.upperArmL.rotation.y=i(0,M.y,m),s.foreArmL.rotation.z=i(.15,M.fz,m),s.chest.rotation.z=g*.35*m+this.recoil*.05-this.flinch*.25,s.chest.rotation.x=this.flinch*.2*Math.sin(this.phase*3),s.head.rotation.z=g*.25}};var zi={sedan:{len:4.4,wid:1.9,hgt:1.5,accel:14,top:47,grip:7.5,turn:2,hp:220,brake:30,seatY:.62,seatX:-.25},suv:{len:4.8,wid:2.05,hgt:1.95,accel:12,top:43,grip:7,turn:1.8,hp:300,brake:28,seatY:.85,seatX:-.3},police:{len:4.8,wid:2.05,hgt:1.95,accel:13.5,top:48,grip:7.6,turn:1.9,hp:320,brake:30,seatY:.85,seatX:-.3},armored:{len:5,wid:2.2,hgt:2.1,accel:10,top:40,grip:7,turn:1.6,hp:650,brake:26,seatY:.9,seatX:-.3},van:{len:5.6,wid:2.1,hgt:2.45,accel:10,top:38,grip:6.2,turn:1.55,hp:340,brake:24,seatY:.95,seatX:1.6},bike:{len:2,wid:.7,hgt:1.15,accel:17,top:52,grip:9,turn:2.7,hp:110,brake:34,seatY:.62,seatX:-.15,bike:!0}},Bo=[12000284,870305,1793568,16361509,15658734,2171169,6953882,33679,12531212,10395294,4073251,1713022],Vo=new P.CylinderGeometry(1,1,1,18).rotateX(Math.PI/2),Oo=new P.CylinderGeometry(1,1,1,10).rotateX(Math.PI/2),xt=new P.MeshPhysicalMaterial({color:791576,roughness:.04,metalness:.3,envMapIntensity:2,clearcoat:1}),je=new P.MeshStandardMaterial({color:16777215,emissive:16773840,emissiveIntensity:.2,roughness:.1}),vt=new P.MeshStandardMaterial({color:5570560,emissive:16715792,emissiveIntensity:.4,roughness:.2}),Le=new P.MeshStandardMaterial({color:1381914,roughness:.55,metalness:.3}),ki=new P.MeshStandardMaterial({color:1118481,roughness:1}),Hi=new P.MeshStandardMaterial({color:4194304,emissive:16711712,emissiveIntensity:0}),Ci=new P.MeshStandardMaterial({color:64,emissive:2113791,emissiveIntensity:0}),Kt={head:.2,tail:.4};var Di=!0;function Pi(h){Di=h>=2}function jo(h){return Di?new P.MeshPhysicalMaterial({color:h,roughness:.32,metalness:.55,clearcoat:1,clearcoatRoughness:.08,envMapIntensity:1.3}):new P.MeshStandardMaterial({color:h,roughness:.28,metalness:.6,envMapIntensity:1.5})}function Wo(){let h=new P.MeshStandardMaterial({vertexColors:!0,roughness:.5,metalness:.35}),e={uGlow:{value:[new P.Color,new P.Color,new P.Color,new P.Color]}};return h.userData.glow=e.uGlow.value,h.onBeforeCompile=t=>{t.uniforms.uGlow=e.uGlow,t.vertexShader=t.vertexShader.replace("#include <common>",`#include <common>
attribute float aGlow;
varying float vGlow;`).replace("#include <begin_vertex>",`#include <begin_vertex>
vGlow = aGlow;`),t.fragmentShader=t.fragmentShader.replace("#include <common>",`#include <common>
varying float vGlow;
uniform vec3 uGlow[4];`).replace("#include <emissivemap_fragment>",`#include <emissivemap_fragment>
        if (vGlow > 0.5) {
          vec3 gc = vGlow < 1.5 ? uGlow[0] : vGlow < 2.5 ? uGlow[1] : vGlow < 3.5 ? uGlow[2] : uGlow[3];
          totalEmissiveRadiance += gc;
        }`)},h.customProgramCacheKey=()=>"veh-detail",h}function V(h,e,t,s,i,a,o,n){let r=Math.max(h,e,t),l=r>1.5?3:r>.5?2:1,c=new P.Mesh(new be(h,e,t,l,Math.min(s,h/2-.01,e/2-.01,t/2-.01)),i);return c.position.set(a,o,n),c.castShadow=!0,c.receiveShadow=!0,c}function Gs(h,e,t,s,i){let a=new P.Group,o=new P.Group;return a.add(o),a.position.set(t,h,s),{g:a,spin:o,front:i,r:h,tire:new P.Matrix4().makeScale(h,h,e),rim:new P.Matrix4().makeScale(h*.6,h*.6,e*1.04)}}function $o(h,e){let t={paint:[],glass:[],detail:[]},s=new Map,i=new P.Color;for(let n of[...h.children]){if(!n.isMesh)continue;n.updateMatrix();let r=n.geometry.clone().applyMatrix4(n.matrix);if(n.material.map){s.has(n.material)||s.set(n.material,[]),s.get(n.material).push(r.index?r.toNonIndexed():r),h.remove(n),n.geometry.dispose();continue}let l=n.material===e?"paint":n.material===xt?"glass":"detail";if(l==="detail"){let c=r.attributes.position.count,u=new Float32Array(c*3),d=new Float32Array(c);i.copy(n.material.color),n.material.map&&i.setRGB(.9,.9,.9);let f=n.material===je?1:n.material===vt?2:n.material===Hi?3:n.material===Ci?4:0;for(let p=0;p<c;p++)u[p*3]=i.r,u[p*3+1]=i.g,u[p*3+2]=i.b,d[p]=f;r.setAttribute("color",new P.BufferAttribute(u,3)),r.setAttribute("aGlow",new P.BufferAttribute(d,1))}t[l].push(r.index?r.toNonIndexed():r),h.remove(n),n.geometry.dispose()}let a=Wo(),o={};for(let[n,r]of Object.entries(t)){if(!r.length)continue;let l=new P.Mesh(he(r),n==="paint"?e:n==="glass"?xt:a);l.castShadow=n!=="glass",l.receiveShadow=!0,h.add(l),o[n]=l}o.own=[];for(let[n,r]of s){let l=new P.Mesh(he(r),n);l.castShadow=l.receiveShadow=!0,h.add(l),o.own.push(l)}return{...o,det:a}}function qo(h,e,t){let s=zi[h],i=new P.Group,a=new P.Group;i.add(a);let o=[],n=(...u)=>a.add(...u),r=e,l=null;if(h==="bike"){n(V(.62,.26,.3,.1,r,.15,.82,0)),n(V(.8,.12,.3,.05,Le,-.35,.86,0)),n(V(.5,.35,.28,.06,I.darkMetal(),.05,.5,0)),n(V(.45,.06,.4,.03,r,-.75,.88,0));let u=new P.Mesh(new P.CylinderGeometry(.03,.03,.75,6),I.metal());u.position.set(.72,.68,0),u.rotation.z=-.35,n(u);let d=new P.Mesh(new P.CylinderGeometry(.025,.025,.7,6).rotateX(Math.PI/2),Le);d.position.set(.6,1.08,0),n(d);let f=new P.Mesh(new P.SphereGeometry(.09,10,8),je);f.position.set(.82,.95,0),n(f);let p=new P.Mesh(new P.CylinderGeometry(.04,.05,.7,8).rotateZ(Math.PI/2),I.metal());p.position.set(-.4,.38,.17),n(p);for(let[g,v]of[[.8,!0],[-.72,!1]]){let m=Gs(.33,.1,g,0,v);n(m.g),o.push(m)}}else if(h==="van"){let u=new P.MeshPhysicalMaterial({map:di(t),roughness:.35,metalness:.3,clearcoat:1,envMapIntensity:1.2});n(V(5.6,1.75,2.1,.25,u,0,1.3,0)),n(V(4.4,.55,2.14,.12,xt,-.5,1.75,0)),n(V(.12,.8,1.9,.05,xt,2.78,1.65,0)),n(V(3.6,.12,1.6,.04,I.darkMetal(),-.4,2.25,0)),n(V(.2,.3,2,.08,Le,2.82,.6,0),V(.2,.3,2,.08,Le,-2.82,.6,0)),n(V(.06,.15,.4,.03,je,2.85,.95,.72),V(.06,.15,.4,.03,je,2.85,.95,-.72)),n(V(.06,.25,.25,.03,vt,-2.83,1,.85),V(.06,.25,.25,.03,vt,-2.83,1,-.85));for(let[d,f,p]of[[1.85,.95,!0],[1.85,-.95,!0],[-1.85,.95,!1],[-1.85,-.95,!1]]){let g=Gs(.4,.28,d,f,p);n(g.g),o.push(g)}}else{let u=h!=="sedan",d=s.len,f=s.wid,p=u?.9:.62,g=u?.88:.7;n(V(d,p,f,.2,r,0,g,0));let v=u?d*.62:d*.5,m=u?-.35:-.25,x=u?.66:.55,b=g+p/2+x/2-.04;if(n(V(v,x,f*.9,.18,xt,m,b,0)),n(V(v*.92,.09,f*.88,.04,r,m-.05,b+x/2,0)),n(V(.2,.28,f*.96,.08,Le,d/2,g-.2,0),V(.2,.28,f*.96,.08,Le,-d/2,g-.2,0)),n(V(.08,.13,.42,.04,je,d/2+.01,g+.12,f*.32),V(.08,.13,.42,.04,je,d/2+.01,g+.12,-f*.32)),n(V(.08,.14,.36,.04,vt,-d/2-.01,g+.14,f*.34),V(.08,.14,.36,.04,vt,-d/2-.01,g+.14,-f*.34)),n(V(.05,.22,f*.45,.03,Le,d/2+.02,g-.02,0)),h==="police"){let S=V(d*.7,.18,f+.02,.05,new P.MeshStandardMaterial({color:1720224,roughness:.4}),0,g+.05,0);n(S),l=[V(.3,.12,.55,.04,Hi,m,b+x/2+.1,.32),V(.3,.12,.55,.04,Ci,m,b+x/2+.1,-.32)],n(...l)}h==="armored"&&n(V(d*.5,.06,f+.06,.02,I.darkMetal(),.3,g+.3,0),V(.15,.5,f*.9,.05,I.darkMetal(),d/2+.12,g-.05,0));let M=u?.42:.34,w=d/2-(u?.95:.8),E=f/2-.12;for(let[S,y,R]of[[w,E,!0],[w,-E,!0],[-w,E,!1],[-w,-E,!1]]){let k=Gs(M,u?.3:.24,S,y,R);n(k.g),o.push(k)}}let c=$o(a,r);return i.traverse(u=>u.layers.set(gt)),{root:i,body:a,wheels:o,bar:!!l,merged:c}}var Yo=1,Ns=class{constructor(e,t,s,i,a,o={}){this.ctx=e,this.id=Yo++,this.type=t,this.T=zi[t],this.paint=jo(o.paint??(t==="police"?15921906:t==="armored"?1316378:e.g.pick(Bo)));let n=qo(t,this.paint,o.livery??Math.floor(Math.random()*6));this.mesh=n;let r=this.T,l=e.world.groundAt(s,i,0);this.e=e.g.current.add({at:[s,l+r.hgt/2,i],capsule:[r.wid*.55,r.hgt],radius:r.bike?.55:r.wid*.6,mesh:n.root,cull:190,tags:["vehicle"],solid:["vehicle","person"],mass:r.bike?3:14,face:"none",hp:r.hp,rot:a}),n.root.children[0].position.y=-r.hgt/2,this.e.data.vehicleObj=this,this.e.rot=this.e.orot=a,this.vy=0,this.speed=0,this.steerVis=0,this.driver=null,this.wrecked=!1,this.pitch=0,this.roll=0,this.air=0,this.ai=null,this.lastHit=0,this.e.on("hit","person",c=>this.runOver(c))}get x(){return this.e.x}get z(){return this.e.z}get groundY(){return this.e.y-this.T.hgt/2}get fwd(){return[Math.cos(this.e.rot),Math.sin(this.e.rot)]}seat(e){if(this.driver=e,e){let t=this.T;e.group.position.set(t.seatX,t.seatY+.9-.15,t.bike?0:-.38),e.group.rotation.set(0,0,0),this.mesh.body.add(e.group),e.animate(.016,{speed:0,ride:t.bike?"bike":"car"})}}unseat(){let e=this.driver;return e&&(e.group.removeFromParent(),this.driver=null),e}drive(e,t){let s=this.e,i=this.T,a=this.ctx.world;this.wrecked&&(t={throttle:0,steer:0,brake:!0}),this.lastThrottle=t.throttle;let[o,n]=this.fwd,r=-n,l=o,c=s.vx*o+s.vz*n,u=s.vx*r+s.vz*l;if(this.air<=0){let w=t.throttle;w>0?c+=i.accel*w*e*Math.max(0,1-c/i.top)*(c<0?2:1):w<0?c>.6?c-=i.brake*-w*e:c=Math.max(-12,c+i.accel*.6*w*e):c-=Math.sign(c)*Math.min(Math.abs(c),2.2*e),c*=Math.exp(-.06*e);let E=t.brake?i.grip*.12:i.grip;u*=Math.exp(-E*e),t.brake&&(c-=Math.sign(c)*Math.min(Math.abs(c),9*e));let S=Math.min(1,Math.abs(c)/7)*Math.sign(c),y=t.steer*i.turn*S*(t.brake?1.45:1)*(1-.4*Math.min(1,Math.abs(c)/i.top));s.rot+=y*e,u+=-y*c*.04*e*(t.brake?6:1)}let[f,p]=this.fwd;s.vx=f*c+-p*u,s.vz=p*c+f*u,this.speed=c,this.steerVis+=(t.steer-this.steerVis)*Math.min(1,e*8);let g=a.groundAt(s.x,s.z,this.groundY+.5,.9),v=this.groundY;if(v>g+.06||this.vy>.5)this.vy-=22*e,s.y+=this.vy*e,this.air=.2,this.groundY<=g&&(s.y=g+i.hgt/2,this.vy<-9&&(this.damage(-this.vy*2.5,null),this.ctx.fx.impact([s.x,g+.1,s.z],[0,1,0],"ground"),this.ctx.audio.impact([s.x,g,s.z],"metal"),this.ctx.shake?.([s.x,g,s.z],.4)),this.vy=0);else{let w=(g-v)/Math.max(e,1e-4);s.y=g+i.hgt/2,this.vy=Math.max(0,Math.min(w,14)),this.air=Math.max(0,this.air-e)}let m=a.groundAt(s.x+f*i.len*.45,s.z+p*i.len*.45,this.groundY+.6,.9),x=a.groundAt(s.x-f*i.len*.45,s.z-p*i.len*.45,this.groundY+.6,.9),b=this.air>0?this.pitch:Math.atan2(m-x,i.len*.9);this.pitch+=(b-this.pitch)*Math.min(1,e*8);let M=i.bike?-t.steer*Math.min(1,Math.abs(c)/12)*.5:t.steer*Math.min(1,Math.abs(c)/20)*.06;this.roll+=(M-this.roll)*Math.min(1,e*6),this.mesh.body.rotation.set(this.roll,0,this.pitch,"YXZ");for(let w of this.mesh.wheels)w.spin.rotation.z-=c/w.r*e,w.front&&(w.g.rotation.y=-this.steerVis*.5);this.collideStatic(e)}collideStatic(e){let t=this.e,s=this.T,i=this.ctx.g.current,[a,o]=this.fwd,n=-o,r=a,l=s.len/2,c=s.wid/2,u=[[l,c],[l,-c],[-l,c],[-l,-c],[l,0],[-l,0],[0,c],[0,-c]],d=this.groundY+.25,f=this.groundY+s.hgt,p=0,g=0,v=0,m=[];for(let[E,S]of u){let y=t.x+a*E+n*S,R=t.z+o*E+r*S;m.length=0;for(let k of i.staticHash.query(y,R,.3,m))if(k.box){let z=k.box[1]/2;if(k.y+z<d||k.y-z>f)continue;let D=y-k.x,_=R-k.z,W=k.box[0]/2,oe=(k.box[2]??k.box[0])/2;if(Math.abs(D)<W&&Math.abs(_)<oe){let te=W-Math.abs(D),fe=oe-Math.abs(_);te<fe?p+=Math.sign(D)*te:g+=Math.sign(_)*fe,v++}}else if(k.opts.capsule){let z=k.radius+.05,D=y-k.x,_=R-k.z,W=Math.hypot(D,_);W<z&&k.y+k.opts.capsule[1]/2>d&&(p+=D/(W||1)*(z-W),g+=_/(W||1)*(z-W),v++)}}if(!v)return;let x=Math.hypot(p,g)||1,b=p/x,M=g/x;t.x+=p/Math.max(1,v*.5),t.z+=g/Math.max(1,v*.5);let w=t.vx*b+t.vz*M;if(w<0){t.vx-=1.3*w*b,t.vz-=1.3*w*M;let E=-w;E>6&&this.ctx.g.time-this.lastHit>.3&&(this.lastHit=this.ctx.g.time,this.damage(E*E*.35,null),this.ctx.audio.impact([t.x,t.y,t.z],"metal"),this.ctx.fx.impact([t.x+b*-1,t.y,t.z+M*-1],[b,0,M],"metal"),this.driver?.isPlayer&&(this.ctx.shake?.([t.x,t.y,t.z],Math.min(1,E/25)),this.ctx.g.input.vibrate(120,Math.min(1,E/20))))}}runOver(e){let t=Math.hypot(this.e.vx,this.e.vz);t<5||e.data.vehicle===this||(this.ctx.combat.hurt(e,t*7,this.driver?.entity??null,{runOver:!0}),e.data.knock=[this.e.vx*.5,4,this.e.vz*.5],this.ctx.audio.impact([e.x,e.y,e.z],"flesh"),this.driver?.isPlayer&&this.ctx.noise([e.x,e.y,e.z],30,this.driver.entity))}damage(e,t){this.wrecked||e<=0||(this.e.hp-=e,this.e.data.lastHitBy=t,this.onDamage?.(e,t),this.e.hp<=this.T.hp*.3&&Math.random()<.3&&(this.smoking=!0),this.e.hp<=0&&this.explode(t))}explode(e){if(this.wrecked)return;this.wrecked=!0;let t=this.e,s=[t.x,t.y,t.z];this.ctx.fx.explosion(s,1.3),this.ctx.audio.explosion(s,1.3),this.ctx.fx.burn(t,this.ctx.g.time+14),this.ctx.noise(s,140,e),this.ctx.shake?.(s,1.4),this.vy=7,this.e.y+=.1;for(let i of["paint","glass","detail"])this.mesh.merged[i]&&(this.mesh.merged[i].material=ki);for(let i of this.mesh.merged.own)i.material=ki;this.ctx.combat.explode(s,{id:"car",splash:6,dmg:120},e),this.onWreck?.(e),this.ctx.onVehicleWrecked?.(this,e)}ray(e,t,s){if(!this.e.alive)return null;let i=this.e,a=this.T,o=Math.cos(-i.rot),n=Math.sin(-i.rot),r=e[0]-i.x,l=e[2]-i.z,c=e[1]-(this.groundY+a.hgt*.55),u=r*o-l*n,d=r*n+l*o,f=t[0]*o-t[2]*n,p=t[0]*n+t[2]*o,g=t[1],v=Math.hypot(f,g,p)||1,m=[f/v,g/v,p/v],x=[u,c,d],b=[a.len/2,a.hgt*.45,a.wid/2],M=0,w=s,E=-1,S=1;for(let z=0;z<3;z++){if(Math.abs(m[z])<1e-9){if(Math.abs(x[z])>b[z])return null;continue}let D=(-b[z]-x[z])/m[z],_=(b[z]-x[z])/m[z],W=-1;if(D>_&&([D,_]=[_,D],W=1),D>M&&(M=D,E=z,S=W*Math.sign(m[z])*-1*-1),w=Math.min(w,_),M>w)return null}let y=[0,0,0];E>=0&&(y[E]=-Math.sign(m[E]));let R=y[0]*Math.cos(i.rot)-y[2]*Math.sin(i.rot),k=y[0]*Math.sin(i.rot)+y[2]*Math.cos(i.rot);return{vehicle:this,dist:M,point:[e[0]+t[0]/v*M,e[1]+t[1]/v*M,e[2]+t[2]/v*M],normal:[R,y[1],k]}}lights(e,t){if(this.wrecked)return;let s=this.mesh.merged.det.userData.glow;s[0].setRGB(1,.95,.82).multiplyScalar(Kt.head);let i=this.driver&&this.speed>1&&this.lastThrottle<0;if(s[1].setRGB(1,.06,.06).multiplyScalar(Kt.tail*(i?2.5:1)),this.mesh.bar){let a=this.siren?1:0,o=Math.floor(t*6)%2;s[2].setRGB(1,0,.12).multiplyScalar(a*(o?6:.3)),s[3].setRGB(.12,.25,1).multiplyScalar(a*(o?.3:6))}}remove(){this.unseat(),this.e.die("removed")}},Xt=class{constructor(e){this.ctx=e,this.list=[],this.trafficTarget=18;let t=512;this.tires=new P.InstancedMesh(Vo,I.rubber(),t),this.rims=new P.InstancedMesh(Oo,I.metal(),t);for(let s of[this.tires,this.rims])s.instanceMatrix.setUsage(P.DynamicDrawUsage),s.frustumCulled=!1,s.count=0,s.receiveShadow=!0,s.layers.set(gt),e.g.three.scene.add(s);this.tires.castShadow=!0,this._m=new P.Matrix4}drawWheels(){let e=0,t=this.tires.instanceMatrix.count,s=this._m;for(let i of this.list){let a=i.mesh.root;if(!(!i.e.alive||!a.visible||!a.parent)){a.updateMatrixWorld(!0);for(let o of i.mesh.wheels){if(e>=t)break;this.tires.setMatrixAt(e,s.multiplyMatrices(o.spin.matrixWorld,o.tire)),this.rims.setMatrixAt(e,s.multiplyMatrices(o.spin.matrixWorld,o.rim)),e++}}}for(let i of[this.tires,this.rims])i.count=e,i.instanceMatrix.clearUpdateRanges(),i.instanceMatrix.addUpdateRange(0,e*16),i.instanceMatrix.needsUpdate=!0}spawn(e,t,s,i,a={}){let o=new Ns(this.ctx,e,t,s,i,a);return this.list.push(o),o}ray(e,t,s,i){let a=null;for(let o of this.list){if(o===i||!o.e.alive)continue;let n=o.x-e[0],r=o.z-e[2];if(n*n+r*r>(s+6)**2)continue;let l=o.ray(e,t,a?a.dist:s);l&&(!a||l.dist<a.dist)&&(a=l)}return a}blast(e,t,s,i){for(let a of this.list){let o=Math.hypot(a.x-e[0],a.z-e[2]);o<t&&!a.wrecked&&(a.damage(s*(1-o/t)*1.4,i),a.e.vx+=(a.x-e[0])/(o||1)*(1-o/t)*6,a.e.vz+=(a.z-e[2])/(o||1)*(1-o/t)*6,a.vy=Math.max(a.vy,(1-o/t)*5))}}nearest(e,t,s=()=>!0){let i=null,a=t;for(let o of this.list){if(!o.e.alive||!s(o))continue;let n=Math.hypot(o.x-e[0],o.z-e[1]);n<a&&(a=n,i=o)}return i}lanePoint(e,t,s){let i=N(e[0]),a=N(e[1]),o=N(t[0]),n=N(t[1]),r=o-i,l=n-a,c=Math.hypot(r,l)||1;return[i+r*s+-l/c*bs,a+l*s+r/c*bs]}nextNode(e,t){let s=[[1,0],[-1,0],[0,1],[0,-1]].map(([i,a])=>[t[0]+i,t[1]+a]).filter(([i,a])=>i>=0&&a>=0&&i<=G&&a<=G&&!(i===e[0]&&a===e[1]));return this.ctx.g.pick(s.length?s:[e])}spawnTraffic(e,t,s,i){let a=this.ctx.g;for(let o=0;o<20;o++){let n=[a.int(0,G),a.int(0,G)],r=this.nextNode([-9,-9],n),l=a.rand(.15,.85),[c,u]=this.lanePoint(n,r,l),d=Math.hypot(c-e[0],u-e[1]);if(d<t||d>s||i&&i(c,u)||this.nearest([c,u],9))continue;let f=a.pick(["sedan","sedan","sedan","suv","van","van","bike","bike"]),p=this.spawn(f,c,u,Math.atan2(N(r[1])-N(n[1]),N(r[0])-N(n[0])));p.ai={mode:"traffic",a:n,b:r,speed:f==="bike"?13:f==="van"?12:11};let g=new ie(Wt(a));return f==="bike"&&(g.look.hat="helmet"),p.seat(g),p.npcDriver=!0,p}return null}steerTo(e,t,s,i){let a=e.e,n=Math.atan2(s-a.z,t-a.x)-a.rot;n=Math.atan2(Math.sin(n),Math.cos(n));let r=Math.max(-1,Math.min(1,n*2.2)),l=i*(1-Math.min(.55,Math.abs(n)*.7)),[c,u]=e.fwd,d=99,f=this.ctx.g.current;for(let g of f.within("vehicle",[a.x+c*7,a.z+u*7],6)){if(g===a)continue;let v=g.x-a.x,m=g.z-a.z,x=v*c+m*u,b=Math.abs(-v*u+m*c);x>0&&b<2.2&&(d=Math.min(d,x))}for(let g of f.within("person",[a.x+c*6,a.z+u*6],5)){let v=g.x-a.x,m=g.z-a.z,x=v*c+m*u,b=Math.abs(-v*u+m*c);x>0&&b<1.8&&(d=Math.min(d,x))}let p=e.speed<l?1:.1;return d<12&&(p=d<6?-1:0),{throttle:p,steer:r,brake:!1,blocked:d<6}}update(e,t){let s=this.ctx.g.time,i=this.ctx.sky.night;Kt.head=.2+i*5,Kt.tail=.4+i*2.5;for(let a of this.list){if(!a.e.alive||(a.lights(i,s),a===t))continue;let o={throttle:0,steer:0,brake:!0};if(a.wrecked)o={throttle:0,steer:0,brake:!0};else if(a.ai&&a.driver){let n=a.ai;if(n.mode==="traffic"){let[r,l]=this.lanePoint(n.a,n.b,1),c=N(n.b[0]),u=N(n.b[1]);if(Math.hypot(a.x-c,a.z-u)<10){let d=this.nextNode(n.a,n.b);n.a=n.b,n.b=d}o=this.steerTo(a,r,l,n.speed),n.panic&&(o.throttle=1,n.speed=18),o.blocked?(n.stuck=(n.stuck??0)+e,n.stuck>5&&!n.panic&&(o={throttle:-1,steer:-o.steer,brake:!1}),n.stuck>7&&(n.stuck=0)):n.stuck=0}else if(n.mode==="chase"||n.mode==="route"){let r=n.mode==="chase"?n.target():n.route[n.i];if(r){let l=Math.hypot(r[0]-a.x,r[1]-a.z);n.mode==="route"&&l<12&&(n.i=(n.i+1)%n.route.length);let c=n.mode==="chase"?l<(n.stopAt??14)?0:n.speed??24:n.speed??15,u=this.roadGoal(a,r);o=this.steerTo(a,u[0],u[1],c),n.mode==="chase"&&l<(n.stopAt??14)&&(o.throttle=a.speed>1?-1:0,n.arrived=!0),o.blocked&&n.mode==="chase"&&(o.throttle=.4)}}}a.drive(e,o),a.smoking&&Math.random()<e*8&&this.ctx.fx.smoke.add([a.x,a.e.y+.4,a.z],[0,1.5,0],2,.6,2.5,[.2,.2,.2],.5)}this.list=this.list.filter(a=>a.e.alive)}roadGoal(e,t){let s=this.ctx.world;if(Math.hypot(t[0]-e.x,t[1]-e.z)<30||s.clearLine([e.x,e.z],t))return t;let i=Math.round((e.x+Q)/72),a=Math.round((e.z+Q)/72),o=[N(i),N(a)],n=1/0;for(let[r,l]of[[0,0],[1,0],[-1,0],[0,1],[0,-1]]){let c=Math.max(0,Math.min(G,i+r)),u=Math.max(0,Math.min(G,a+l)),d=[N(c),N(u)];if(Math.hypot(d[0]-e.x,d[1]-e.z)<9)continue;let f=Math.hypot(d[0]-t[0],d[1]-t[1])+Math.hypot(d[0]-e.x,d[1]-e.z)*.6;f<n&&s.clearLine([e.x,e.z],d)&&(n=f,o=d)}return o}};import*as Fe from"three";import{ai as Qt}from"kimi/game";var Ko={gang:["player","police"],police:["gang"],civ:[]},Xo=new Fe.Vector3,Ai=new Fe.Vector3,Re=class{constructor(e,t,s,i,a={}){this.ctx=e,this.role=t,this.team=t==="civ"?"civ":t;let o=a.look??(t==="civ"?Wt(e.g):t==="police"?ne.police:a.boss?ne.gangBoss:ne.gang);this.person=new ie(o),this.weapon=a.weapon?K[a.weapon]:null,this.person.setWeapon(this.weapon?.model??null);let n=e.world.groundAt(s,i,a.y??0)+.9;this.e=e.g.current.add({at:[s,n,i],radius:.38,capsule:[.38,1.8],height:.9,mesh:this.person.group,tags:["person","npc",this.team],solid:["wall","prop","vehicle","person"],hp:a.hp??(t==="civ"?40:a.boss?420:100),face:"none",speed:t==="civ"?1.4:3.2}),this.e.data.npc=this,this.e.data.team=this.team,this.e.data.armor=a.armor??(t==="police"?30:a.boss?150:0),this.e.data.onHurt=(r,l)=>this.onHurt(r,l),this.e.on("die",()=>this.onDie()),this.state=t==="civ"?"walk":a.state??"patrol",this.home=[s,i],this.post=a.post??null,this.target=null,this.lastSeen=null,this.seeT=0,this.thinkT=Math.random()*.3,this.decideT=0,this.path=null,this.goal=null,this.ammo=this.weapon?.mag??0,this.burst=0,this.fireT=0,this.crouch=!1,this.grenades=a.grenades??(t==="gang"&&Math.random()<.35?1:0),this.accuracy=a.accuracy??(t==="police"?.75:a.boss?.9:.6),this.loop=a.loop??null,this.loopI=0,this.pauseT=0,this.morale=1,this.mission=a.mission??null,this.alertAll=a.alert??!1,this.deadT=0,this.faceRot=a.rot??Math.random()*6.28,this.e.rot=this.e.orot=this.faceRot}get alive(){return this.e.alive}get p(){return[this.e.x,this.e.z]}eye(e=Xo){return e.set(this.e.x,this.e.y+.7,this.e.z)}onHurt(e,t){this.person.flinch=1,t&&t!==this.e&&this.team!=="civ"&&((!this.target||!this.target.alive)&&(this.target=t),this.lastSeen=[t.x,t.z],(this.state==="patrol"||this.state==="idle"||this.state==="investigate")&&(this.state="engage")),this.team==="civ"&&(this.state="flee",this.fleeFrom=t?[t.x,t.z]:this.p),this.morale-=e/200}onDie(){this.deadT=0,this.e.solid=!1,this.e.opts.solid=!1,this.e.untag("person"),this.ctx.onNpcDeath?.(this),this.e.data.knock&&(this.knock=this.e.data.knock),this.person.deadDir=Math.random()<.5?1:-1,this.ctx.fx.bloodPool([this.e.x,0,this.e.z])}hostileTo(e){let t=e.data.team;return this.team==="police"&&t==="player"?this.ctx.heat.stars>0:(Ko[this.team]??[]).includes(t)}sees(e,t=75){let s=e.x-this.e.x,i=e.z-this.e.z,a=Math.hypot(s,i);if(a>t)return!1;if(!(this.state==="engage"||this.state==="cover"||this.alertAll)&&a>6){let l=Math.atan2(i,s)-this.e.rot;if(Math.cos(l)<.25)return!1}let n=[this.e.x,this.e.y+.7,this.e.z],r=e.data.crouch?e.y+.1:e.y+.45;return this.ctx.combat.clear(n,[e.x,r,e.z],[this.e,e])?!0:this.ctx.combat.clear(n,[e.x,e.y+.75,e.z],[this.e,e])}pickTarget(){let e=this.ctx.g.current,t=null,s=1e9;for(let i of e.within("person",this.p,80)){if(i===this.e||!this.hostileTo(i)||i.data.hidden)continue;let a=Math.hypot(i.x-this.e.x,i.z-this.e.z)+(i.data.team==="player"?-8:0);a<s&&this.sees(i)&&(s=a,t=i)}return t}hear(e,t){if(this.alive){if(this.team==="civ"){this.state!=="flee"&&(this.state="flee",this.fleeFrom=[e[0],e[2]],this.e.speed=5.5,this.ctx.audio&&Math.random()<.3&&this.ctx.scream?.(this));return}t&&t!==this.e&&this.hostileTo(t)&&(this.state==="patrol"||this.state==="idle"||this.state==="walk")&&(this.state="investigate",this.goal=[e[0]+(Math.random()-.5)*6,e[2]+(Math.random()-.5)*6],this.path=null,this.investigateT=12)}}moveTo(e,t,s){let i=this.e,a=this.ctx.world;if(!e)return Qt.steerToward(i,[0,0],s,20),!0;if(Math.hypot(e[0]-i.x,e[1]-i.z)<.8)return Qt.steerToward(i,[0,0],s,20),this.path=null,!0;let n=e;if(!a.clearLine([i.x,i.z],e)&&((!this.path||this.pathGoal!==e||(this.repathT-=s)<0)&&(this.path=a.path([i.x,i.z],e,3e3),this.pathGoal=e,this.repathT=2.5),this.path?.length)){for(;this.path.length>1&&Math.hypot(this.path[0][0]-i.x,this.path[0][1]-i.z)<1.2;)this.path.shift();n=this.path[0]}let r=n[0]-i.x,l=n[1]-i.z,c=Math.hypot(r,l)||1,u=r/c*t,d=l/c*t,f=Qt.separate(i,this.ctx.g.current,"person",1.2,.8);return u+=f[0]*.5,d+=f[1]*.5,Qt.steerToward(i,[u,d],s,18),!1}findCover(e){let t=this.ctx.world,s=null,i=-1e9;for(let a of t.covers){let o=Math.hypot(a[0]-this.e.x,a[1]-this.e.z);if(o>22)continue;let n=Math.hypot(a[0]-e[0],a[1]-e[1]);if(n<7||n>45)continue;let r=e[0]-a[0],l=e[1]-a[1];if(a[2]*r+a[3]*l>-.3*Math.hypot(r,l)||!t.navFree(...t.navCell(a[0],a[1]))||(this.ctx.coverTaken.get(a)??this)!==this)continue;let c=-o*1.2-Math.abs(n-18)*.5+Math.random()*3;c>i&&(i=c,s=a)}return s}shootAt(e,t){let s=this.weapon;if(!s)return;if(this.fireT-=t,this.reloadT>0){this.reloadT-=t,this.reloadT<=0&&(this.ammo=s.mag);return}if(this.ammo<=0){this.reloadT=s.reload*1.3,this.ctx.audio.reload?.(s.id);return}if(this.fireT>0)return;if(this.burst<=0){this.burst=s.auto?3+Math.floor(Math.random()*4):1,this.fireT=.6+Math.random()*1.1;return}this.burst--,this.fireT=60/s.rpm*(s.auto?1:1.6+Math.random()),this.ammo--;let i=this.person.muzzleWorld(new Fe.Vector3),a=this.eye(new Fe.Vector3),o=Math.hypot(e.x-this.e.x,e.z-this.e.z),n=Math.hypot(e.vx,e.vz),r=e.y+(e.data.crouch?.1:.4);Ai.set(e.x+e.vx*.15-a.x,r-a.y,e.z+e.vz*.15-a.z).normalize();let l=(.012+o*9e-4+n*.006+(this.e.speedNow>1?.02:0))/this.accuracy*(e.data.team==="player"?this.ctx.difficulty:1);this.person.recoil=1;let c=e.data.team==="player"?.5*this.ctx.difficulty:1;this.ctx.combat.fire(this.e,s,a,Ai,i,{spread:l+s.spread*.5,ignore:[],dmgScale:c})}update(e){let t=this.e;if(!t.alive){this.deadT+=e;let p=this.person.group;!p.parent&&this.deadT<30&&(this.ctx.g.three.scene.add(p),p.position.set(t.x,t.y,t.z),p.rotation.set(0,-t.rot,0)),this.knock&&(p.position.x+=this.knock[0]*e,p.position.z+=this.knock[2]*e,this.knock[0]*=.9,this.knock[2]*=.9),this.deadT<2&&this.person.animate(e,{dead:!0}),this.deadT>30&&p.removeFromParent();return}let s=this.ctx.g.current,i=this.ctx.world.groundAt(t.x,t.z,t.y-.9);if(t.data.knock&&(t.vx+=t.data.knock[0],t.vz+=t.data.knock[2],t.data.knock=null),t.y+=(i+.9-t.y)*Math.min(1,e*12),this.thinkT-=e,this.thinkT<=0&&this.team!=="civ"){this.thinkT=.25+Math.random()*.1;let p=this.pickTarget();p?(this.target!==p&&(this.seeT=0),this.target=p,this.lastSeen=[p.x,p.z],this.visible=!0,this.state!=="engage"&&this.state!=="cover"&&(this.state="engage",this.decideT=0,this.ctx.onSpotted?.(this,p))):this.visible=!1}this.visible&&(this.seeT+=e);let a=0,o=!1,n=!1,r=this.target?.alive?this.target:null;switch(this.target&&!r&&(this.target=null,this.state=this.team==="civ"?"walk":"search",this.searchT=6),this.state){case"walk":{if(this.pauseT>0){this.pauseT-=e,this.moveTo(null,0,e);break}let p=this.loop;if(!p){this.moveTo(null,0,e);break}let g=p[this.loopI];this.moveTo(g,t.speed,e)&&(this.loopI=(this.loopI+(this.dir??1)+4)%4,Math.random()<.3&&(this.pauseT=2+Math.random()*5)),a=t.speed;break}case"flee":{let p=this.fleeFrom??this.p,g=t.x-p[0],v=t.z-p[1],m=Math.hypot(g,v)||1;this.fleeGoal??=[t.x+g/m*40,t.z+v/m*40],(this.moveTo(this.fleeGoal,5.5,e)||(this.fleeT=(this.fleeT??0)+e)>14)&&(this.state="cower",this.cowerT=8,this.fleeT=0,this.fleeGoal=null),a=5.5,n=!0;break}case"cower":{this.moveTo(null,0,e),this.crouch=!0,this.cowerT-=e,this.cowerT<=0&&(this.crouch=!1,this.state="walk",this.e.speed=1.4);break}case"idle":case"patrol":{this.post?(this.patrolT=(this.patrolT??0)-e,(!this.goal||this.patrolT<=0)&&(this.goal=[this.post[0]+(Math.random()-.5)*10,this.post[1]+(Math.random()-.5)*10],this.patrolT=6+Math.random()*8),this.moveTo(this.goal,1.3,e)||(a=1.3)):this.moveTo(null,0,e);break}case"investigate":{this.investigateT-=e,o=!0,this.moveTo(this.goal,2.6,e)||this.investigateT<=0?(this.state="patrol",this.goal=null):a=2.6;break}case"search":{this.searchT-=e,o=!0,this.lastSeen&&!this.moveTo(this.lastSeen,2.8,e)&&(a=2.8),this.searchT<=0&&(this.state="patrol",this.lastSeen=null);break}case"engage":case"cover":{if(!r){this.state="search",this.searchT=8;break}o=!0;let p=Math.hypot(r.x-t.x,r.z-t.z);if(this.decideT-=e,this.decideT<=0){this.decideT=2.5+Math.random()*3,this.ctx.coverTaken.delete(this.cover),this.cover=null;let v=t.hp<t.maxHp*.4||this.morale<.4,m=Math.random();if((v||m<.55)&&(this.cover=this.findCover([r.x,r.z])))this.ctx.coverTaken.set(this.cover,this),this.goal=[this.cover[0],this.cover[1]],this.state="cover";else if(p>26||!this.visible&&this.lastSeen){let x=Math.random()<.5?1:-1,b=Math.atan2(r.z-t.z,r.x-t.x)+x*.6;this.goal=[r.x-Math.cos(b)*14,r.z-Math.sin(b)*14],this.state="engage"}else{let x=Math.atan2(r.z-t.z,r.x-t.x)+(Math.random()<.5?1.57:-1.57);this.goal=[t.x+Math.cos(x)*4,t.z+Math.sin(x)*4],this.state="engage"}if(this.grenades>0&&p>10&&p<30&&!this.visible&&this.lastSeen&&Math.random()<.5){this.grenades--;let x=this.eye(new Fe.Vector3),b=this.lastSeen[0]-t.x,M=this.lastSeen[1]-t.z,w=Math.hypot(b,M),E=new Fe.Vector3(b/w,Math.min(.9,.25+w/60),M/w).normalize(),S={...K.grenade};this.ctx.combat.launch(t,S,x,E.multiplyScalar(Math.min(1.25,w/18))),this.ctx.say?.(this,"grenade")}}let g=this.moveTo(this.goal,this.state==="cover"&&!this.cover?3:3.6,e);g||(a=3.6,n=p>20),this.state==="cover"&&g?(this.peekT=(this.peekT??0)-e,this.peekT<=0&&(this.peeking=!this.peeking,this.peekT=this.peeking?1.2+Math.random()*1.6:.8+Math.random()*1.4),this.crouch=!this.peeking):this.crouch=!1,this.visible&&this.seeT>.45&&(!this.crouch||this.state!=="cover")&&this.shootAt(r,e);break}}let l=Math.hypot(t.vx,t.vz);o&&r?this.faceRot=Math.atan2(r.z-t.z,r.x-t.x):l>.3&&(this.faceRot=Math.atan2(t.vz,t.vx));let c=this.faceRot-t.rot;c=Math.atan2(Math.sin(c),Math.cos(c)),t.rot+=c*Math.min(1,e*10),t.data.crouch=this.crouch;let u=(t.vx*Math.cos(t.rot)+t.vz*Math.sin(t.rot))/Math.max(.1,l),d=(-t.vx*Math.sin(t.rot)+t.vz*Math.cos(t.rot))/Math.max(.1,l),f=0;o&&r&&(f=Math.atan2(r.y-t.y,Math.hypot(r.x-t.x,r.z-t.z))),this.person.animate(e,{speed:l,fwd:u,side:d,aim:o&&!!this.weapon,pitch:f,crouch:this.crouch,sprint:n})}};import*as re from"three";var Y=new re.Vector3,Qo=new re.Vector3,Bs=new re.Vector3,Zo=new re.Vector3,Zt=class{constructor(e,t,s){this.ctx=e;let i=e.g;this.person=new ie(ne.player),this.e=i.current.add({at:[t,.9,s],radius:.4,capsule:[.4,1.8],height:.9,mesh:this.person.group,tags:["person","player"],solid:["wall","prop","vehicle","person"],hp:100,face:"none"});let a=this.e.data;a.team="player",a.isPlayer=!0,a.manualHp=!0,a.armor=0,a.onHurt=(o,n,r)=>this.onHurt(o,n,r),a.onDeath=o=>this.die(o),this.yaw=0,this.pitch=-.08,this.vy=0,this.onGround=!0,this.crouch=!1,this.owned=new Set(["pistol"]),this.ammo=Object.fromEntries(Pe.map(o=>[o,{mag:0,reserve:0}])),this.ammo.pistol={mag:12,reserve:48},this.weapon="pistol",this.lastWeapon="pistol",this.person.setWeapon("pistol"),this.fireT=0,this.reloadT=0,this.bloom=0,this.switchT=0,this.cash=0,this.vehicle=null,this.seatPerson=null,this.camPos=new re.Vector3(t,3,s+5),this.camDist=3.4,this.fov=62,this.scoped=!1,this.aiming=!1,this.hurtT=99,this.hurtFlash=0,this.dead=!1,this.deadT=0,this.lastHitDir=null,this.stepT=0,this.vehLookT=0,this.sens=.0024,this.invertY=!1}get pos(){return[this.e.x,this.e.z]}get def(){return K[this.weapon]}get armor(){return this.e.data.armor}give(e,t){let s=K[e],i=!this.owned.has(e);this.owned.add(e);let a=this.ammo[e];i?(a.mag=s.mag,a.reserve+=Math.max(0,(t??s.reserve)-s.mag)):a.reserve=Math.min(a.reserve+(t??s.mag*2),s.reserve*2),i&&e!=="grenade"&&this.equip(e)}equip(e){!this.owned.has(e)||e===this.weapon||e!=="grenade"&&(this.lastWeapon=this.weapon,this.weapon=e,this.reloadT=0,this.switchT=.35,this.person.setWeapon(K[e].model),this.ctx.audio.click())}cycle(e){let t=Pe.filter(i=>this.owned.has(i)&&i!=="grenade"),s=t.indexOf(this.weapon);this.equip(t[(s+e+t.length)%t.length])}onHurt(e,t,s){this.hurtT=0,this.hurtFlash=Math.min(1,this.hurtFlash+e/40),this.person.flinch=1,t&&(this.lastHitDir=[t.x-this.e.x,t.z-this.e.z]),this.ctx.g.input.vibrate(90,Math.min(1,e/40)),this.ctx.hud?.damageFrom(this.lastHitDir,this.yaw)}die(e){this.dead||(this.dead=!0,this.deadT=0,this.e.hp=0,this.vehicle&&this.exitVehicle(!0),this.person.deadDir=1,this.ctx.onPlayerDown?.(e))}respawn(e){this.dead=!1,this.e.hp=this.e.maxHp,this.e.data.armor=0,this.e.x=this.e.ox=e[0],this.e.z=this.e.oz=e[1],this.e.y=this.e.oy=.9,this.e.vx=this.e.vz=0,this.e.invuln=2,this.person.dead=0,this.hurtFlash=0}enterVehicle(e){let t=this.ctx.g;if(e.driver&&!e.driver.isPlayer){let s=e.unseat();this.ctx.onCarjack?.(e,s)}this.vehicle=e,e.ai=null,e.siren=!1,this.seatPerson=new ie(ne.player),e.T.bike&&(this.seatPerson.look.hat="helmet"),this.seatPerson.setWeapon(null),e.seat(this.seatPerson),e.driver.isPlayer=!0,e.driver.entity=this.e,this.e.visible=!1,this.e.opts.solid=!1,this.e.data.vehicle=e,this.e.tag("invehicle"),this.crouch=!1,this.ctx.audio.click(),this.vehYaw=e.e.rot}exitVehicle(e=!1){let t=this.vehicle;if(!t||Math.abs(t.speed)>9&&!e)return;t.unseat(),this.ctx.audio.engine(t.id,t.type,[t.x,0,t.z],0,!1);let[i,a]=t.fwd,o=t.T.bike?1:t.T.wid/2+.7,n=t.x+a*o,r=t.z-i*o,l=this.ctx.world;l.navFree(...l.navCell(n,r))||(n=t.x-a*o,r=t.z+i*o),this.e.x=this.e.ox=n,this.e.z=this.e.oz=r,this.e.y=this.e.oy=t.groundY+.9,this.e.vx=t.e.vx*.5,this.e.vz=t.e.vz*.5,this.e.visible=!0,this.e.opts.solid=["wall","prop","vehicle","person"],this.e.data.vehicle=null,this.e.untag("invehicle"),this.vehicle=null,this.yaw=t.e.rot}update(e){let t=this.ctx.g,s=t.input,i=this.e;if(this.dead){this.deadT+=e,i.vx*=.9,i.vz*=.9,this.person.animate(e,{dead:!0});return}this.hurtT+=e,this.hurtFlash=Math.max(0,this.hurtFlash-e*.8),this.hurtT>6&&i.hp<60&&(i.hp=Math.min(60,i.hp+5*e));let a=s.look(e),o=this.scoped?this.def.scope:this.aiming?1.4:1,n=this.sens/o;if(this.yaw+=a.x*n,this.pitch+=(this.invertY?a.y:-a.y)*n,this.pitch=Math.max(-1.25,Math.min(1.1,this.pitch)),Math.abs(a.x)+Math.abs(a.y)>.5&&(this.vehLookT=2),this.vehLookT-=e,s.pressed("interact")&&this.interact(),this.vehicle){this.drive(e);return}let r=s.move("keys"),l=s.down("sprint")&&r.y<-.2&&!this.aiming;s.pressed("crouch")&&(this.crouch=!this.crouch),l&&(this.crouch=!1),this.aiming=s.down("aim")&&this.switchT<=0,this.scoped=this.aiming&&!!this.def.scope;let c=this.crouch?1.7:l?6.8:this.aiming?2.6:3.6,u=Math.cos(this.yaw),d=Math.sin(this.yaw),f=u*-r.y+-d*r.x,p=d*-r.y+u*r.x,g=Math.hypot(f,p),v=g>.05?f/Math.max(1,g)*c:0,m=g>.05?p/Math.max(1,g)*c:0,x=this.onGround?40:6,b=v-i.vx,M=m-i.vz,w=Math.hypot(b,M),E=x*e;w>E?(i.vx+=b/w*E,i.vz+=M/w*E):(i.vx=v,i.vz=m),i.data.knock&&(i.vx+=i.data.knock[0],i.vz+=i.data.knock[2],this.vy=Math.max(this.vy,i.data.knock[1]),i.data.knock=null);let S=i.y-.9,y=this.ctx.world.groundAt(i.x,i.z,S);s.pressed("jump")&&this.onGround&&!this.crouch&&(this.vy=6.4,this.onGround=!1),S>y+.04||this.vy>0?(this.vy-=22*e,i.y+=this.vy*e,this.onGround=!1,i.y-.9<=y&&(this.vy<-13&&this.ctx.combat.hurt(i,(-this.vy-13)*9,null,{fall:!0}),i.y=y+.9,this.vy=0,this.onGround=!0)):(i.y=y+.9,this.vy=0,this.onGround=!0),i.data.crouch=this.crouch;let R=this.aiming||s.down("fire")||this.fireT>-.6,z=(R?this.yaw:g>.1?Math.atan2(i.vz,i.vx):i.rot)-i.rot;z=Math.atan2(Math.sin(z),Math.cos(z)),i.rot+=z*Math.min(1,e*(R?25:10)),this.weapons(e,l);let D=Math.hypot(i.vx,i.vz);this.stepT-=e*D,this.stepT<=0&&this.onGround&&D>.5&&(this.stepT=l?1.9:1.5,this.ctx.audio.step([i.x,i.y-.9,i.z],l));let _=(i.vx*Math.cos(i.rot)+i.vz*Math.sin(i.rot))/Math.max(.1,D),W=(-i.vx*Math.sin(i.rot)+i.vz*Math.cos(i.rot))/Math.max(.1,D);this.person.animate(e,{speed:D,fwd:_,side:W,aim:this.aiming||this.fireT>-.6,pitch:this.pitch,crouch:this.crouch,sprint:l})}aimPoint(e=600){let t=this.ctx.g.current,s=this.ctx.g.three.camera;s.getWorldDirection(Y);let i=[s.position.x,s.position.y,s.position.z],a=Math.max(0,s.position.distanceTo(Bs.set(this.e.x,this.e.y+.6,this.e.z))-.5),o=[i[0]+Y.x*a,i[1]+Y.y*a,i[2]+Y.z*a],n=[this.e],r=t.ray3(o,[Y.x,Y.y,Y.z],e,["wall","building","prop","person"],n),l=this.ctx.vehicles.ray(o,[Y.x,Y.y,Y.z],r?r.dist:e,this.vehicle);l&&(!r||l.dist<r.dist)&&(r=l);let c=r?r.dist:e;if(Y.y<-1e-4){let u=-o[1]/Y.y;u<c&&(c=u,r={ground:!0})}return{point:new re.Vector3(o[0]+Y.x*c,o[1]+Y.y*c,o[2]+Y.z*c),hit:r,dir:Y.clone()}}weapons(e,t){let s=this.ctx.g.input,i=this.def,a=this.ammo[this.weapon];this.fireT-=e,this.switchT-=e,this.bloom=Math.max(0,this.bloom-e*2.5);for(let d=1;d<=6;d++)s.pressed("w"+d)&&this.equip(Pe[d-1]);let o=s.wheel();if(o&&this.cycle(o>0?1:-1),s.pressed("next")&&this.cycle(1),s.pressed("prev")&&this.cycle(-1),s.pressed("swap")&&this.equip(this.lastWeapon),s.pressed("grenade")&&this.owned.has("grenade")&&this.ammo.grenade.reserve+this.ammo.grenade.mag>0&&this.fireT<=0){let d=this.ammo.grenade;d.mag>0?d.mag--:d.reserve--,this.ctx.g.three.camera.getWorldDirection(Y);let p=new re.Vector3(this.e.x,this.e.y+.7,this.e.z).addScaledVector(Y,.6);Y.y+=.18,this.ctx.combat.launch(this.e,K.grenade,p,Y.normalize()),this.person.recoil=1,this.fireT=.6}if(this.reloadT>0){if(this.reloadT-=e,this.reloadT<=0){let d=Math.min(i.mag-a.mag,a.reserve);a.mag+=d,a.reserve-=d}return}if(s.pressed("reload")&&a.mag<i.mag&&a.reserve>0||a.mag===0&&a.reserve>0&&s.pressed("fire")){this.reloadT=i.reload,this.ctx.audio.reload(i.id);return}if(t||this.switchT>0||!(i.auto?s.down("fire"):s.pressed("fire"))||this.fireT>0)return;if(a.mag<=0){s.pressed("fire")&&this.ctx.audio.click();return}a.mag--,this.fireT=60/i.rpm;let r=this.aimPoint(i.range??600),l=this.scoped?this.ctx.g.three.camera.position.clone().add(Zo.set(0,-.15,0)):this.person.muzzleWorld(new re.Vector3),c=r.point.clone().sub(l).normalize();if(i.projectile)this.ctx.combat.launch(this.e,i,l.addScaledVector(c,.3),c),this.ctx.audio.shot("rocket",[l.x,l.y,l.z]),this.ctx.fx.muzzle(l,c,!0),this.ctx.fx.smoke.add([l.x-c.x,l.y,l.z-c.z],[-c.x*3,.5,-c.z*3],1.5,.8,3,[.7,.7,.7],.5);else{let d=Math.hypot(this.e.vx,this.e.vz)>.5,f=(this.aiming?i.aimSpread:i.spread)*(d?1.6:1)*(this.crouch?.7:1)+this.bloom,p=this.ctx.combat.fire(this.e,i,l,c,l,{spread:f,ignoreVehicle:this.vehicle,ignore:[]});(p?.entity?.has?.("person")||p?.vehicle)&&this.ctx.hud?.hitmark(p?.entity&&!p.entity.alive),this.bloom=Math.min(.06,this.bloom+(i.auto?.004:.01))}let u=i.kick*(this.aiming?.6:1)*(this.crouch?.7:1);this.pitch+=u*(.8+Math.random()*.4),this.yaw+=(Math.random()-.5)*u*.8,this.person.recoil=1,this.camKick=(this.camKick??0)+u*6,this.ctx.g.input.vibrate(40,Math.min(1,i.kick*15))}drive(e){let t=this.vehicle,s=this.ctx.g.input,i=this.e,a=s.move("keys"),o={throttle:-a.y,steer:a.x,brake:s.down("jump")};t.drive(e,o),i.x=t.x,i.z=t.z,i.y=t.groundY+1.1,i.vx=t.e.vx,i.vz=t.e.vz,i.rot=t.e.rot,this.seatPerson.animate(e,{speed:0,ride:t.T.bike?"bike":"car",aim:this.aiming,pitch:this.pitch}),this.ctx.audio.engine(t.id,t.type,[t.x,0,t.z],Math.min(1,Math.abs(t.speed)/t.T.top*1.3+Math.max(0,o.throttle)*.15),!0),this.vehicle&&(this.aiming=s.down("aim")&&(this.weapon==="pistol"||this.weapon==="rifle"),this.scoped=!1,this.aiming?(this.seatPerson.setWeapon(this.def.model),this.weaponsInCar(e)):this.seatPerson.setWeapon(null),t.wrecked&&this.exitVehicle(!0))}weaponsInCar(e){let t=this.ctx.g.input,s=this.def,i=this.ammo[this.weapon];if(this.fireT-=e,this.reloadT>0){if(this.reloadT-=e,this.reloadT<=0){let c=Math.min(s.mag-i.mag,i.reserve);i.mag+=c,i.reserve-=c}return}if(i.mag===0&&i.reserve>0){this.reloadT=s.reload,this.ctx.audio.reload(s.id);return}if(!(s.auto?t.down("fire"):t.pressed("fire"))||this.fireT>0||i.mag<=0)return;i.mag--,this.fireT=60/s.rpm;let o=this.aimPoint(s.range),n=this.seatPerson.muzzleWorld(new re.Vector3),r=o.point.clone().sub(n).normalize(),l=this.ctx.combat.fire(this.e,s,n,r,n,{spread:s.spread*1.8,ignoreVehicle:this.vehicle,ignore:[]});(l?.entity?.has?.("person")||l?.vehicle)&&this.ctx.hud?.hitmark(l?.entity&&!l.entity.alive),this.pitch+=s.kick*.8}interact(){let e=this.ctx.world;if(this.vehicle){this.exitVehicle();return}let t=e.spots.safehouse;if(t&&Math.hypot(this.e.x-t.locker[0],this.e.z-t.locker[1])<2.6){this.ctx.useLocker?.();return}let s=this.ctx.vehicles.nearest([this.e.x,this.e.z],4,i=>!i.wrecked);s&&this.enterVehicle(s)}promptText(){if(this.dead)return null;if(this.vehicle)return Math.abs(this.vehicle.speed)>9?null:"[F] get out";let e=this.ctx.world.spots.safehouse;if(e&&Math.hypot(this.e.x-e.locker[0],this.e.z-e.locker[1])<2.6)return"[F] locker: ammo, health, save";let t=this.ctx.vehicles.nearest([this.e.x,this.e.z],4,s=>!s.wrecked);return t?t.driver?`[F] take the ${t.type==="bike"?"bike":t.type}`:`[F] ${t.T.bike?"ride":"drive"} the ${t.type==="bike"?"bike":t.type}`:null}camera(e){let t=this.ctx.g.three.camera,s=this.e,i=this.ctx.g.current,a=this.camKick??0;this.camKick=a*Math.exp(-e*14),this.shake=Math.max(0,(this.shake??0)-e*1.8);let o=this.shake*this.shake,n,r,l,c,u=this.yaw,d=this.pitch;if(this.vehicle){let v=this.vehicle;if(this.vehLookT<=0&&Math.abs(v.speed)>2){let m=v.e.rot+(v.speed<-1?Math.PI:0)-this.yaw;m=Math.atan2(Math.sin(m),Math.cos(m)),this.yaw+=m*Math.min(1,e*2.5),this.pitch+=(-.18-this.pitch)*Math.min(1,e*2)}n=Bs.set(v.x,v.groundY+v.T.hgt+.5,v.z),r=v.T.bike?4.6:v.type==="van"?9.5:7,l=0,c=64+Math.min(14,Math.abs(v.speed)*.35)}else{n=Bs.set(s.x,s.y+(this.crouch?.25:.65),s.z);let v=this.ctx.g.input.down("sprint")&&Math.hypot(s.vx,s.vz)>4;r=this.aiming?2.1:v?3.9:3.3,l=this.aiming?.72:.5,c=this.aiming?46:v?68:62,this.dead&&(r=6,l=0)}let f=Math.cos(d),p=Y.set(Math.cos(u)*f,Math.sin(d),Math.sin(u)*f),g=Qo.set(-Math.sin(u),0,Math.cos(u));if(this.scoped&&!this.vehicle){let v=this.ctx.g.input.down("sprint")?.15:1,m=this.ctx.g.time,x=new re.Vector3(s.x,s.y+(this.crouch?.35:.72),s.z);t.position.copy(x);let b=p.clone();b.x+=Math.sin(m*1.3)*.0016*v,b.y+=Math.sin(m*1.9)*.0012*v,t.lookAt(x.add(b)),t.fov=55/this.def.scope,this.person.group.visible=!1,this.camPos.copy(t.position)}else{this.person.group.visible=!this.vehicle;let v=n.clone().addScaledVector(p,-r).addScaledVector(g,l),m=n.clone().addScaledVector(g,l*.5),x=v.clone().sub(m),b=x.length(),M=i.ray3([m.x,m.y,m.z],[x.x,x.y,x.z],b+.3,["wall","building"]);M&&v.copy(m).addScaledVector(x.normalize(),Math.max(.3,M.dist-.35));let w=this.ctx.world.groundAt(v.x,v.z,v.y)+.3;v.y<w&&(v.y=w),this.camPos.lerp(v,this.vehicle?Math.min(1,e*10):1),t.position.copy(this.camPos),t.position.x+=(Math.random()-.5)*o*.6,t.position.y+=(Math.random()-.5)*o*.5,t.lookAt(this.camPos.clone().add(p)),t.rotateX(a*.02),t.fov+=(c-t.fov)*Math.min(1,e*10)}t.updateProjectionMatrix(),this.ctx.audio.setListener(t.position.x,t.position.y,t.position.z,u)}};var Jo=`
.nc{position:absolute;inset:0;pointer-events:none;font-family:ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:#f4f1ea;--u:clamp(11px,1.45vmin,17px);font-size:var(--u);text-shadow:0 1px 3px rgba(0,0,0,.75)}
.nc *{box-sizing:border-box}
.nc-x{position:absolute;left:50%;top:50%;width:0;height:0}
.nc-x i{position:absolute;background:#fff;box-shadow:0 0 2px #000}
.nc-x .t,.nc-x .b{width:2px;height:8px;left:-1px}.nc-x .l,.nc-x .r{height:2px;width:8px;top:-1px}
.nc-x .d{width:3px;height:3px;left:-1.5px;top:-1.5px;border-radius:50%}
.nc-hm{position:absolute;left:50%;top:50%;width:26px;height:26px;margin:-13px;opacity:0;transition:opacity .15s}
.nc-hm:before,.nc-hm:after{content:"";position:absolute;left:12px;top:0;width:2px;height:26px;background:currentColor;transform:rotate(45deg);box-shadow:0 0 3px #000}
.nc-hm:after{transform:rotate(-45deg)}
.nc-scope{position:absolute;inset:0;display:none;background:radial-gradient(circle at 50% 50%,transparent 0,transparent 33vmin,rgba(0,0,0,.6) 33.4vmin,#000 34vmin)}
.nc-scope:before,.nc-scope:after{content:"";position:absolute;background:rgba(0,0,0,.85)}
.nc-scope:before{left:0;right:0;top:50%;height:1px}.nc-scope:after{top:0;bottom:0;left:50%;width:1px}
.nc-scope b{position:absolute;left:50%;top:50%;width:6px;height:6px;margin:-3px;border-radius:50%;background:#e33}
.nc-br{position:absolute;right:2.2em;bottom:2em;text-align:right}
.nc-ammo{font-size:2.6em;font-weight:800;letter-spacing:.02em;font-variant-numeric:tabular-nums}
.nc-ammo small{font-size:.45em;opacity:.7;font-weight:600}
.nc-wname{font-weight:700;letter-spacing:.14em;text-transform:uppercase;font-size:.85em;opacity:.9}
.nc-slots{display:flex;gap:.35em;justify-content:flex-end;margin-top:.6em}
.nc-slots span{min-width:2.1em;padding:.25em .4em;border-radius:.35em;background:rgba(10,12,18,.55);border:1px solid rgba(255,255,255,.12);font-size:.78em;text-align:center;opacity:.45}
.nc-slots span.own{opacity:.85}.nc-slots span.on{opacity:1;border-color:#ffc24b;color:#ffc24b}
.nc-bl{position:absolute;left:2em;bottom:1.8em}
.nc-map{width:13.5em;height:13.5em;border-radius:50%;overflow:hidden;border:2px solid rgba(255,255,255,.25);box-shadow:0 6px 24px rgba(0,0,0,.5);background:#1b1d1f;position:relative}
.nc-map canvas{width:100%;height:100%;display:block}
.nc-bars{width:13.5em;margin-top:.6em;display:grid;gap:.3em}
.nc-bar{height:.55em;border-radius:1em;background:rgba(255,255,255,.14);overflow:hidden}
.nc-bar i{display:block;height:100%;transition:width .15s}
.nc-cash{position:absolute;right:2.2em;top:1.6em;text-align:right}
.nc-cash b{font-size:1.9em;font-weight:800;color:#8bf59a;font-variant-numeric:tabular-nums}
.nc-heat{font-size:1.5em;letter-spacing:.1em;margin-top:.15em}
.nc-heat i{font-style:normal;opacity:.18}.nc-heat i.on{opacity:1;color:#ffd24b;text-shadow:0 0 8px #ff9b1a}
.nc-heat.flash i.on{animation:nc-blink .5s steps(2) infinite}
@keyframes nc-blink{50%{color:#4b8bff;text-shadow:0 0 8px #2b6bff}}
.nc-time{opacity:.75;margin-top:.2em;letter-spacing:.1em}
.nc-obj{position:absolute;left:2em;top:1.6em;max-width:34em}
.nc-obj h4{margin:0;font-size:.8em;letter-spacing:.22em;text-transform:uppercase;color:#ffc24b}
.nc-obj p{margin:.25em 0 0;font-size:1.15em;font-weight:600}
.nc-prompt{position:absolute;left:50%;bottom:22%;transform:translateX(-50%);padding:.45em 1em;border-radius:2em;background:rgba(10,12,18,.65);font-weight:600;display:none}
.nc-note{position:absolute;left:50%;top:18%;transform:translateX(-50%);text-align:center}
.nc-note div{animation:nc-in .4s ease-out both}
.nc-note h2{margin:0;font-size:2.6em;font-weight:900;letter-spacing:.1em;color:#ffc24b}
.nc-note p{margin:.2em 0;font-size:1.1em;letter-spacing:.2em;text-transform:uppercase}
@keyframes nc-in{from{opacity:0;transform:scale(1.3)}}
.nc-feed{position:absolute;right:2.2em;top:8.5em;display:grid;gap:.3em;justify-items:end}
.nc-feed div{padding:.25em .6em;border-radius:.3em;background:rgba(10,12,18,.5);font-size:.85em;animation:nc-in .25s both}
.nc-dmg{position:absolute;left:50%;top:50%;width:0;height:0}
.nc-dmg i{position:absolute;left:-7em;top:-7em;width:14em;height:14em;border-radius:50%;border:4px solid transparent;border-top-color:rgba(255,40,40,.85);opacity:0;transition:opacity .6s}
.nc-speed{position:absolute;right:2.2em;bottom:9.5em;text-align:right;display:none}
.nc-speed b{font-size:2.6em;font-weight:800;font-variant-numeric:tabular-nums}
.nc-down{position:absolute;inset:0;display:none;align-items:center;justify-content:center;flex-direction:column;background:radial-gradient(ellipse,rgba(60,0,0,.25),rgba(0,0,0,.7))}
.nc-down h1{margin:0;font-size:5em;font-weight:900;letter-spacing:.15em;color:#e8e0d0}
.nc-down p{letter-spacing:.25em;text-transform:uppercase;opacity:.85}
.nc-screen{position:absolute;inset:0;pointer-events:auto;display:flex;align-items:center;justify-content:center;flex-direction:column;background:linear-gradient(180deg,rgba(4,6,12,.2),rgba(4,6,12,.85));text-align:center}
.nc-screen.load{background:#07080c}
.nc-logo{font-size:clamp(42px,9vmin,110px);font-weight:900;letter-spacing:.06em;line-height:.95;margin:0;background:linear-gradient(180deg,#fff 30%,#ffc24b);-webkit-background-clip:text;background-clip:text;color:transparent;filter:drop-shadow(0 6px 30px rgba(255,170,40,.35))}
.nc-tag{letter-spacing:.45em;text-transform:uppercase;opacity:.75;margin:.6em 0 2.2em;font-size:.95em}
.nc-menu{display:grid;gap:.6em;min-width:18em}
.nc-menu button{pointer-events:auto;font:inherit;font-size:1.05em;font-weight:700;letter-spacing:.2em;text-transform:uppercase;padding:.85em 1.4em;border-radius:.5em;border:1px solid rgba(255,255,255,.2);background:rgba(18,20,28,.7);color:#fff;cursor:pointer;transition:background .15s,border-color .15s}
.nc-menu button:hover,.nc-menu button:focus-visible{background:rgba(255,194,75,.18);border-color:#ffc24b;outline:none}
.nc-help{margin-top:2em;display:grid;grid-template-columns:repeat(2,minmax(0,auto));gap:.35em 2.2em;text-align:left;font-size:.9em;opacity:.85}
.nc-help kbd{display:inline-block;min-width:1.7em;padding:.05em .4em;margin-right:.3em;border-radius:.3em;background:rgba(255,255,255,.14);font:600 .85em ui-monospace,monospace;text-align:center}
.nc-loadbar{width:min(60vw,26em);height:4px;border-radius:4px;background:rgba(255,255,255,.12);margin-top:2em;overflow:hidden}
.nc-loadbar i{display:block;height:100%;width:0;background:#ffc24b;transition:width .2s}
.nc-set{display:grid;grid-template-columns:auto 14em;gap:.9em 1.4em;align-items:center;text-align:left;margin-bottom:1.6em}
.nc-set label{letter-spacing:.12em;text-transform:uppercase;font-size:.85em;opacity:.85}
.nc-set select,.nc-set input{pointer-events:auto;font:inherit;padding:.45em;border-radius:.35em;background:#14161d;color:#fff;border:1px solid rgba(255,255,255,.2)}
@media (max-width:700px){.nc-help{grid-template-columns:1fr}.nc-map,.nc-bars{width:9.5em}.nc-map{height:9.5em}}
`,Jt=class{constructor(e){let t=document.createElement("style");t.textContent=Jo,document.head.appendChild(t);let s=this.el=document.createElement("div");s.className="nc",s.innerHTML=`
      <div class="nc-scope"><b></b></div>
      <div class="nc-x"><i class="t"></i><i class="b"></i><i class="l"></i><i class="r"></i><i class="d"></i></div>
      <div class="nc-hm"></div>
      <div class="nc-dmg"></div>
      <div class="nc-obj"><h4></h4><p></p></div>
      <div class="nc-cash"><b>$0</b><div class="nc-heat"></div><div class="nc-time"></div></div>
      <div class="nc-feed"></div>
      <div class="nc-note"></div>
      <div class="nc-prompt"></div>
      <div class="nc-speed"><b>0</b> km/h</div>
      <div class="nc-br"><div class="nc-wname"></div><div class="nc-ammo"></div><div class="nc-slots"></div></div>
      <div class="nc-bl"><div class="nc-map"><canvas width="256" height="256"></canvas></div>
        <div class="nc-bars"><div class="nc-bar"><i style="background:#5ee07a;width:100%"></i></div><div class="nc-bar"><i style="background:#4aa8ff;width:0"></i></div></div></div>
      <div class="nc-down"><h1>DOWN</h1><p>back at the safehouse in a moment</p></div>`,e.appendChild(s),this.screens=document.createElement("div"),this.screens.className="nc",e.appendChild(this.screens);let i=o=>s.querySelector(o);this.x=i(".nc-x"),this.hm=i(".nc-hm"),this.scope=i(".nc-scope"),this.dmg=i(".nc-dmg"),this.objH=i(".nc-obj h4"),this.objP=i(".nc-obj p"),this.cash=i(".nc-cash b"),this.heatEl=i(".nc-heat"),this.timeEl=i(".nc-time"),this.feed=i(".nc-feed"),this.note=i(".nc-note"),this.promptEl=i(".nc-prompt"),this.speedEl=i(".nc-speed"),this.speedB=i(".nc-speed b"),this.wname=i(".nc-wname"),this.ammo=i(".nc-ammo"),this.slots=i(".nc-slots"),this.map=i(".nc-map canvas"),this.mctx=this.map.getContext("2d");let a=s.querySelectorAll(".nc-bar i");this.hp=a[0],this.ar=a[1],this.down=i(".nc-down"),this.mapT=0,this.shown={},this.root=e}loading(e,t){this.loadEl||(this.loadEl=document.createElement("div"),this.loadEl.className="nc-screen load",this.loadEl.innerHTML='<h1 class="nc-logo">SUNDOWN CITY</h1><div class="nc-tag">loading the city</div><div class="nc-loadbar"><i></i></div>',this.screens.appendChild(this.loadEl)),this.loadEl.querySelector("i").style.width=Math.round(e*100)+"%",t&&(this.loadEl.querySelector(".nc-tag").textContent=t),e>=1&&(this.loadEl.remove(),this.loadEl=null)}menu(e){this.closeMenu();let t=document.createElement("div");t.className="nc-screen",t.innerHTML=`<h1 class="nc-logo">SUNDOWN CITY</h1><div class="nc-tag">a kimi/game open world</div>
      <div class="nc-menu">${e.items.map((s,i)=>`<button data-i="${i}">${s.label}</button>`).join("")}</div>
      <div class="nc-help">${ea.map(([s,i])=>`<div>${s.split(" ").map(a=>`<kbd>${a}</kbd>`).join("")} ${i}</div>`).join("")}</div>`,t.querySelectorAll("button").forEach(s=>s.addEventListener("click",i=>{i.stopPropagation(),e.items[+s.dataset.i].go()})),this.screens.appendChild(t),this.menuEl=t,t.querySelector("button")?.focus()}closeMenu(){this.menuEl?.remove(),this.menuEl=null}settings(e,t,s,i=""){this.closeMenu();let a=document.createElement("div");a.className="nc-screen",a.innerHTML=`<h2 style="letter-spacing:.3em;font-weight:800;margin:0 0 1.2em">SETTINGS</h2>
      <div class="nc-set">
        <label for="s-q">Graphics</label><select id="s-q"><option value="auto">Auto (adapts)</option><option value="0">Low</option><option value="1">Medium</option><option value="2">High</option><option value="3">Ultra</option></select>
        <label for="s-s">Mouse sensitivity</label><input id="s-s" type="range" min="0.6" max="4" step="0.1">
        <label for="s-v">Volume</label><input id="s-v" type="range" min="0" max="1" step="0.05">
        <label for="s-i">Invert look</label><select id="s-i"><option value="0">No</option><option value="1">Yes</option></select>
        <label for="s-d">Difficulty</label><select id="s-d"><option value="0.75">Relaxed</option><option value="1">Normal</option><option value="1.35">Hard</option></select>
        <label for="s-a">Online adverts</label><select id="s-a"><option value="1">On</option><option value="0">Off (house brands only)</option></select>
        <label for="s-l">Adverts for my region</label><select id="s-l"><option value="1">On (worked out on this computer)</option><option value="0">Off (the same for everybody)</option></select>
      </div>
      <p style="max-width:34em;margin:.2em auto 1em;opacity:.65;font-size:.82em;line-height:1.4">${i}</p>
      <div class="nc-menu"><button>Back</button></div>`;let o=r=>a.querySelector(r);o("#s-q").value=e.quality,o("#s-s").value=e.sens,o("#s-v").value=e.volume,o("#s-i").value=e.invert?"1":"0",o("#s-d").value=String(e.difficulty),o("#s-a").value=e.ads===!1?"0":"1",o("#s-l").value=e.adsLocal===!1?"0":"1";let n=()=>t({quality:o("#s-q").value,sens:+o("#s-s").value,volume:+o("#s-v").value,invert:o("#s-i").value==="1",difficulty:+o("#s-d").value,ads:o("#s-a").value==="1",adsLocal:o("#s-l").value==="1"});a.querySelectorAll("select,input").forEach(r=>r.addEventListener("input",n)),a.querySelector("button").addEventListener("click",r=>{r.stopPropagation(),s()}),this.screens.appendChild(a),this.menuEl=a}notify(e,t,s=3){let i=document.createElement("div");i.innerHTML=`<h2>${e}</h2>${t?`<p>${t}</p>`:""}`,this.note.innerHTML="",this.note.appendChild(i),clearTimeout(this.noteT),this.noteT=setTimeout(()=>i.remove(),s*1e3)}killFeed(e,t="#fff"){let s=document.createElement("div");for(s.textContent=e,s.style.color=t,this.feed.prepend(s);this.feed.childElementCount>5;)this.feed.lastElementChild.remove();setTimeout(()=>s.remove(),5e3)}hitmark(e){this.hm.style.color=e?"#ff4040":"#fff",this.hm.style.transition="none",this.hm.style.opacity="1",requestAnimationFrame(()=>{this.hm.style.transition="opacity .25s",this.hm.style.opacity="0"})}damageFrom(e,t){if(!e)return;let s=document.createElement("i"),i=Math.atan2(e[1],e[0])-t;s.style.transform=`rotate(${i*180/Math.PI+90}deg)`,this.dmg.appendChild(s),requestAnimationFrame(()=>{s.style.opacity="1",setTimeout(()=>{s.style.opacity="0"},500)}),setTimeout(()=>s.remove(),1300)}set objective([e,t]){this.objH.textContent=e??"",this.objP.textContent=t??""}update(e,t){let s=t.player,i=K[s.weapon],a=s.ammo[s.weapon],o=s.scoped&&!s.vehicle;this.scope.style.display=o?"block":"none";let n=!o&&!s.dead&&(!s.vehicle||s.aiming);if(this.x.style.display=n?"block":"none",n){let u=4+(s.aiming?i.aimSpread??.01:i.spread??.02)*260+s.bloom*300+(Math.hypot(s.e.vx,s.e.vz)>.5?6:0),[d,f,p,g]=this.x.children;d.style.top=-(u+8)+"px",f.style.top=u+"px",p.style.left=-(u+8)+"px",g.style.left=u+"px"}let r=(u,d,f)=>{this.shown[u]!==d&&(this.shown[u]=d,f(d))};r("w",s.reloadT>0?i.name+" \xB7 reloading":i.name,u=>this.wname.textContent=u),r("a",i.projectile==="rocket"?`${a.mag}<small> / ${a.reserve}</small>`:`${a.mag}<small> / ${a.reserve}</small>`,u=>this.ammo.innerHTML=u);let l=Pe.map((u,d)=>`${u}:${s.owned.has(u)}:${s.weapon===u}:${d}`).join()+s.ammo.grenade.mag+s.ammo.grenade.reserve;r("s",l,()=>{this.slots.innerHTML=Pe.map((u,d)=>{let f=s.owned.has(u),p=u==="grenade"?`G ${s.ammo.grenade.mag+s.ammo.grenade.reserve}`:`${d+1} ${K[u].name.split(" ").pop().slice(0,6)}`;return`<span class="${f?"own":""} ${s.weapon===u?"on":""}">${p}</span>`}).join("")}),this.hp.style.width=Math.max(0,s.e.hp/s.e.maxHp*100)+"%",this.ar.style.width=Math.max(0,s.armor)+"%",r("cash",s.cash,u=>this.cash.textContent="$"+u.toLocaleString("en-US")),r("heat",t.heat+(t.seen?"s":""),()=>{this.heatEl.innerHTML=[1,2,3,4,5].map(u=>`<i class="${u<=t.heat?"on":""}">\u2605</i>`).join(""),this.heatEl.classList.toggle("flash",t.seen&&t.heat>0)}),r("time",t.time,u=>this.timeEl.textContent=u);let c=s.promptText();r("pr",c??"",u=>{this.promptEl.style.display=u?"block":"none",this.promptEl.textContent=u}),s.vehicle?(this.speedEl.style.display="block",this.speedB.textContent=Math.round(Math.abs(s.vehicle.speed)*3.6)):this.speedEl.style.display="none",this.down.style.display=s.dead?"flex":"none",this.el.style.opacity=t.hide?"0":"1",this.mapT-=e,this.mapT<=0&&(this.mapT=1/20,this.drawMap(t))}buildMap(e){let s=1.5058823529411764,i=document.createElement("canvas");i.width=i.height=1024;let a=i.getContext("2d"),o=r=>(r+340)*s;a.fillStyle="#3b3a2f",a.fillRect(0,0,1024,1024),a.fillStyle="#2c2e33";for(let r=0;r<=G;r++){let l=N(r);a.fillRect(o(l-7),o(-Q-7),14*s,(Q*2+14)*s),a.fillRect(o(-Q-7),o(l-7),(Q*2+14)*s,14*s)}let n={[F.park]:"#3d6b33",[F.plaza]:"#8a7a62",[F.compound]:"#55534c",[F.garage]:"#6c6c6c"};for(let r=0;r<G;r++)for(let l=0;l<G;l++){let c=e.plan.use[r][l],u=N(r)+7,d=N(l)+7;a.fillStyle="#77746c",a.fillRect(o(u),o(d),(se-14)*s,(se-14)*s),a.fillStyle=n[c]??"#4a4840",a.fillRect(o(u+4),o(d+4),(se-22)*s,(se-22)*s)}for(let r of e.colliders)r.y1-r.y0<2.5||r.y0>1||(a.fillStyle=r.e.has("building")?"#9b968a":"#86826f",a.fillRect(o(r.x0),o(r.z0),Math.max(1,(r.x1-r.x0)*s),Math.max(1,(r.z1-r.z0)*s)));this.mapImg=i,this.mapK=s}drawMap(e){let t=this.mctx,s=256,i=e.player;if(!this.mapImg)return;let a=i.vehicle?.9:1.6,o=this.mapK;t.save(),t.fillStyle="#1b1d1f",t.fillRect(0,0,s,s),t.translate(s/2,s/2),t.rotate(-e.yaw-Math.PI/2),t.scale(a/o,a/o),t.translate(-(i.e.x+340)*o,-(i.e.z+340)*o),t.drawImage(this.mapImg,0,0),t.restore();let n=(d,f)=>{let p=(d-i.e.x)*a,g=(f-i.e.z)*a,v=-e.yaw-Math.PI/2,m=Math.cos(v),x=Math.sin(v);return[s/2+p*m-g*x,s/2+p*x+g*m]},r=([d,f])=>{let p=d-s/2,g=f-s/2,v=Math.hypot(p,g),m=s/2-10;return v>m?[s/2+p/v*m,s/2+g/v*m,!0]:[d,f,!1]};for(let d of e.blips){let[f,p,g]=d.keep?r(n(d.x,d.z)):[...n(d.x,d.z),!1];!d.keep&&Math.hypot(f-s/2,p-s/2)>s/2||(t.fillStyle=d.color,t.strokeStyle="rgba(0,0,0,.7)",t.lineWidth=2,t.beginPath(),d.icon==="mission"?(t.arc(f,p,g?6:8,0,Math.PI*2),t.fill(),t.stroke(),t.fillStyle="#000",t.font="bold 10px sans-serif",t.textAlign="center",t.fillText("!",f,p+3.5)):d.icon==="home"?(t.rect(f-6,p-6,12,12),t.fill(),t.stroke(),t.fillStyle="#000",t.font="bold 9px sans-serif",t.textAlign="center",t.fillText("S",f,p+3)):(t.arc(f,p,d.size??4,0,Math.PI*2),t.fill(),t.stroke()))}t.save(),t.translate(s/2,s/2);let l=(i.vehicle?i.vehicle.e.rot:i.e.rot)-e.yaw;t.rotate(l),t.fillStyle="#fff",t.strokeStyle="#000",t.lineWidth=2,t.beginPath(),t.moveTo(0,-9),t.lineTo(6,7),t.lineTo(0,3),t.lineTo(-6,7),t.closePath(),t.fill(),t.stroke(),t.restore();let[c,u]=r(n(i.e.x,i.e.z-1e3));t.fillStyle="#fff",t.font="bold 12px sans-serif",t.textAlign="center",t.fillText("N",c,u+4)}},ea=[["W A S D","move \xB7 drive"],["Mouse","look \xB7 aim"],["Click","shoot"],["Right-click","aim \xB7 scope"],["Shift","sprint"],["Space","jump \xB7 handbrake"],["C","crouch"],["R","reload"],["1 \u2026 6","weapons (or scroll)"],["G","throw a grenade"],["F","car, bike, locker"],["Esc","pause \xB7 settings"]];import*as U from"three";var ta=new U.MeshBasicMaterial({color:new U.Color(2.2,1.6,.4),transparent:!0,opacity:.16,blending:U.AdditiveBlending,depthWrite:!1,side:U.DoubleSide,toneMapped:!1}),sa=new U.MeshBasicMaterial({color:new U.Color(2.5,1.8,.5),transparent:!0,opacity:.85,blending:U.AdditiveBlending,depthWrite:!1,side:U.DoubleSide,toneMapped:!1}),Vs=class{constructor(e,t,s,i=0,a=2.2){this.g=new U.Group;let o=new U.Mesh(new U.CylinderGeometry(a*.7,a*.7,40,24,1,!0),ta);o.position.y=20;let n=new U.Mesh(new U.RingGeometry(a*.85,a,40).rotateX(-Math.PI/2),sa);n.position.y=.05,this.g.add(o,n),this.g.position.set(t,i,s),this.x=t,this.z=s,this.y=i,this.r=a,e.add(this.g),this.ring=n}update(e){this.ring.scale.setScalar(1+Math.sin(e*3)*.06)}near(e,t,s=this.y,i=1){return Math.hypot(e-this.x,t-this.z)<this.r*i&&Math.abs(s-this.y)<3}remove(){this.g.removeFromParent()}},Li={armor:{color:4892927,label:"armour +50"},health:{color:6217850,label:"health +50"},ammo:{color:16761419,label:"ammo"}},es=class{constructor(e){this.ctx=e,this.list=[]}spawn(e,t,s,i={}){let a=new U.Group,o;if(K[e])o=Us(K[e].model),o.scale.setScalar(1.6);else{let c=Li[e].color;o=new U.Mesh(e==="armor"?new U.BoxGeometry(.42,.5,.18):e==="health"?new U.BoxGeometry(.42,.3,.3):new U.BoxGeometry(.45,.28,.28),new U.MeshStandardMaterial({color:c,emissive:c,emissiveIntensity:.35,roughness:.4}))}let n=new U.Mesh(new U.RingGeometry(.45,.55,32).rotateX(-Math.PI/2),new U.MeshBasicMaterial({color:new U.Color(1.6,1.4,.6),transparent:!0,opacity:.7,toneMapped:!1,depthWrite:!1}));n.position.y=-.48,a.add(o,n);let r=this.ctx.world.groundAt(t,s,i.y??0)+.55;a.position.set(t,r,s),this.ctx.g.three.scene.add(a);let l={kind:e,g:a,mesh:o,x:t,z:s,y:r,amount:i.amount,life:i.life??1/0,respawn:i.respawn??0,home:[t,s],taken:!1};return this.list.push(l),l}update(e,t){let s=this.ctx.g.time;for(let i of this.list){if(i.taken){i.respawn>0&&(i.respawnT-=e)<=0&&(i.taken=!1,i.g.visible=!0);continue}if(i.life-=e,i.mesh.rotation.y=s*1.8,i.mesh.position.y=Math.sin(s*2.5+i.x)*.08,i.life<=0){i.g.removeFromParent(),i.taken=!0,i.respawn=0;continue}!t.dead&&!t.vehicle&&Math.hypot(t.e.x-i.x,t.e.z-i.z)<1.3&&Math.abs(t.e.y-.9-(i.y-.55))<1.5&&this.take(i,t)}this.list=this.list.filter(i=>!i.taken||i.respawn>0)}take(e,t){let s=this.ctx.hud;if(e.kind==="armor"){if(t.armor>=100)return;t.e.data.armor=Math.min(100,t.armor+50)}else if(e.kind==="health"){if(t.e.hp>=t.e.maxHp)return;t.e.hp=Math.min(t.e.maxHp,t.e.hp+50)}else if(e.kind==="ammo")for(let i of t.owned){let a=K[i];t.ammo[i].reserve=Math.min(a.reserve*2,t.ammo[i].reserve+a.mag)}else t.give(e.kind,e.amount);s.killFeed("+ "+(K[e.kind]?K[e.kind].name:Li[e.kind].label),"#ffc24b"),this.ctx.audio.pickup(),e.taken=!0,e.g.visible=!1,e.respawn>0?e.respawnT=e.respawn:e.g.removeFromParent()}},ts=class{constructor(e){this.ctx=e,this.index=0,this.step=null,this.marker=null,this.enemies=[],this.list=this.define()}get current(){return this.list[this.index]??null}start(e){this.index=e,this.clear(),this.enemies=[];let t=this.current;if(!t){this.freeRoam();return}this.ctx.hud.notify(t.title.toUpperCase(),t.sub,3.5),t.start()}clear(){this.marker?.remove(),this.marker=null,this.step=null}markAt(e,t,s=0,i=2.2){return this.marker?.remove(),this.marker=new Vs(this.ctx.g.three.scene,e,t,s,i),this.marker}objective(e){this.ctx.hud.objective=[this.current?.title??"Free roam",e]}done(e){let t=this.current;this.clear();let s=this.ctx.player;s.cash+=e,this.ctx.hud.notify("MISSION PASSED",`${t.title} \xB7 +$${e.toLocaleString("en-US")}`,4),this.ctx.audio.pickup(),this.ctx.save(),this.ctx.g.current.after(4.5,()=>this.start(this.index+1))}gang(e,t,s={}){let i=new Re(this.ctx,"gang",e,t,{weapon:s.weapon??this.ctx.g.pick(["pistol","rifle","rifle","shotgun"]),post:s.post??[e,t],...s});return this.ctx.npcs.push(i),this.enemies.push(i),i}aliveEnemies(){return this.enemies.filter(e=>e.alive)}define(){let e=this.ctx,t=e.world,s=()=>e.player,i=t.spots.safehouse;return[{title:"Homecoming",sub:"welcome back to Sundown",start:()=>{this.markAt(i.inside[0],i.inside[1]),this.objective("Get to your safehouse (the yellow light)"),this.step=()=>{this.marker?.near(s().e.x,s().e.z,0,1.3)&&(this.markAt(i.locker[0],i.locker[1]+1,0,1.2),this.objective("Open the locker [F] \u2014 a rifle is waiting"),this.step=()=>{s().owned.has("rifle")&&this.done(500)})}}},{title:"Two Wheels",sub:"the city is faster on a motorbike",start:()=>{let[a,o]=i.garage,n=e.vehicles.spawn("bike",a+2,o,Math.PI/2);this.objective("Take the motorbike outside the garage door [F]"),this.markAt(n.x,n.z,0,1.6);let r=t.spots.market?.[1]??t.spots.plaza;this.step=()=>{s().vehicle&&(this.markAt(r[0],r[1]-2,0,3),this.objective("Ride to the market"),this.step=()=>{this.marker.near(s().e.x,s().e.z,0,1.4)&&this.done(1e3)})}}},{title:"The Warehouse",sub:"the Vipers hold the warehouse",start:()=>{let a=t.spots.compound;this.markAt(a.gate[0],a.gate[1]-6,0,3),this.objective("Drive to the Vipers warehouse"),this.step=()=>{if(Math.hypot(s().e.x-a.gate[0],s().e.z-a.gate[1])<45){this.clear();let[o,n]=a.center;[[o-8,n-10],[o+9,n-12],[o,n-17],[o-15,n-3],[o+14,n-2],[o-6,n+12],[o+6,n+14],[o,n+19],[o-11,n+18],[o+11,n+8]].forEach((l,c)=>this.gang(l[0],l[1],{grenades:c%4===0?2:0,weapon:c%3===0?"shotgun":c%3===1?"rifle":"pistol"})),this.objective("Clear the warehouse and its yard"),this.step=()=>{let l=this.aliveEnemies().length;this.objective(`Clear the warehouse \u2014 ${l} Vipers left`),l===0&&(e.pickups.spawn("sniper",o+2,n+12,{amount:20}),e.pickups.spawn("shotgun",o-2,n+12,{amount:24}),e.pickups.spawn("armor",o,n+14),this.done(3e3))}}}}},{title:"High Ground",sub:"lookouts in the plaza",start:()=>{let a=t.spots.garage;s().owned.has("sniper")||s().give("sniper",20),this.markAt(a.roof[0],a.roof[1],8,2.5),this.objective("Climb the parking garage (ramp on the east side) to the roof"),this.step=()=>{if(this.marker.near(s().e.x,s().e.z,s().e.y-.9,1.4)){this.clear();let[o,n]=t.spots.plaza;[[o-14,n-12],[o+12,n-15],[o-18,n+6],[o+16,n+10],[o-4,n+18],[o+3,n-20]].forEach(l=>this.gang(l[0],l[1],{weapon:"rifle",state:"patrol",accuracy:.5})),this.objective("Snipe the 6 lookouts in the plaza (right-click to scope)"),this.step=()=>{let l=this.aliveEnemies().length;l<6&&this.objective(`Lookouts left: ${l}`),l===0&&this.done(3e3)},e.hud.killFeed("hold Shift to steady the scope","#bfe3ff")}}}},{title:"Convoy",sub:"three armoured cars carry the Vipers' money",start:()=>{let[a,o]=i.garage;e.pickups.spawn("rocket",a+1,o-3,{amount:6}),e.pickups.spawn("armor",a+1,o+3),this.markAt(a+1,o-3,0,1.4),this.objective("Pick up the rocket launcher by the safehouse garage"),this.step=()=>{if(s().owned.has("rocket")){this.clear();let n=[[2,2],[6,2],[6,6],[2,6]].map(([l,c])=>[N(l),N(c)]),r=[];for(let l=0;l<4;l++){let c=n[l],u=n[(l+1)%4];for(let d=0;d<1;d+=.25)r.push([c[0]+(u[0]-c[0])*d,c[1]+(u[1]-c[1])*d])}this.convoy=[];for(let l=0;l<3;l++){let c=r[l*2%r.length],u=e.vehicles.spawn("armored",c[0]-l*9,c[1],0);u.ai={mode:"route",route:r,i:(l*2+1)%r.length,speed:13},u.seat(new ie(ne.gang)),u.e.data.team="gang",u.onDamage=()=>{u.unloaded||(u.unloaded=!0,u.ai={mode:"chase",target:()=>[s().e.x,s().e.z],speed:18,stopAt:18},e.g.current.after(1.5,()=>{for(let d=0;d<2;d++){let[f,p]=u.fwd;this.gang(u.x-p*(2+d),u.z+f*(2+d),{weapon:"rifle",alert:!0,state:"engage"})}}))},this.convoy.push(u)}this.objective("Destroy the 3 armoured cars (rockets, or a lot of bullets)"),this.step=()=>{let l=this.convoy.filter(u=>!u.wrecked).length;this.objective(`Armoured cars left: ${l}`);let c=this.convoy.find(u=>!u.wrecked);c&&(this.convoyBlip=[c.x,c.z]),l===0&&(this.convoyBlip=null,this.done(5e3))}}}}},{title:"Viper Tower",sub:"end it",start:()=>{let a=t.spots.gangTower;this.markAt(a.court[0],a.court[1]-10,0,3),this.objective("Go to Viper Tower"),this.step=()=>{if(Math.hypot(s().e.x-a.court[0],s().e.z-a.court[1])<50){this.clear();let[o,n]=a.inside;[[o-12,a.court[1]],[o+12,a.court[1]],[o-5,a.court[1]+2],[o+5,a.court[1]+2],[o-18,a.court[1]-4],[o+18,a.court[1]-4]].forEach((l,c)=>this.gang(l[0],l[1],{weapon:c%2?"rifle":"shotgun",grenades:c===0?2:0})),[[o-9,n-6],[o+9,n-6],[o-9,n+7],[o+9,n+7],[o,n+4],[o-4,n-8]].forEach(l=>this.gang(l[0],l[1],{weapon:"rifle",armor:50})),this.boss=this.gang(o,n+11,{boss:!0,weapon:"rifle",grenades:4,armor:150,accuracy:.85}),this.objective("Take Viper Tower: the forecourt, the lobby, then their boss"),this.step=()=>{let l=this.aliveEnemies().length;this.objective(this.boss.alive?`Vipers left: ${l-1} \xB7 the boss is in the lobby`:`The boss is down \u2014 ${l} left`),l===0&&(this.done(1e4),e.g.current.after(1,()=>e.hud.notify("SUNDOWN CITY IS YOURS","free roam: the city keeps living",6)))}}}}}]}freeRoam(){this.objective("Free roam \u2014 the last Vipers still hold the compounds"),this.ctx.hud.objective=["Free roam","Drive, fight, explore. The last Vipers turn up at the compounds."],this.roamT=30}update(e){if(this.marker?.update(this.ctx.g.time),this.step?.(),!this.current&&(this.roamT-=e)<=0){this.roamT=90;let t=this.ctx.g.pick(this.ctx.world.spots.compounds);if(this.aliveEnemies().length<8)for(let s=0;s<4;s++)this.gang(t.yard[0]+this.ctx.g.rand(-8,8),t.yard[1]+this.ctx.g.rand(-6,6))}}blips(){let e=[];return this.marker&&e.push({x:this.marker.x,z:this.marker.z,color:"#ffc24b",icon:"mission",keep:!0}),this.convoyBlip&&e.push({x:this.convoyBlip[0],z:this.convoyBlip[1],color:"#ffc24b",icon:"mission",keep:!0}),e}},ss=class{constructor(e){this.ctx=e,this.level=0,this.coolT=0,this.spawnT=0,this.seen=!1,this.units=[]}add(e,t){let s=this.level;this.level=Math.min(5,Math.max(this.level,0)+e),Math.floor(this.level)>Math.floor(s)&&this.ctx.hud.killFeed(`heat ${"\u2605".repeat(Math.floor(this.level))} \u2014 ${t}`,"#ffd24b"),this.coolT=0}get stars(){return Math.floor(this.level)}update(e){let t=this.ctx,s=t.player,i=this.stars;if(this.seen=t.npcs.some(n=>n.alive&&n.team==="police"&&n.target===s.e&&n.visible),i===0){t.audio.siren(!1),this.units=this.units.filter(n=>n.e.alive);return}this.seen?this.coolT=0:(this.coolT+=e,this.coolT>10+i*4&&(this.level=Math.max(0,this.level-1),this.coolT=0,t.hud.killFeed(this.stars?`heat down to ${"\u2605".repeat(this.stars)}`:"you lost the police","#8bf59a"))),this.spawnT-=e,this.units=this.units.filter(n=>n.e.alive&&!n.wrecked);let a=t.npcs.filter(n=>n.alive&&n.team==="police").length;if(this.spawnT<=0&&this.units.length<Math.min(4,i)&&a<i*3){this.spawnT=Math.max(5,14-i*2);let n=t.spawnPoliceCar();n&&this.units.push(n)}for(let n of this.units)if(n.ai?.arrived&&!n.unloaded&&Math.abs(n.speed)<2){n.unloaded=!0;let[r,l]=n.fwd,c=i>=3?3:2;for(let u=0;u<c;u++){let d=new Re(t,"police",n.x+-l*(2.2+u*.6)*(u%2?-1:1),n.z+r*(2.2+u*.6)*(u%2?-1:1),{weapon:i>=3?"rifle":u===0?"shotgun":"pistol",alert:!0,armor:i>=3?60:20});d.target=s.e,d.state="engage",t.npcs.push(d)}n.unseat(),n.ai=null}let o=this.units.find(n=>Math.hypot(n.x-s.e.x,n.z-s.e.z)<150);t.audio.siren(!!o,o?[o.x,0,o.z]:null),t.audio.heat=i}},is=class{constructor(e){this.ctx=e,this.civT=0,this.carT=0,this.civTarget=22,this.parked=!1}outOfView(e,t){let s=this.ctx.g.three.camera,i=new U.Vector3;s.getWorldDirection(i);let a=e-s.position.x,o=t-s.position.z,n=Math.hypot(a,o);return(a*i.x+o*i.z)/(n||1)<.35||n>140}update(e){let t=this.ctx,s=t.player,i=t.world,a=t.g;if(!this.parked){this.parked=!0;for(let[o,n,r]of i.parking)a.chance(.72)&&t.vehicles.spawn(a.pick(["sedan","sedan","suv","van"]),o+2+a.rand(-.35,.35),n+a.rand(-.25,.25),r+a.rand(-.06,.06)+(a.chance(.3)?Math.PI:0))}if(this.civT-=e,this.civT<=0){this.civT=.7;let o=t.npcs.filter(n=>n.role==="civ"&&n.alive);for(let n of o)Math.hypot(n.e.x-s.e.x,n.e.z-s.e.z)>170&&(n.e.die("despawn"),n.despawned=!0,n.person.group.removeFromParent());if(o.length<this.civTarget){let n=i.sidewalkLoops.filter(p=>Math.hypot((p[0][0]+p[2][0])/2-s.e.x,(p[0][1]+p[2][1])/2-s.e.z)<140),r=n.length?a.pick(n):null,l=a.int(0,3),c=(l+1)%4,u=a.rand(),d=r?[r[l][0]+(r[c][0]-r[l][0])*u,r[l][1]+(r[c][1]-r[l][1])*u]:[1e9,1e9],f=Math.hypot(d[0]-s.e.x,d[1]-s.e.z);if(r&&f>35&&f<140&&(this.outOfView(d[0],d[1])||f>70)){let p=new Re(t,"civ",d[0],d[1],{loop:r});p.loopI=a.int(0,3),p.dir=a.chance(.5)?1:-1,t.npcs.push(p)}}}if(this.carT-=e,this.carT<=0){this.carT=.8;for(let n of t.vehicles.list)n.npcDriver&&n.driver&&Math.hypot(n.x-s.e.x,n.z-s.e.z)>240&&n.remove();t.vehicles.list.filter(n=>n.npcDriver&&n.driver).length<t.vehicles.trafficTarget&&t.vehicles.spawnTraffic([s.e.x,s.e.z],70,200,(n,r)=>!this.outOfView(n,r))}Math.random()<e&&(t.npcs=t.npcs.filter(o=>o.alive||o.deadT<31&&!o.despawned))}};function Fi(h){let e=h.player,t=h.g;for(let s=0;s<20;s++){let i=t.int(0,G),a=t.int(0,G),o=N(i),n=N(a),r=Math.hypot(o-e.e.x,n-e.e.z);if(r>70&&r<170&&h.population.outOfView(o,n))return[o,n]}return null}var Gi="sundown-city:save",$s="sundown-city:settings",q={quality:"auto",sens:1.6,volume:.8,invert:!1,difficulty:1,ads:!0},yt=new URLSearchParams(location.search),O=ia({title:"SUNDOWN CITY",mode:"3d",preset:"custom",bloom:!1,floor:!1,world:[700,700],titleScreen:!1,adaptive:q.quality==="auto"?{lowerAbove:30,raiseBelow:19}:!1,quality:q.quality==="auto"?"auto":["low","medium","high","high"][+q.quality],howto:["Move [W][A][S][D] \xB7 look with the mouse \xB7 [Click] shoot \xB7 [Right-click] aim","[Shift] sprint \xB7 [Space] jump / handbrake \xB7 [C] crouch \xB7 [R] reload","[1]\u2013[6] weapons \xB7 [G] grenade \xB7 [F] cars, bikes, locker","[Esc] pause and settings"]}),X=O.input;X.bind("fire",["mouse:0","pad:7"],{replace:!0});X.bind("aim",["mouse:2","pad:6"]);X.bind("jump",["Space","pad:0"],{replace:!0});X.bind("sprint",["ShiftLeft","ShiftRight","pad:10"]);X.bind("crouch",["KeyC","ControlLeft","pad:11"]);X.bind("reload",["KeyR","pad:2"]);X.bind("interact",["KeyF","KeyE","pad:3"]);X.bind("grenade",["KeyG","pad:5"]);X.bind("next",["pad:15"]);X.bind("prev",["pad:14","pad:4"]);X.bind("swap",["KeyQ"]);for(let h=1;h<=6;h++)X.bind("w"+h,["Digit"+h]);X.wantsAimStick=!0;O.scene("play",h=>{h.camera.manual();let e=new Jt(O.root);e.loading(.05,"pouring the roads");let t=O.three,s={g:O,hud:e,audio:new Gt,npcs:[],coverTaken:new Map,difficulty:q.difficulty,ready:!1,inMenu:!0};window.__city=s,Ui.badge(O.root),h.after(.05,async()=>{q={...q,...await Os($s,{}).catch(()=>null)??{}},_e.configure({game:"sundown-city",online:q.ads!==!1,local:q.adsLocal!==!1}),_e.inventory(Zs),await _e.start();let i=new Ct(t.scene,t.renderer);s.sky=i,yt.has("hour")&&(i.hour=+yt.get("hour"));let a=new _t(O,i);s.pipe=a,s.world=new zt(O,h,Js(2026),i),i.hills=s.world.hills,a.onQuality(n=>{s.world.setView(ut[n]),ye.uDetail.value=n>=1?1:0,Pi(n),O.three.cullDistance=Math.min(200,ut[n]*.75),s.lightsQ?.(n),O.three.shadowEvery(n<=1?1/0:0),i.setCached(n<=1,()=>O.three.refreshShadows()),O.three.refreshShadows()}),O.three.camera.layers.enable(1),e.buildMap(s.world),s.fx=new Ut(O,h),s.vehicles=new Xt(s),s.combat=new Bt(s),s.pickups=new es(s);let o=s.world.spots.safehouse;s.player=new Zt(s,o.door[0],o.door[1]-3),s.player.yaw=Math.PI/2,s.missions=new ts(s),s.heat=new ss(s),s.population=new is(s),aa(s),s.world.pickupSpots.forEach((n,r)=>s.pickups.spawn(["armor","health","ammo"][r%3],n[0],n[1],{respawn:120})),la(s),Xs(s),s.ready=!0,e.loading(1),s.saved=null,Promise.all([Os(Gi,null),Os($s,{})]).then(([n,r])=>{s.saved=n,q={...q,...r??{}},Xs(s),Ys(s)}),yt.has("autostart")&&setTimeout(()=>qs(s,!1),300)}),h.on("tick",i=>{if(!s.ready)return;let{player:a}=s;s.combat.update(i),s.inMenu?a.person.animate(i,{speed:0,fwd:1,side:0}):a.update(i),s.vehicles.update(i,a.vehicle);let o=a.e.x,n=a.e.z;for(let r of s.npcs)r.role==="civ"&&r.alive&&Math.hypot(r.e.x-o,r.e.z-n)>90&&Math.random()<.5||r.update(i);s.inMenu||(s.missions.update(i),s.heat.update(i)),s.population.update(i),s.pickups.update(i,a),a.dead&&a.deadT>4.2&&!s.respawning&&na(s)})});function aa(h){let{g:e,hud:t}=h,s=h.heat;h.noise=(o,n,r)=>{for(let l of h.npcs)l.alive&&Math.hypot(l.e.x-o[0],l.e.z-o[2])<n&&l.hear(o,r);r===h.player.e&&s.stars===0&&h.npcs.find(c=>c.alive&&c.team==="police"&&Math.hypot(c.e.x-o[0],c.e.z-o[2])<45)&&s.add(1,"shots fired near police")},h.whiz=(o,n,r,l)=>{if(l===h.player.e)for(let c of h.npcs){if(!c.alive)continue;let u=c.e.x-o[0],d=c.e.z-o[2],f=u*n[0]+d*n[2];if(f<0||f>r+2)continue;let p=o[0]+n[0]*f-c.e.x,g=o[2]+n[2]*f-c.e.z;Math.hypot(p,g)<3&&c.hear([c.e.x,c.e.y,c.e.z],l)}},h.shake=(o,n)=>{let r=Math.hypot(o[0]-h.player.e.x,o[2]-h.player.e.z);h.player.shake=Math.max(h.player.shake??0,n*Math.max(0,1-r/60))},h.onKill=(o,n,r)=>{let l=o.data.npc;if(!l)return;if(n===h.player.e){let u=r?.head?" \xB7 head shot":"";if(l.team==="gang"){let d=l.person.look===ne.gangBoss?2e3:100;h.player.cash+=d,t.killFeed((d>100?"Viper boss down":"Viper down")+u+` \xB7 +${d}`,"#ff8a6a")}else l.team==="police"?(s.add(1,"an officer is down"),t.killFeed("officer down"+u,"#7fb2ff")):(s.add(1,"a civilian was killed"),t.killFeed("civilian killed","#ff4d4d"))}if(l.team!=="civ"){let u=e.rand(),d=o.x+e.rand(-.6,.6),f=o.z+e.rand(-.6,.6);u<.3&&l.weapon?h.pickups.spawn(l.weapon.id,d,f,{amount:l.weapon.mag*2,life:60,y:o.y-.9}):u<.55?h.pickups.spawn("ammo",d,f,{life:60,y:o.y-.9}):u<.68&&h.pickups.spawn("armor",d,f,{life:60,y:o.y-.9})}},h.onVehicleWrecked=(o,n)=>{n===h.player.e&&o.type==="police"&&s.add(1,"a police car destroyed"),n===h.player.e&&(h.player.cash+=o.type==="armored"?500:0)},h.onCarjack=(o,n)=>{if(!n)return;let[r,l]=o.fwd,c=new Re(h,o.type==="police"?"police":"civ",o.x+l*2.2,o.z-r*2.2,{look:n.look,weapon:o.type==="police"?"pistol":null});c.state=o.type==="police"?"engage":"flee",c.fleeFrom=[o.x,o.z],h.npcs.push(c),o.type==="police"?s.add(2,"a police car stolen"):h.noise([o.x,1,o.z],15,h.player.e)},h.useLocker=()=>{let o=h.player;o.owned.has("rifle")||o.give("rifle",120);for(let n of o.owned){let r=K[n];o.ammo[n].reserve=Math.max(o.ammo[n].reserve,r.reserve)}o.owned.has("grenade")?o.ammo.grenade.reserve=Math.max(o.ammo.grenade.reserve,3):o.give("grenade",3),o.e.hp=o.e.maxHp,o.e.data.armor=Math.max(o.armor,50),t.killFeed("locker: ammo, health and armour \xB7 game saved","#ffc24b"),h.audio.reload("rifle"),h.save()},h.onPlayerDown=()=>{e.slowmo(.3,2.5),t.killFeed("you went down","#ff4d4d")},h.spawnPoliceCar=()=>{let o=Fi(h);if(!o)return null;let n=h.player,r=h.vehicles.spawn("police",o[0],o[1],Math.atan2(n.e.z-o[1],n.e.x-o[0]));return r.seat(new ie(ne.police)),r.siren=!0,r.ai={mode:"chase",target:()=>[n.e.x,n.e.z],speed:22+s.stars*2,stopAt:16},r},h.save=()=>{let o=h.player;Ii(Gi,{mission:h.missions.index,owned:[...o.owned],ammo:o.ammo,cash:o.cash,armor:o.armor,hour:h.sky.hour})},e.on("pause",()=>{h.inMenu||(e.ui.hideCard(),Ks(h))}),e.on("resume",()=>{h.inMenu||t.closeMenu()}),document.addEventListener("pointerlockchange",()=>{!document.pointerLockElement&&e.state==="play"&&!h.inMenu&&!X.isTouch&&e.pause()});let i=()=>{!h.inMenu&&e.state==="play"&&!X.locked&&X.lockPointer()};e.root.addEventListener("mousedown",i);let a=!1;document.addEventListener("pointerlockerror",()=>{a||(a=!0,t.killFeed("click once to capture the mouse","#bfe3ff"))})}function qs(h,e){let{player:t,hud:s}=h;h.inMenu=!1,s.closeMenu(),h.audio.start(),X.lockPointer();let i=0;if(e&&h.saved){let a=h.saved;i=a.mission??0;for(let o of a.owned??[])t.owned.add(o);Object.assign(t.ammo,a.ammo??{}),t.cash=a.cash??0,t.e.data.armor=a.armor??0,a.hour!==void 0&&(h.sky.hour=a.hour),t.owned.has("rifle")&&t.equip("rifle")}yt.has("mission")&&(i=+yt.get("mission")),h.missions.start(i)}function na(h){h.respawning=!0;let{player:e,world:t,hud:s}=h,i=t.spots.safehouse;e.cash=Math.floor(e.cash*.9),h.heat.level=0,e.respawn(i.inside),s.killFeed("back at the safehouse (\u221210 % cash)","#ffc24b"),h.respawning=!1}function Ys(h){let e=[];h.saved&&e.push({label:"Continue",go:()=>qs(h,!0)}),e.push({label:h.saved?"New game":"Play",go:()=>qs(h,!1)}),e.push({label:"Stream and record",go:()=>Bi(h,()=>Ys(h))}),e.push({label:"Settings",go:()=>Ni(h,()=>Ys(h))}),e.push({label:"Full screen",go:()=>{document.documentElement.requestFullscreen?.().catch(()=>{})}}),h.hud.menu({items:e})}function Ks(h){h.hud.menu({items:[{label:"Resume",go:()=>{O.resume(),X.lockPointer()}},{label:"Stream and record",go:()=>Bi(h,()=>Ks(h))},{label:"Settings",go:()=>Ni(h,()=>Ks(h))},{label:"Save",go:()=>{h.save(),h.hud.killFeed("game saved","#ffc24b")}},{label:"Full screen",go:()=>{document.documentElement.requestFullscreen?.().catch(()=>{})}}]})}function Ni(h,e){h.hud.settings(q,t=>{q={...q,...t},Xs(h),_e.setOnline(q.ads!==!1),_e.setLocal(q.adsLocal!==!1),Ii($s,q)},e,ra())}function ra(){let h=_e.status(),e=h.audience,t=e.country??e.regions[0]??"not known";return`${h.campaigns.length?`Advertisers now: ${h.campaigns.map(i=>`${i.advertiser}${i.placements?` (${i.placements.join(", ")})`:` (${i.share}%)`}`).join(", ")}. The rest of the space carries Datavera.io, KimiLM, KimiOS and SemaFacts.`:"The billboards and minibuses carry Datavera.io, KimiLM, KimiOS and SemaFacts."} When online, the game fetches the list of advertisers; the adverts last fetched stay, with their pictures, until the next time it is online. `+(h.local?`Adverts can be meant for a region or a language: this computer works out its own (region: ${t}, from the time zone of its clock) and chooses. `:"")+"Nothing about you is sent."}function Bi(h,e){h.hud.closeMenu(),Ui.panel(O.root,{onClose:e})}function Xs(h){let e=h.player;e.sens=.0015*q.sens,e.invertY=q.invert,h.audio.volume=q.volume,h.difficulty=q.difficulty,q.quality==="auto"?O.opts.adaptive={lowerAbove:30,raiseBelow:19}:(O.opts.adaptive=!1,O.three.setQuality(+q.quality))}function la(h){let e=O.three.scene,t=[],s=[];for(let r=0;r<6;r++){let l=new ke.PointLight(16763274,0,18,1.8);e.add(l),t.push(l)}for(let r=0;r<4;r++){let l=new ke.PointLight(16773336,0,16,1.6);e.add(l),s.push(l)}h.lightsQ=r=>{let l=[0,2,4,6][r],c=[1,1,3,4][r];h.fx?.setQuality(r),i.visible=r>=1,t.forEach((u,d)=>u.visible=d<l),s.forEach((u,d)=>u.visible=d<c)};let i=new ke.SpotLight(16773840,0,60,.5,.5,1.4);e.add(i,i.target),h.lightsQ(O.three.quality??1);let a=0,o=O.three.camera,n={a:.6};h.pipe.beforeRender=r=>{let{player:l,sky:c,world:u,hud:d,fx:f}=h,p=new ke.Vector3(l.e.x,0,l.e.z);if(c.update(O.state==="paused"?0:r,h.inMenu?new ke.Vector3(u.spots.plaza[0],0,u.spots.plaza[1]):p),!h.inMenu&&O.state==="play"&&u.adSlots&&_e.measure(r,o,u.adSlots,220),h.inMenu){n.a+=r*.04;let[w,E]=u.spots.plaza;o.position.set(w+Math.cos(n.a)*85,34,E+Math.sin(n.a)*85),o.lookAt(w,8,E),o.fov=55,o.updateProjectionMatrix(),h.audio.setListener(o.position.x,o.position.y,o.position.z,0)}else l.camera(r);f.update(r,O.time);let g=u.indoors(o.position.x,o.position.z),v=h.insideK??=0;if(h.insideK=v+((g&&o.position.y<g.h?1:0)-v)*Math.min(1,r*4),c.hemi.intensity*=1-.7*h.insideK,O.three.scene.environmentIntensity=(.14+.34*(1-c.night))*(1-.75*h.insideK),O.three.renderer.toneMappingExposure*=1-.25*h.insideK,a-=r,a<=0){a=.4;let w=o.position;u.lampLights.map(y=>[y,(y[0]-w.x)**2+(y[2]-w.z)**2]).sort((y,R)=>y[1]-R[1]).slice(0,t.length).forEach(([y],R)=>t[R].position.set(y[0],y[1],y[2]));let S=[];for(let y of u.interiors)if(Math.hypot((y.x0+y.x1)/2-l.e.x,(y.z0+y.z1)/2-l.e.z)<40)for(let k of y.lamps)S.push([k,Math.hypot(k[0]-l.e.x,k[2]-l.e.z)]);S.sort((y,R)=>y[1]-R[1]),s.forEach((y,R)=>{let k=S[R];k?(y.position.set(k[0][0],k[0][1],k[0][2]),y.intensity=2.6+2*h.sky.night):y.intensity=0})}for(let w of t)w.intensity=c.night*22;h.vehicles.drawWheels(),h.world.cullDetail(o),ha(h,l);let m=f.contact;m.begin();for(let w of h.vehicles.list)!w.e.alive||!w.mesh.root.visible||m.add(w.x,w.groundY,w.z,w.T.len*1.15,w.T.wid*1.35,w.e.rot);let x=(O.three.cullDistance||160)**2;for(let w of h.npcs){if(!w.alive&&!w.person?.group?.parent||!w.person?.group?.visible||w.vehicle)continue;let E=w.e.x-o.position.x,S=w.e.z-o.position.z;E*E+S*S>x||m.add(w.e.x,w.e.y-.9,w.e.z,1,1,0)}!l.vehicle&&!l.dead&&m.add(l.e.x,l.e.y-.9,l.e.z,1,1,0),m.end();let b=l.vehicle;if(b&&c.night>.25){let[w,E]=b.fwd;i.position.set(b.x+w*b.T.len*.5,b.groundY+.8,b.z+E*b.T.len*.5),i.target.position.set(b.x+w*30,0,b.z+E*30),i.intensity=160*c.night}else i.intensity=0;for(let w of h.npcs)w.alive&&(w.person.group.visible=Math.hypot(w.e.x-o.position.x,w.e.z-o.position.z)<160);h.pipe.hurt=Math.max(l.hurtFlash*.8,l.e.hp<30?.55:0),h.audio.update();let M=[{x:u.spots.safehouse.door[0],z:u.spots.safehouse.door[1],color:"#fff",icon:"home",keep:!0},...h.missions.blips()];for(let w of h.npcs)!w.alive||w.team==="civ"||(w.state==="engage"||w.state==="cover"||h.missions.enemies.includes(w))&&M.push({x:w.e.x,z:w.e.z,color:w.team==="police"?"#4b8bff":"#ff4040"});for(let w of h.heat.units)M.push({x:w.x,z:w.z,color:"#4b8bff",size:5});d.update(r,{player:l,heat:h.heat.stars,seen:h.heat.seen,time:c.timeText,yaw:h.inMenu?n.a:l.yaw,blips:M,hide:h.inMenu})}}O.start("play");var js=!1,Ws=null,wt=null,bt;function ha(h,e){let t=!!e.vehicle&&!h.inMenu&&h.g.state==="play";if(t!==js){if(js=t,!t){Ws?.stop(),Ws=null,wt?.stop(),wt=null;return}wt=_i.music({style:"drive",intensity:.5}),bt===void 0?(bt=null,oa.music("upbeat instrumental city driving music, funk bass, bright synths, 110 bpm",{seconds:90}).then(s=>{bt=s})):bt&&_i.track(bt,{volume:.7}).then(s=>{js?(wt?.stop(),wt=null,Ws=s):s?.stop()})}}if(new URLSearchParams(location.search).has("bench")){let h=e=>new Promise(t=>setTimeout(t,e));(async()=>{for(;!(window.__city&&window.__city.ready&&!window.__city.inMenu);)await h(500);let e=window.__city,t=e.g.three,s=e.player,i=e.world.spots.plaza;e.g.opts.adaptive=!1;let a=[["street",7.5,-40,Math.PI/2],["plaza",i[0]-30,i[1]-24,.65]],o=[];for(let r of[0,1,2,3]){t.setQuality(r);for(let[l,c,u,d]of a){s.e.x=s.e.ox=c,s.e.z=s.e.oz=u,s.yaw=d,s.pitch=0,await h(3e3);let f=0,p=!0,g=()=>{p&&(f++,requestAnimationFrame(g))};requestAnimationFrame(g);let v=performance.now();await h(4e3),p=!1;let m=e.g.report().render;o.push({quality:r,view:l,ms:Math.round((performance.now()-v)/f),gpuMs:m.gpuMs,cpuDrawMs:m.submitMs,drawCalls:m.drawCalls,triangles:m.triangles})}}window.__bench=o,console.log("bench",JSON.stringify(o));let n=document.createElement("pre");n.style.cssText="position:fixed;inset:10% 15%;z-index:99;background:#0b0f16ee;color:#e8eef5;font:13px/1.5 ui-monospace,monospace;padding:18px;border-radius:12px;overflow:auto;user-select:text",n.textContent=`Sundown City benchmark (copy this)

quality view    ms/frame  gpu ms  cpu draw ms  draws  triangles
`+o.map(r=>`${String(r.quality).padEnd(8)}${r.view.padEnd(8)}${String(r.ms).padStart(8)}  ${String(r.gpuMs??"n/a").padStart(6)}  ${String(r.cpuDrawMs).padStart(11)}  ${String(r.drawCalls).padStart(5)}  ${String(r.triangles).padStart(9)}`).join(`
`)+`

webgpu: ${e.g.report().render.webgpu}  screen: ${innerWidth}\xD7${innerHeight} at ${devicePixelRatio}\xD7`,document.body.appendChild(n)})()}
