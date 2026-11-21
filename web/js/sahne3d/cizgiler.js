// Çizgiler: yörünge halkaları, şeften gezegene ışık atımları ve QA bağlantıları.
// Hepsi toplamalı LineSegments/Points; tamponlar sabit kapasiteli, döngüde ayırma yok.

import * as THREE from "three";
import { toplamali, easeOut } from "./ortak.js";

const YORUNGE_N = 160;

const CIZGI_VS = /* glsl */ `
attribute vec3 aRenk;
attribute float aA;
uniform float uSolma;
varying vec3 vRenk;
varying float vA;
void main() {
  vec4 w = modelMatrix * vec4(position, 1.0);
  gl_Position = projectionMatrix * viewMatrix * w;
  vRenk = aRenk;
  vA = aA * uSolma * smoothstep(40.0, 120.0, distance(w.xyz, cameraPosition));
}`;
const CIZGI_FS = /* glsl */ `
varying vec3 vRenk;
varying float vA;
void main() { gl_FragColor = vec4(vRenk * vA, vA); }`;

function dinamik(geo, ad, dizi, boyut) {
  const a = new THREE.BufferAttribute(dizi, boyut);
  a.setUsage(THREE.DynamicDrawUsage);
  geo.setAttribute(ad, a);
  return a;
}

// ---------- yörüngeler ----------

export function yorungelerKur(kapasite = 64) {
  const u = { uSolma: { value: 0 } };
  const mat = toplamali({ uniforms: u, vertexShader: CIZGI_VS, fragmentShader: CIZGI_FS });
  const grup = new THREE.Group();
  let geo = null;
  let cizgi = null;
  let kap = 0;
  let pos;
  let renk;
  let alfa;
  let aPos;
  let aRenk;
  let aAlfa;

  function kur(n) {
    if (cizgi) {
      grup.remove(cizgi);
      geo.dispose();
    }
    kap = n;
    const v = n * YORUNGE_N * 2;
    pos = new Float32Array(v * 3);
    renk = new Float32Array(v * 3);
    alfa = new Float32Array(v);
    geo = new THREE.BufferGeometry();
    aPos = dinamik(geo, "position", pos, 3);
    aRenk = dinamik(geo, "aRenk", renk, 3);
    aAlfa = dinamik(geo, "aA", alfa, 1);
    geo.setDrawRange(0, 0);
    cizgi = new THREE.LineSegments(geo, mat);
    cizgi.frustumCulled = false;
    cizgi.renderOrder = 1;
    grup.add(cizgi);
  }
  kur(kapasite);

  return {
    grup,
    u,
    /** Gezegenin halkasını yazar (yarıçap ya da eğim değişince). */
    halka(i, g) {
      if (i >= kap) kur(Math.max(i + 1, kap * 2));
      let o = i * YORUNGE_N * 2 * 3;
      for (let k = 0; k < YORUNGE_N; k += 1) {
        for (const kk of [k, k + 1]) {
          const a = (kk / YORUNGE_N) * Math.PI * 2;
          const c = Math.cos(a) * g.r;
          const s = Math.sin(a) * g.r;
          pos[o] = g.ux * c + g.vx * s;
          pos[o + 1] = g.uy * c + g.vy * s;
          pos[o + 2] = g.uz * c + g.vz * s;
          o += 3;
        }
      }
      aPos.needsUpdate = true;
    },
    /** Renk ve alfa (seçim/soluklaşma değişince) */
    gorunum(i, r, gr, b, a) {
      const n = YORUNGE_N * 2;
      for (let k = 0; k < n; k += 1) {
        const v = i * n + k;
        renk[v * 3] = r;
        renk[v * 3 + 1] = gr;
        renk[v * 3 + 2] = b;
        alfa[v] = a;
      }
      aRenk.needsUpdate = true;
      aAlfa.needsUpdate = true;
    },
    adet(n) {
      geo.setDrawRange(0, n * YORUNGE_N * 2);
    },
    birak() {
      geo.dispose();
      mat.dispose();
    },
  };
}

// ---------- ışık atımları ----------

const ATIM_MAX = 64;
const IZ_N = 20;

export function atimlarKur() {
  const u = { uSolma: { value: 0 } };
  // iz: 2 tel × IZ_N parça
  const izV = ATIM_MAX * 2 * IZ_N * 2;
  const izPos = new Float32Array(izV * 3);
  const izRenk = new Float32Array(izV * 3);
  const izA = new Float32Array(izV);
  const izGeo = new THREE.BufferGeometry();
  const aIzPos = dinamik(izGeo, "position", izPos, 3);
  const aIzRenk = dinamik(izGeo, "aRenk", izRenk, 3);
  const aIzA = dinamik(izGeo, "aA", izA, 1);
  const iz = new THREE.LineSegments(izGeo, toplamali({ uniforms: u, vertexShader: CIZGI_VS, fragmentShader: CIZGI_FS }));
  iz.frustumCulled = false;
  iz.renderOrder = 5;

  const bPos = new Float32Array(ATIM_MAX * 3);
  const bRenk = new Float32Array(ATIM_MAX * 3);
  const bA = new Float32Array(ATIM_MAX);
  const bGeo = new THREE.BufferGeometry();
  const aBPos = dinamik(bGeo, "position", bPos, 3);
  const aBRenk = dinamik(bGeo, "aRenk", bRenk, 3);
  const aBA = dinamik(bGeo, "aA", bA, 1);
  const bU = { uSolma: u.uSolma, uPR: { value: 1 } };
  const bas = new THREE.Points(bGeo, toplamali({
    uniforms: bU,
    vertexShader: /* glsl */ `
      attribute vec3 aRenk; attribute float aA;
      uniform float uPR; varying vec3 vRenk; varying float vA;
      void main() {
        vec4 mv = modelViewMatrix * vec4(position, 1.0);
        gl_Position = projectionMatrix * mv;
        vRenk = aRenk; vA = aA;
        gl_PointSize = 9.0 * clamp(330.0 / max(1.0, -mv.z), 0.8, 1.7) * uPR;
      }`,
    fragmentShader: /* glsl */ `
      uniform float uSolma; varying vec3 vRenk; varying float vA;
      void main() {
        vec2 p = gl_PointCoord * 2.0 - 1.0; float d2 = dot(p, p);
        if (d2 > 1.0) discard;
        float a = (exp(-d2 * 22.0) + exp(-d2 * 5.0) * 0.25) * (1.0 - d2) * vA * uSolma;
        gl_FragColor = vec4(vRenk * a, a);
      }`,
  }));
  bas.frustumCulled = false;
  bas.renderOrder = 7;

  const grup = new THREE.Group();
  grup.add(iz, bas);

  const havuz = []; // { g, bas (ms) }
  const tmp = new THREE.Vector3();

  // Güneş yüzeyinden gezegene hafif yukarı kavisli yol
  function yol(g, R, t, out) {
    const len = Math.hypot(g.x, g.y, g.z) || 1;
    const sx = (g.x / len) * R;
    const sy = (g.y / len) * R;
    const sz = (g.z / len) * R;
    const kx = (sx + g.x) / 2;
    const ky = (sy + g.y) / 2 + len * 0.12;
    const kz = (sz + g.z) / 2;
    const a = (1 - t) * (1 - t);
    const b = 2 * (1 - t) * t;
    const c = t * t;
    out.set(a * sx + b * kx + c * g.x, a * sy + b * ky + c * g.y, a * sz + b * kz + c * g.z);
    return out;
  }

  return {
    grup,
    u,
    bU,
    ekle(g, simdi) {
      if (havuz.length >= ATIM_MAX) return;
      let n = 0;
      for (const h of havuz) if (h.g === g) n += 1;
      if (n >= 4) return;
      havuz.push({ g, bas: simdi });
    },
    temizle(g) {
      for (let i = havuz.length - 1; i >= 0; i -= 1) if (!g || havuz[i].g === g) havuz.splice(i, 1);
    },
    /** Atımları ilerletir; varan atım gezegeni parlatır. Süren atım varsa true. */
    guncelle(simdi, ATIM_MS, gunesR) {
      for (let i = havuz.length - 1; i >= 0; i -= 1) {
        const h = havuz[i];
        if ((simdi - h.bas) / ATIM_MS >= 1) {
          h.g.parlama = 1;
          havuz.splice(i, 1);
        }
      }
      let iv = 0;
      for (let i = 0; i < havuz.length; i += 1) {
        const h = havuz[i];
        const t = Math.min(1, (simdi - h.bas) / ATIM_MS);
        const p = easeOut(t);
        const solma = Math.sin(Math.PI * Math.min(1, t * 1.15)) * h.g.solukG;
        const [mr, mg, mb] = h.g.renkModel;
        const kr = 1 + (mr - 1) * p;
        const kg = 1 + (mg - 1) * p;
        const kb = 1 + (mb - 1) * p;
        yol(h.g, gunesR, p, tmp);
        bPos[i * 3] = tmp.x;
        bPos[i * 3 + 1] = tmp.y;
        bPos[i * 3 + 2] = tmp.z;
        bRenk[i * 3] = kr;
        bRenk[i * 3 + 1] = kg;
        bRenk[i * 3 + 2] = kb;
        bA[i] = solma;
        for (let tel = 0; tel < 2; tel += 1) {
          const ofs = tel === 0 ? 0 : 0.35;
          const telA = tel === 0 ? 0.9 : 0.4;
          for (let k = 0; k < IZ_N; k += 1) {
            for (const kk of [k, k + 1]) {
              const s = kk / IZ_N; // 0 baş, 1 kuyruk ucu
              const q = Math.max(0, p - 0.25 * s);
              yol(h.g, gunesR, q, tmp);
              const o = iv * 3;
              izPos[o] = tmp.x;
              izPos[o + 1] = tmp.y + ofs * s;
              izPos[o + 2] = tmp.z;
              izRenk[o] = kr;
              izRenk[o + 1] = kg;
              izRenk[o + 2] = kb;
              izA[iv] = telA * Math.pow(1 - s, 1.8) * solma;
              iv += 1;
            }
          }
        }
      }
      izGeo.setDrawRange(0, iv);
      bGeo.setDrawRange(0, havuz.length);
      aIzPos.needsUpdate = aIzRenk.needsUpdate = aIzA.needsUpdate = true;
      aBPos.needsUpdate = aBRenk.needsUpdate = aBA.needsUpdate = true;
      return havuz.length > 0;
    },
    birak() {
      izGeo.dispose();
      bGeo.dispose();
      iz.material.dispose();
      bas.material.dispose();
    },
  };
}

// ---------- QA bağlantıları: kavisli, akan kesikli ışık çizgisi ----------

const BAG_MAX = 48;
const BAG_N = 64;

export function baglantilarKur() {
  const u = { uSolma: { value: 0 }, uZaman: { value: 0 } };
  const v = BAG_MAX * BAG_N * 2;
  const pos = new Float32Array(v * 3);
  const renk = new Float32Array(v * 3);
  const s = new Float32Array(v);
  const L = new Float32Array(v);
  const alfa = new Float32Array(v);
  const geo = new THREE.BufferGeometry();
  const aPos = dinamik(geo, "position", pos, 3);
  const aRenk = dinamik(geo, "aRenk", renk, 3);
  const aS = dinamik(geo, "aS", s, 1);
  const aL = dinamik(geo, "aL", L, 1);
  const aA = dinamik(geo, "aA", alfa, 1);
  const mat = toplamali({
    uniforms: u,
    vertexShader: /* glsl */ `
      attribute vec3 aRenk; attribute float aS, aL, aA;
      uniform float uSolma;
      varying vec3 vRenk; varying float vS, vL, vA;
      void main() {
        vec4 w = modelMatrix * vec4(position, 1.0);
        gl_Position = projectionMatrix * viewMatrix * w;
        vRenk = aRenk; vS = aS; vL = aL; vA = aA * uSolma;
      }`,
    fragmentShader: /* glsl */ `
      uniform float uZaman;
      varying vec3 vRenk; varying float vS, vL, vA;
      void main() {
        float k = fract(vS * vL / 3.2 - uZaman * 0.55);
        float kesik = smoothstep(0.0, 0.12, k) * (1.0 - smoothstep(0.5, 0.62, k));
        float uc = smoothstep(0.0, 0.08, vS) * (1.0 - smoothstep(0.92, 1.0, vS));
        float a = vA * (0.18 + 0.82 * kesik) * uc;
        gl_FragColor = vec4(vRenk * a, a);
      }`,
  });
  const cizgi = new THREE.LineSegments(geo, mat);
  cizgi.frustumCulled = false;
  cizgi.renderOrder = 2;
  const P = [0, 0, 0];

  return {
    nesne: cizgi,
    u,
    /** liste: [{ p: gezegen, q: gezegen, renk: [r,g,b], a }] */
    guncelle(liste) {
      const n = Math.min(liste.length, BAG_MAX);
      let iv = 0;
      for (let b = 0; b < n; b += 1) {
        const { p, q, renk: c, a } = liste[b];
        const dx = q.x - p.x;
        const dy = q.y - p.y;
        const dz = q.z - p.z;
        const uz = Math.hypot(dx, dy, dz) || 1;
        // kontrol noktası: orta nokta + yukarı + güneşten dışarı
        const mx = (p.x + q.x) / 2;
        const mz = (p.z + q.z) / 2;
        const ml = Math.hypot(mx, mz) || 1;
        const kx = mx + (mx / ml) * uz * 0.12;
        const ky = (p.y + q.y) / 2 + uz * 0.38;
        const kz = mz + (mz / ml) * uz * 0.12;
        const uzunluk = uz * 1.25;
        for (let k = 0; k < BAG_N; k += 1) {
          for (const kk of [k, k + 1]) {
            const t = kk / BAG_N;
            const A0 = (1 - t) * (1 - t);
            const B0 = 2 * (1 - t) * t;
            const C0 = t * t;
            P[0] = A0 * p.x + B0 * kx + C0 * q.x;
            P[1] = A0 * p.y + B0 * ky + C0 * q.y;
            P[2] = A0 * p.z + B0 * kz + C0 * q.z;
            const o = iv * 3;
            pos[o] = P[0];
            pos[o + 1] = P[1];
            pos[o + 2] = P[2];
            renk[o] = c[0];
            renk[o + 1] = c[1];
            renk[o + 2] = c[2];
            s[iv] = t;
            L[iv] = uzunluk;
            alfa[iv] = a;
            iv += 1;
          }
        }
      }
      geo.setDrawRange(0, iv);
      aPos.needsUpdate = aRenk.needsUpdate = aS.needsUpdate = aL.needsUpdate = aA.needsUpdate = true;
    },
    birak() {
      geo.dispose();
      mat.dispose();
    },
  };
}
