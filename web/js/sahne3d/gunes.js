// Güneş (şef): kameraya dönük tek dörtgen, fragment'te analitik küre (ışın bükme yok, döngü yok).
// Kenar kararması + akan granülasyon + iki katmanlı korona + çok soluk 4 kollu çivi; Galaksi pozlaması
// C = 1 - exp(-C·1.6), önceden çarpılmış "üstüne" karıştırma (disk arkasındakini örter, hale toplanır).
// Çevresinde Galaksi sürüsü (eşmerkezli ince toz halkaları).

import * as THREE from "three";
import { GLSL_GURULTU, toplamali, ustune } from "./ortak.js";

export const GUNES_R = 7; // dünya birimi
const YARIM = 6.0; // dörtgenin yarı boyu (güneş yarıçapı cinsinden)

const VS = /* glsl */ `
uniform float uR;
varying vec2 vP;
void main() {
  vec3 sag = vec3(viewMatrix[0][0], viewMatrix[1][0], viewMatrix[2][0]);
  vec3 ust = vec3(viewMatrix[0][1], viewMatrix[1][1], viewMatrix[2][1]);
  vec3 w = (sag * position.x + ust * position.y) * uR * ${YARIM.toFixed(1)};
  vP = position.xy * ${YARIM.toFixed(1)};
  gl_Position = projectionMatrix * viewMatrix * vec4(w, 1.0);
}`;

const FS = /* glsl */ `
precision highp float;
uniform float uZaman, uKorona, uParlama, uSolma, uPozlama;
uniform vec3 uEksen; // görüş uzayında dünya Y ekseni
varying vec2 vP;
${GLSL_GURULTU}
void main() {
  float r = length(vP);
  vec3 C = vec3(0.0);
  float A = 0.0;
  if (r < 1.0) {
    float mu = sqrt(1.0 - r * r);
    vec3 n = vec3(vP, mu);
    // yüzey eksen etrafında döner (yalnız uZaman akarken)
    float aci = uZaman * 0.05;
    vec3 e = normalize(uEksen);
    vec3 nr = n * cos(aci) + cross(e, n) * sin(aci) + e * dot(e, n) * (1.0 - cos(aci));
    float g = vnoise(nr * 5.0 + vec3(0.0, uZaman * 0.05, 0.0)) * 0.55
            + vnoise(nr * 11.0 - vec3(uZaman * 0.08)) * 0.3
            + vnoise(nr * 23.0 + 4.1) * 0.15;
    float kenar = 1.0 - 0.6 * (1.0 - mu);
    vec3 merkez = vec3(0.89, 0.89, 0.78);
    vec3 amber = vec3(0.98, 0.62, 0.30);
    vec3 renk = mix(amber, merkez, smoothstep(0.0, 0.85, mu));
    C = renk * kenar * (0.7 + 0.55 * g) * 1.3;
    A = 1.0 - smoothstep(0.975, 1.0, r);
  }
  float rr = max(r - 1.0, 0.0);
  float kor = (exp(-rr / 0.35) * 0.5 + exp(-rr / 1.6) * 0.12) * uKorona * (1.0 + uParlama * 0.8);
  vec2 q = abs(vP) / ${YARIM.toFixed(1)};
  float civi = (exp(-q.y * 55.0) * exp(-q.x * 3.2) + exp(-q.x * 55.0) * exp(-q.y * 3.2)) * 0.15 * uKorona;
  float sinir = 1.0 - smoothstep(${(YARIM * 0.72).toFixed(2)}, ${YARIM.toFixed(1)}, r);
  vec3 hale = vec3(1.0, 0.78, 0.52) * (kor + civi) * sinir;
  vec3 T = C * A + hale;
  T = 1.0 - exp(-T * uPozlama);
  gl_FragColor = vec4(T * uSolma, A * uSolma);
}`;

const SW_VS = /* glsl */ `
attribute float aR;
attribute float aPh;
attribute float aSq;
attribute float aB;
uniform float uZaman, uPR, uSolma, uOlcek;
varying float vA;
void main() {
  vec3 sag = vec3(viewMatrix[0][0], viewMatrix[1][0], viewMatrix[2][0]);
  vec3 ust = vec3(viewMatrix[0][1], viewMatrix[1][1], viewMatrix[2][1]);
  float r = aR * uOlcek;
  float w = 0.3 * pow(aR / 16.0, -1.5);
  float a = aPh + uZaman * w;
  vec3 p = (sag * cos(a) + ust * sin(a) * (1.0 - aSq)) * r;
  vec4 mv = modelViewMatrix * vec4(p, 1.0);
  gl_Position = projectionMatrix * mv;
  float att = clamp(330.0 / max(1.0, -mv.z), 0.85, 1.6);
  gl_PointSize = (2.0 + aB * 1.8) * att * uPR;
  vA = aB * uSolma;
}`;
const SW_FS = /* glsl */ `
varying float vA;
void main() {
  vec2 p = gl_PointCoord * 2.0 - 1.0;
  float d2 = dot(p, p);
  if (d2 > 1.0) discard;
  float a = exp(-d2 * 4.0) * (1.0 - d2) * vA;
  gl_FragColor = vec4(vec3(0.97, 0.95, 0.92) * a, a);
}`;

export function gunesKur(R) {
  const u = {
    uR: { value: GUNES_R },
    uZaman: { value: 0 },
    uKorona: { value: 0.6 },
    uParlama: { value: 0 },
    uSolma: { value: 0 },
    uPozlama: { value: 1.6 },
    uEksen: { value: new THREE.Vector3(0, 1, 0) },
  };
  const geo = new THREE.PlaneGeometry(2, 2);
  const mat = ustune({ uniforms: u, vertexShader: VS, fragmentShader: FS });
  const mesh = new THREE.Mesh(geo, mat);
  mesh.frustumCulled = false;
  mesh.renderOrder = 4;

  // sürü: 12 halka × 160 nokta, yarıçap 9-22 (güneş yarıçapı 7'ye göre ölçeklenir)
  const halka = 12;
  const halkaBasi = 160;
  const n = halka * halkaBasi;
  const aR = new Float32Array(n);
  const aPh = new Float32Array(n);
  const aSq = new Float32Array(n);
  const aB = new Float32Array(n);
  let k = 0;
  for (let i = 0; i < halka; i += 1) {
    const f = i / (halka - 1);
    const taban = 10.5 + f * 13 + (R() - 0.5) * 0.6;
    const sq = R() * 0.06;
    const dolu = 0.42 + 0.5 * (1 - f);
    for (let j = 0; j < halkaBasi; j += 1) {
      aR[k] = taban + (R() - 0.5) * 0.7;
      aPh[k] = R() * Math.PI * 2;
      aSq[k] = sq;
      aB[k] = R() < dolu ? (0.28 + 0.55 * R() * R()) * (1.0 - f * 0.45) * 0.5 : 0;
      k += 1;
    }
  }
  const sGeo = new THREE.BufferGeometry();
  sGeo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(n * 3), 3));
  sGeo.setAttribute("aR", new THREE.BufferAttribute(aR, 1));
  sGeo.setAttribute("aPh", new THREE.BufferAttribute(aPh, 1));
  sGeo.setAttribute("aSq", new THREE.BufferAttribute(aSq, 1));
  sGeo.setAttribute("aB", new THREE.BufferAttribute(aB, 1));
  const sU = { uZaman: { value: 0 }, uPR: { value: 1 }, uSolma: { value: 0 }, uOlcek: { value: 1 } };
  const sMat = toplamali({ uniforms: sU, vertexShader: SW_VS, fragmentShader: SW_FS });
  const suru = new THREE.Points(sGeo, sMat);
  suru.frustumCulled = false;
  suru.renderOrder = 3;

  return {
    mesh,
    suru,
    u,
    /** Rgüneş: ekrandaki en küçük boyuta göre büyütülmüş etkin yarıçap */
    guncelle({ kamera, zaman, korona, parlama, solma, pr, R: etkinR }) {
      u.uZaman.value = zaman;
      u.uKorona.value = korona;
      u.uParlama.value = parlama;
      u.uSolma.value = solma;
      u.uR.value = etkinR;
      u.uEksen.value.set(0, 1, 0).transformDirection(kamera.matrixWorldInverse);
      sU.uZaman.value = zaman;
      sU.uSolma.value = solma * (0.55 + 0.45 * Math.min(1, korona));
      sU.uPR.value = pr;
      sU.uOlcek.value = etkinR / GUNES_R;
    },
    birak() {
      geo.dispose();
      mat.dispose();
      sGeo.dispose();
      sMat.dispose();
    },
  };
}
