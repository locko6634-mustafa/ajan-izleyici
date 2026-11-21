// Gezegenler (alt ajanlar): tek örneklenmiş dörtgen çizimi, kameraya dönük; fragment'te güneşten
// aydınlanan analitik küre (gündüz/gece sınırı), kendi ekseninde dönen bant dokusu, ince atmosfer ve
// Galaksi yıldız dilinde renkli hale. Hata: kırmızı nabızlı hale + ince halka. Güneşin arkasında kalan
// parça ekran uzayında güneş diski ile maskelenir (derinlik testi yok).

import * as THREE from "three";
import { GLSL_GURULTU, ustune } from "./ortak.js";

const K = 3.4; // dörtgen yarı boyu (gezegen yarıçapı cinsinden): hale için yer

const VS = /* glsl */ `
attribute vec3 iKonum;
attribute vec3 iRenk;
attribute float iBoyut;   // CSS px yarıçap (att ile çarpılır)
attribute float iParlak;
attribute float iAtmos;
attribute float iHata;
attribute float iVurgu;
attribute float iSoluk;
attribute float iFaz;
uniform float uPR, uViewH, uTanYari, uGunesDerinlik, uMinDunya;
varying vec2 vP;
varying vec3 vRenk, vIsik, vEksen;
varying float vParlak, vAtmos, vHata, vVurgu, vSoluk, vFaz, vArka;
void main() {
  vec4 mvc = viewMatrix * vec4(iKonum, 1.0);
  float derinlik = max(1.0, -mvc.z);
  float pxBirim = uViewH / (2.0 * uTanYari * derinlik);
  float att = clamp(330.0 / derinlik, 0.8, 1.7);
  float rPx = max(uMinDunya * pxBirim, iBoyut * att) * (1.0 + iVurgu * 0.35);
  float rW = rPx / pxBirim;
  vec4 mv = mvc + vec4(position.xy * rW * ${K.toFixed(1)}, 0.0, 0.0);
  gl_Position = projectionMatrix * mv;
  vP = position.xy * ${K.toFixed(1)};
  vec3 gunes = (viewMatrix * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
  vIsik = normalize(gunes - mvc.xyz);
  vEksen = normalize((viewMatrix * vec4(0.0, 1.0, 0.0, 0.0)).xyz);
  vRenk = iRenk; vParlak = iParlak; vAtmos = iAtmos; vHata = iHata;
  vVurgu = iVurgu; vSoluk = iSoluk; vFaz = iFaz;
  vArka = derinlik > uGunesDerinlik ? 1.0 : 0.0;
}`;

const FS = /* glsl */ `
precision highp float;
uniform vec2 uGunesPx;
uniform float uGunesRpx, uSolma;
uniform vec3 uHataRenk;
varying vec2 vP;
varying vec3 vRenk, vIsik, vEksen;
varying float vParlak, vAtmos, vHata, vVurgu, vSoluk, vFaz, vArka;
${GLSL_GURULTU}
void main() {
  float d = length(vP);
  if (d > ${K.toFixed(1)}) discard;
  vec3 disk = vec3(0.0);
  float A = 0.0;
  float isikYon = 0.0;
  if (d < 1.0) {
    vec3 n = vec3(vP, sqrt(1.0 - d * d));
    float lam = max(dot(n, vIsik), 0.0);
    // dönen bantlar: enlem (eksene göre) + boylam (faz ile kayar)
    vec3 e = vEksen;
    vec3 e1 = normalize(cross(e, vec3(0.0, 0.0, 1.0)) + vec3(1e-4, 0.0, 0.0));
    vec3 e2 = cross(e, e1);
    float enlem = dot(n, e);
    float boy = atan(dot(n, e2), dot(n, e1)) + vFaz;
    float b = vnoise(vec3(cos(boy) * 1.7, sin(boy) * 1.7, enlem * 6.5 + vFaz * 0.0))
            * 0.65 + vnoise(vec3(cos(boy) * 4.0, sin(boy) * 4.0, enlem * 15.0)) * 0.35;
    vec3 koyu = vRenk * 0.42;
    vec3 acik = mix(vRenk, vec3(1.0), 0.38);
    vec3 yuzey = mix(koyu, acik, smoothstep(0.25, 0.8, b));
    float fres = pow(1.0 - n.z, 2.6);
    vec3 atm = mix(vRenk, vec3(1.0), 0.35) * fres * (0.25 + lam) * 0.8 * vAtmos;
    disk = yuzey * (0.16 + lam * 1.0) + atm;
    disk *= vParlak * 1.25;
    A = 1.0 - smoothstep(0.93, 1.0, d);
  } else {
    isikYon = max(dot(normalize(vec3(vP, 0.0)), vIsik), 0.0);
  }
  float dd = max(d - 1.0, 0.0);
  // ince atmosfer kabuğu (aydınlık tarafta daha güçlü)
  float atmD = exp(-dd * 7.0) * 0.55 * vAtmos * (0.35 + isikYon);
  // Galaksi yıldızı dili: merkez beyaza yakın, hale model renginde
  float hale = exp(-d * d * 0.42) * 0.42 * (1.0 + vVurgu * 0.9);
  vec3 C = vRenk * (atmD + hale) * vParlak;
  // hata: kırmızı hale + ince halka
  float halka = exp(-pow((d - 2.35) / 0.14, 2.0));
  C += uHataRenk * (exp(-d * d * 0.22) * 0.32 + halka * 0.5) * vHata;
  vec3 T = disk * A + C * (1.0 - A * 0.85);
  T = 1.0 - exp(-T * 1.6);
  float m = vSoluk * uSolma;
  if (vArka > 0.5) {
    float g = distance(gl_FragCoord.xy, uGunesPx);
    m *= smoothstep(uGunesRpx * 0.96, uGunesRpx * 1.04, g);
  }
  gl_FragColor = vec4(T * m, A * m);
}`;

export function gezegenlerKur(kapasite = 64) {
  const taban = new THREE.PlaneGeometry(2, 2);
  let geo = null;
  let mesh = null;
  let kap = 0;
  const diziler = {};
  const u = {
    uPR: { value: 1 },
    uViewH: { value: 600 },
    uTanYari: { value: Math.tan((45 * Math.PI) / 360) },
    uGunesDerinlik: { value: 300 },
    uGunesPx: { value: new THREE.Vector2() },
    uGunesRpx: { value: 10 },
    uSolma: { value: 0 },
    uMinDunya: { value: 1.8 },
    uHataRenk: { value: new THREE.Vector3(1, 0.36, 0.42) },
  };
  const mat = ustune({ uniforms: u, vertexShader: VS, fragmentShader: FS });
  const ALANLAR = [["iKonum", 3], ["iRenk", 3], ["iBoyut", 1], ["iParlak", 1], ["iAtmos", 1], ["iHata", 1],
    ["iVurgu", 1], ["iSoluk", 1], ["iFaz", 1]];
  const grup = new THREE.Group();

  function kur(n) {
    if (mesh) {
      grup.remove(mesh);
      geo.dispose();
    }
    kap = n;
    geo = new THREE.InstancedBufferGeometry();
    geo.index = taban.index;
    geo.setAttribute("position", taban.getAttribute("position"));
    for (const [ad, boyut] of ALANLAR) {
      const dizi = new Float32Array(n * boyut);
      const attr = new THREE.InstancedBufferAttribute(dizi, boyut);
      attr.setUsage(THREE.DynamicDrawUsage);
      geo.setAttribute(ad, attr);
      diziler[ad] = dizi;
    }
    geo.instanceCount = 0;
    mesh = new THREE.Mesh(geo, mat);
    mesh.frustumCulled = false;
    mesh.renderOrder = 6;
    grup.add(mesh);
  }
  kur(kapasite);

  return {
    grup,
    u,
    /** liste: gezegen nesneleri (x,y,z, renk[3], boyut, parlak, atmos, hata, vurgu, soluk, faz) */
    yaz(liste) {
      if (liste.length > kap) kur(Math.max(liste.length, kap * 2));
      const d = diziler;
      for (let i = 0; i < liste.length; i += 1) {
        const g = liste[i];
        d.iKonum[i * 3] = g.x;
        d.iKonum[i * 3 + 1] = g.y;
        d.iKonum[i * 3 + 2] = g.z;
        d.iRenk[i * 3] = g.renk[0];
        d.iRenk[i * 3 + 1] = g.renk[1];
        d.iRenk[i * 3 + 2] = g.renk[2];
        d.iBoyut[i] = g.boyut;
        d.iParlak[i] = g.parlak;
        d.iAtmos[i] = g.atmos;
        d.iHata[i] = g.hataG;
        d.iVurgu[i] = g.vurguG;
        d.iSoluk[i] = g.solukG;
        d.iFaz[i] = g.donusFaz;
      }
      for (const [ad] of ALANLAR) geo.getAttribute(ad).needsUpdate = true;
      geo.instanceCount = liste.length;
    },
    birak() {
      geo?.dispose();
      taban.dispose();
      mat.dispose();
    },
  };
}
