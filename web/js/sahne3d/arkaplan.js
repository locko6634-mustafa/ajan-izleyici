// Arka plan (Vault Galaksi backdrop.js uyarlaması): uzak kabukta soluk duman, sonsuz uzaklıkta toz,
// orta mesafede yanıp sönen yıldız tozu (derinlik ve paralaks için) ve atmosfer için 3 soluk kuyruklu yıldız.

import * as THREE from "three";
import { rng, toplamali } from "./ortak.js";

function dumanDokusu(tohum, boyut = 256) {
  const r = rng(tohum);
  const oktavlar = [4, 8, 16, 32, 64].map((n) => {
    const g = new Float32Array(n * n);
    for (let i = 0; i < g.length; i += 1) g[i] = r();
    return { n, g };
  });
  const ornek = ({ n, g }, x, y) => {
    const fx = x * n;
    const fy = y * n;
    const x0 = Math.floor(fx);
    const y0 = Math.floor(fy);
    let tx = fx - x0;
    let ty = fy - y0;
    tx = tx * tx * (3 - 2 * tx);
    ty = ty * ty * (3 - 2 * ty);
    const x1 = (x0 + 1) % n;
    const y1 = (y0 + 1) % n;
    const xa = x0 % n;
    const ya = y0 % n;
    const a = g[ya * n + xa];
    const b = g[ya * n + x1];
    const c = g[y1 * n + xa];
    const d = g[y1 * n + x1];
    const ust = a + (b - a) * tx;
    const alt = c + (d - c) * tx;
    return ust + (alt - ust) * ty;
  };
  const tuval = document.createElement("canvas");
  tuval.width = tuval.height = boyut;
  const ctx = tuval.getContext("2d");
  const img = ctx.createImageData(boyut, boyut);
  for (let y = 0; y < boyut; y += 1) {
    for (let x = 0; x < boyut; x += 1) {
      const u = x / boyut;
      const v = y / boyut;
      let s = 0;
      let a = 0.5;
      for (const o of oktavlar) {
        s += a * ornek(o, u, v);
        a *= 0.5;
      }
      const dx = u - 0.5;
      const dy = v - 0.5;
      const kenar = Math.max(0, 1 - Math.sqrt(dx * dx + dy * dy) * 2);
      const m = kenar * kenar * (3 - 2 * kenar);
      let c = Math.max(0, Math.min(1, (s - 0.38) / 0.34));
      c = c * c * (3 - 2 * c);
      const i = (y * boyut + x) * 4;
      img.data[i] = img.data[i + 1] = img.data[i + 2] = 255;
      img.data[i + 3] = Math.round(c * m * 255);
    }
  }
  ctx.putImageData(img, 0, 0);
  const doku = new THREE.CanvasTexture(tuval);
  doku.colorSpace = THREE.NoColorSpace;
  doku.minFilter = THREE.LinearFilter;
  doku.generateMipmaps = false;
  return doku;
}

const TOZ_VS = /* glsl */ `
attribute float aBoyut;
attribute float aParlak;
attribute float aFaz;
attribute float aCivi;
uniform float uZaman, uPR, uSolma, uKirp;
varying float vA;
varying float vCivi;
void main() {
  vec4 mv = modelViewMatrix * vec4(position, 1.0);
  gl_Position = projectionMatrix * mv;
  float att = clamp(330.0 / max(1.0, -mv.z), 0.8, 1.7);
  float tw = 1.0 + uKirp * 0.28 * sin(uZaman * (0.6 + fract(aFaz * 7.13) * 1.6) + aFaz * 37.0);
  vA = aParlak * tw * uSolma;
  vCivi = aCivi;
  gl_PointSize = aBoyut * att * uPR;
}`;

const TOZ_FS = /* glsl */ `
varying float vA;
varying float vCivi;
void main() {
  vec2 p = gl_PointCoord * 2.0 - 1.0;
  float d2 = dot(p, p);
  if (d2 > 1.0) discard;
  float k = vCivi > 0.5 ? 70.0 : 16.0;
  float core = exp(-d2 * k) * 1.25;
  float halo = exp(-d2 * (vCivi > 0.5 ? 14.0 : 4.5)) * 0.3;
  float sp = 0.0;
  if (vCivi > 0.5) {
    float ax = abs(p.x), ay = abs(p.y);
    sp = (exp(-ay * 55.0) * exp(-ax * 3.2) + exp(-ax * 55.0) * exp(-ay * 3.2)) * 0.55;
  }
  float a = (core + halo + sp) * (1.0 - d2) * vA;
  gl_FragColor = vec4(vec3(1.0, 0.965, 0.92) * a, a);
}`;

export function arkaplanKur(R) {
  // --- duman: 1700 yarıçaplı kabukta 20 büyük sprite, yönsel yoğunluk ---
  const dokular = [dumanDokusu("duman-a"), dumanDokusu("duman-b")];
  const duman = new THREE.Group();
  const spritelar = [];
  const KABUK = 1700;
  const N = 20;
  const altin = Math.PI * (3 - Math.sqrt(5));
  for (let i = 0; i < N; i += 1) {
    const y = 1 - (i / (N - 1)) * 2;
    const rr = Math.sqrt(1 - y * y);
    const th = i * altin;
    const dx = Math.cos(th) * rr + (R() - 0.5) * 0.25;
    const dy = y + (R() - 0.5) * 0.25;
    const dz = Math.sin(th) * rr + (R() - 0.5) * 0.25;
    const L = Math.hypot(dx, dy, dz);
    const yog = Math.max(0, 0.5 + 0.5 * Math.sin((dx / L) * 2.1 + (dy / L) * 1.3 + 0.7) * Math.cos((dz / L) * 1.7 - 0.4));
    const mat = new THREE.SpriteMaterial({
      map: dokular[i % 2],
      color: 0xb0b0b0,
      transparent: true,
      opacity: 0,
      depthWrite: false,
      depthTest: false,
      blending: THREE.AdditiveBlending,
      rotation: R() * Math.PI * 2,
    });
    const sp = new THREE.Sprite(mat);
    sp.position.set((dx / L) * KABUK, (dy / L) * KABUK, (dz / L) * KABUK);
    const olcek = 2000 + R() * 1000;
    sp.scale.set(olcek, olcek * (0.75 + R() * 0.4), 1);
    sp.renderOrder = -10;
    sp.frustumCulled = false;
    spritelar.push({ mat, taban: 0.03 + 0.62 * yog * yog, donus: (R() - 0.5) * 0.01 });
    duman.add(sp);
  }

  // --- uzak toz: r = 2000 küre, kamerayı ×0.9 izler (neredeyse sonsuz paralaks) ---
  const nd = 2600;
  const konum = new Float32Array(nd * 3);
  const b = new Float32Array(nd);
  for (let i = 0; i < nd; i += 1) {
    const u = R() * 2 - 1;
    const t = R() * Math.PI * 2;
    const s = Math.sqrt(1 - u * u);
    konum[i * 3] = Math.cos(t) * s * 2000;
    konum[i * 3 + 1] = u * 2000;
    konum[i * 3 + 2] = Math.sin(t) * s * 2000;
    b[i] = 0.12 + 0.45 * Math.pow(R(), 3);
  }
  const uzakGeo = new THREE.BufferGeometry();
  uzakGeo.setAttribute("position", new THREE.BufferAttribute(konum, 3));
  uzakGeo.setAttribute("aB", new THREE.BufferAttribute(b, 1));
  const uzakU = { uPR: { value: 1 }, uSolma: { value: 0 } };
  const uzakMat = toplamali({
    uniforms: uzakU,
    vertexShader: /* glsl */ `
      attribute float aB; uniform float uPR, uSolma; varying float vA;
      void main() {
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        gl_PointSize = (1.2 + aB * 1.5) * uPR;
        vA = aB * uSolma;
      }`,
    fragmentShader: /* glsl */ `
      varying float vA;
      void main() {
        vec2 p = gl_PointCoord * 2.0 - 1.0; float d2 = dot(p, p);
        if (d2 > 1.0) discard;
        float a = exp(-d2 * 3.0) * (1.0 - d2) * vA;
        gl_FragColor = vec4(vec3(a), a);
      }`,
  });
  const uzak = new THREE.Points(uzakGeo, uzakMat);
  uzak.frustumCulled = false;
  uzak.renderOrder = -9;

  // --- yıldız tozu: sistemin çevresinde 260-900 kabuğunda; birkaç çivili parlak yıldız ---
  const ny = 1500;
  const yk = new Float32Array(ny * 3);
  const yBoyut = new Float32Array(ny);
  const yParlak = new Float32Array(ny);
  const yFaz = new Float32Array(ny);
  const yCivi = new Float32Array(ny);
  for (let i = 0; i < ny; i += 1) {
    const u = R() * 2 - 1;
    const t = R() * Math.PI * 2;
    const s = Math.sqrt(1 - u * u);
    const r = 260 + Math.pow(R(), 0.7) * 640;
    yk[i * 3] = Math.cos(t) * s * r;
    yk[i * 3 + 1] = u * r * 0.8;
    yk[i * 3 + 2] = Math.sin(t) * s * r;
    const q = R();
    yParlak[i] = 0.18 + 0.5 * q * q;
    yBoyut[i] = 2.6 + R() * 2.2;
    yFaz[i] = (i * 0.618034) % 1;
    if (i < 26) {
      yCivi[i] = 1;
      yBoyut[i] = 16 + R() * 6;
      yParlak[i] = 0.55 + R() * 0.3;
    }
  }
  const yGeo = new THREE.BufferGeometry();
  yGeo.setAttribute("position", new THREE.BufferAttribute(yk, 3));
  yGeo.setAttribute("aBoyut", new THREE.BufferAttribute(yBoyut, 1));
  yGeo.setAttribute("aParlak", new THREE.BufferAttribute(yParlak, 1));
  yGeo.setAttribute("aFaz", new THREE.BufferAttribute(yFaz, 1));
  yGeo.setAttribute("aCivi", new THREE.BufferAttribute(yCivi, 1));
  const yU = { uZaman: { value: 0 }, uPR: { value: 1 }, uSolma: { value: 0 }, uKirp: { value: 1 } };
  const yMat = toplamali({ uniforms: yU, vertexShader: TOZ_VS, fragmentShader: TOZ_FS });
  const yildiz = new THREE.Points(yGeo, yMat);
  yildiz.frustumCulled = false;
  yildiz.renderOrder = -8;

  return {
    nesneler: [duman, uzak, yildiz],
    guncelle(kamera, dt, zaman, solma, canli) {
      uzak.position.copy(kamera.position).multiplyScalar(0.9);
      for (const s of spritelar) {
        s.mat.opacity = s.taban * solma;
        if (canli) s.mat.rotation += s.donus * dt;
      }
      uzakU.uSolma.value = solma;
      yU.uSolma.value = solma;
      yU.uZaman.value = zaman;
      yU.uKirp.value = canli ? 1 : 0;
    },
    pr(v) {
      uzakU.uPR.value = v;
      yU.uPR.value = v;
    },
    birak() {
      for (const s of spritelar) s.mat.dispose();
      for (const d of dokular) d.dispose();
      uzakGeo.dispose();
      uzakMat.dispose();
      yGeo.dispose();
      yMat.dispose();
    },
  };
}

// --- kuyruklu yıldızlar (Galaksi comets.js; 3 adet, alfa yarıya indirilmiş) ---

const KUYRUK_N = 96;
const TELLER = [[0, 1], [-0.32, 0.45], [0.32, 0.45]];
const YORUNGE_N = 160;

const CIZGI_VS = /* glsl */ `
attribute float aA;
uniform float uSolma;
varying float vA;
void main() {
  vec4 w = modelMatrix * vec4(position, 1.0);
  gl_Position = projectionMatrix * viewMatrix * w;
  vA = aA * uSolma * smoothstep(90.0, 220.0, distance(w.xyz, cameraPosition));
}`;
const CIZGI_FS = /* glsl */ `
varying float vA;
void main() { gl_FragColor = vec4(vec3(1.0, 0.98, 0.95) * vA, vA); }`;

export function kuyrukluKur(R, adet = 3) {
  const liste = [];
  for (let i = 0; i < adet; i += 1) {
    const egim = (0.18 + R() * 1.05) * (R() < 0.5 ? -1 : 1);
    const az = R() * Math.PI * 2;
    const normal = new THREE.Vector3(Math.sin(egim) * Math.cos(az), Math.cos(egim), Math.sin(egim) * Math.sin(az)).normalize();
    const u = new THREE.Vector3(1, 0, 0).cross(normal);
    if (u.lengthSq() < 1e-4) u.set(0, 0, 1).cross(normal);
    u.normalize();
    const v = new THREE.Vector3().crossVectors(normal, u).normalize();
    liste.push({
      u,
      v,
      r: 270 + i * 22 + R() * 20,
      faz: R() * Math.PI * 2,
      hiz: (0.045 + R() * 0.05) * (R() < 0.3 ? -1 : 1),
      yay: 0.55 + R() * 0.55,
    });
  }
  const unif = { uSolma: { value: 0 } };
  const mat = () => toplamali({ uniforms: unif, vertexShader: CIZGI_VS, fragmentShader: CIZGI_FS });

  const parca = adet * (KUYRUK_N - 1) * TELLER.length;
  const kPos = new Float32Array(parca * 6);
  const kA = new Float32Array(parca * 2);
  for (let st = 0; st < TELLER.length; st += 1) {
    for (let c = 0; c < adet; c += 1) {
      for (let k = 0; k < KUYRUK_N - 1; k += 1) {
        const s0 = k / (KUYRUK_N - 1);
        const s1 = (k + 1) / (KUYRUK_N - 1);
        const i = ((st * adet + c) * (KUYRUK_N - 1) + k) * 2;
        const w0 = st === 0 ? 1 : Math.pow(1 - s0, 3);
        const w1 = st === 0 ? 1 : Math.pow(1 - s1, 3);
        kA[i] = TELLER[st][1] * w0 * Math.pow(1 - s0, 1.8);
        kA[i + 1] = TELLER[st][1] * w1 * Math.pow(1 - s1, 1.8);
      }
    }
  }
  const kGeo = new THREE.BufferGeometry();
  const kAttr = new THREE.BufferAttribute(kPos, 3);
  kAttr.setUsage(THREE.DynamicDrawUsage);
  kGeo.setAttribute("position", kAttr);
  kGeo.setAttribute("aA", new THREE.BufferAttribute(kA, 1));
  const kuyruk = new THREE.LineSegments(kGeo, mat());
  kuyruk.frustumCulled = false;
  kuyruk.renderOrder = 6;

  const oPos = new Float32Array(adet * YORUNGE_N * 6);
  const oA = new Float32Array(adet * YORUNGE_N * 2);
  let o = 0;
  for (const cm of liste) {
    for (let k = 0; k < YORUNGE_N; k += 1) {
      for (const kk of [k, k + 1]) {
        const a = (kk / YORUNGE_N) * Math.PI * 2;
        oPos[o * 3] = (cm.u.x * Math.cos(a) + cm.v.x * Math.sin(a)) * cm.r;
        oPos[o * 3 + 1] = (cm.u.y * Math.cos(a) + cm.v.y * Math.sin(a)) * cm.r;
        oPos[o * 3 + 2] = (cm.u.z * Math.cos(a) + cm.v.z * Math.sin(a)) * cm.r;
        oA[o] = 0.014;
        o += 1;
      }
    }
  }
  const oGeo = new THREE.BufferGeometry();
  oGeo.setAttribute("position", new THREE.BufferAttribute(oPos, 3));
  oGeo.setAttribute("aA", new THREE.BufferAttribute(oA, 1));
  const yorunge = new THREE.LineSegments(oGeo, mat());
  yorunge.frustumCulled = false;
  yorunge.renderOrder = 1;

  const bPos = new Float32Array(adet * 3);
  const bGeo = new THREE.BufferGeometry();
  const bAttr = new THREE.BufferAttribute(bPos, 3);
  bAttr.setUsage(THREE.DynamicDrawUsage);
  bGeo.setAttribute("position", bAttr);
  const bU = { uSolma: unif.uSolma, uPR: { value: 1 } };
  const bMat = toplamali({
    uniforms: bU,
    vertexShader: /* glsl */ `
      uniform float uPR;
      varying float vN;
      void main() {
        vec4 w = modelMatrix * vec4(position, 1.0);
        gl_Position = projectionMatrix * viewMatrix * w;
        vN = smoothstep(90.0, 220.0, distance(w.xyz, cameraPosition));
        gl_PointSize = 9.0 * uPR;
      }`,
    fragmentShader: /* glsl */ `
      uniform float uSolma;
      varying float vN;
      void main() {
        vec2 p = gl_PointCoord * 2.0 - 1.0; float d2 = dot(p, p);
        if (d2 > 1.0) discard;
        float a = (exp(-d2 * 22.0) + exp(-d2 * 5.0) * 0.25) * (1.0 - d2) * uSolma * vN;
        gl_FragColor = vec4(vec3(1.0, 0.98, 0.95) * a, a);
      }`,
  });
  const bas = new THREE.Points(bGeo, bMat);
  bas.frustumCulled = false;
  bas.renderOrder = 7;

  const grup = new THREE.Group();
  grup.add(yorunge, kuyruk, bas);

  function nokta(cm, a, cikti, i, dr = 0) {
    const c = Math.cos(a);
    const s = Math.sin(a);
    const rr = cm.r + dr;
    cikti[i] = (cm.u.x * c + cm.v.x * s) * rr;
    cikti[i + 1] = (cm.u.y * c + cm.v.y * s) * rr;
    cikti[i + 2] = (cm.u.z * c + cm.v.z * s) * rr;
  }

  return {
    grup,
    guncelle(zaman, solma, pr) {
      unif.uSolma.value = solma * 0.5;
      bU.uPR.value = pr;
      for (let c = 0; c < adet; c += 1) {
        const cm = liste[c];
        const ba = cm.faz + cm.hiz * zaman;
        const yon = Math.sign(cm.hiz);
        nokta(cm, ba, bPos, c * 3);
        for (let st = 0; st < TELLER.length; st += 1) {
          const dr = TELLER[st][0];
          for (let k = 0; k < KUYRUK_N - 1; k += 1) {
            const i = ((st * adet + c) * (KUYRUK_N - 1) + k) * 6;
            nokta(cm, ba - yon * cm.yay * (k / (KUYRUK_N - 1)), kPos, i, dr);
            nokta(cm, ba - yon * cm.yay * ((k + 1) / (KUYRUK_N - 1)), kPos, i + 3, dr);
          }
        }
      }
      kAttr.needsUpdate = true;
      bAttr.needsUpdate = true;
    },
    birak() {
      kGeo.dispose();
      oGeo.dispose();
      bGeo.dispose();
      kuyruk.material.dispose();
      yorunge.material.dispose();
      bMat.dispose();
    },
  };
}
