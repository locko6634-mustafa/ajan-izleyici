// 3B güneş sistemi sahnesi (three.js r187, Vault Galaksi görsel dili).
// Şef = güneş, alt ajanlar = model rengindeki gezegenler; çalışanlar iç yörüngelerde Kepler hızıyla
// döner, bitenler dış yörüngeye kayar. Post-processing yok: parlama shader'larda Gauss düşümü + toplamalı
// karıştırma; çıktı lineer, tone mapping yok.
//
// Döngü kuralı (CLAUDE.md): sabit aralıklı fps kısma YOK. Çalışan ajan, süren geçiş/atım/kamera
// uçuşu/atalet ya da son 8 sn'de kullanıcı girdisi varsa her ekran yenilemesinde çizilir; hiçbiri yoksa
// döngü tamamen durur (son kare ekranda kalır). Yalnız document.hidden iken durur; odak dışında sürer.

import * as THREE from "three";
import { SEF_ID } from "../durum.js";
import { modelAdi, DURUM_METIN } from "../bicim.js";
import { rng, hashStr, clamp, lerp, easeInOut, hexRenk } from "./ortak.js";
import { arkaplanKur, kuyrukluKur } from "./arkaplan.js";
import { gunesKur, GUNES_R } from "./gunes.js";
import { gezegenlerKur } from "./gezegenler.js";
import { yorungelerKur, atimlarKur, baglantilarKur } from "./cizgiler.js";
import { etiketlerKur } from "./etiketler.js";

const FOV = 45;
const HALF_TAN = Math.tan((FOV * Math.PI) / 360);
const HOME_PHI = 0.42;
const OTO_HIZ = 0.03; // rad/s, yalnız çalışan ajan varken
const MAX_DIST = 600;
const MIN_DIST = 20;
const GIRDI_SURE = 8000; // ms: son girdiden sonra bu kadar süre her karede çiz
const SECIM_ARALIK = 33; // ms (~30 Hz fare seçimi)
const ATIM_MS = 900;
const GECIS_MS = 1600;
const IC_TUR_SN = 80; // r = 40'ta bir tur; Kepler: ω ∝ r^-1.5 (r ≈ 85'te ≈ 240 sn)
const ETIKET_MAX = 30;
const DY = [0, 1, -1, 2, -2, 3];
const ALTIN_ACI = 2.399963;

const kisalt = (s) => (s.length > ETIKET_MAX ? `${s.slice(0, ETIKET_MAX - 1).trimEnd()}…` : s);
const acisalHiz = (r) => ((Math.PI * 2) / IC_TUR_SN) * Math.pow(Math.max(r, 8) / 40, -1.5);

let kap;
let tuval;
let renderer;
let sahne;
let kamera;
let arka;
let kuyruklu;
let gunes;
let gezegenCizim;
let yorungeler;
let atimlar;
let bagCizim;
let etiket;
let secimFn = () => {};
let azHareket = false;

const gezegenler = new Map();
let sira = [];
let baglantiListe = [];
let seciliId = null;
let uzerindeId = null;
let vurguSet = null;

const renkler = {};
const st = {
  theta: 0.6, phi: HOME_PHI, dist: 260, distGoal: 260,
  target: new THREE.Vector3(),
  vTheta: 0, vPhi: 0, dragging: false, tween: null, evde: true,
  ofs: 0, ofsGoal: 0,
};
let gen = 1;
let yuk = 1;
let pr = 1;
let prCap = 2;
let zaman = 0;
let gunesZaman = 0;
let solmaT = 0;
let korona = 0.6;
let gunesParlama = 0;
let sonGirdi = -1e9;
let raf = 0;
let sonKare = 0;
let gerek = true;
let birakildi = false;
let toplamKare = 0;
let cizimToplam = 0;
let cizimAdet = 0;
let sonCizimMs = 0;
let fpsKare = 0;
let fpsBas = 0;
let yavasSn = 0;
let secimBekliyor = false;
let secimX = 0;
let secimY = 0;
let sonSecim = 0;
const sonKam = new THREE.Vector3(Infinity, 0, 0);
let etiketKirli = true;

// ---------- yardımcılar ----------

function cssRenk(ad, yedek) {
  const v = getComputedStyle(document.documentElement).getPropertyValue(ad).trim();
  return hexRenk(v || yedek, yedek);
}

function modelRengi(model) {
  return renkler[model] || renkler.diger;
}

function karis(a, b, t) {
  return [lerp(a[0], b[0], t), lerp(a[1], b[1], t), lerp(a[2], b[2], t)];
}

function gorselHedef(g) {
  const m = modelRengi(g.model);
  switch (g.durum) {
    case "calisiyor":
      return { renk: m, parlak: 1, boyut: 7.5 + 2.5 * Math.log(1 + (g.adim || 0) / 10), atmos: 1, hata: 0 };
    case "hata":
      return { renk: karis(m, renkler.bitti, 0.35), parlak: 0.75, boyut: 5.2, atmos: 0, hata: 1 };
    case "durduruldu":
      return { renk: renkler.diger, parlak: 0.32, boyut: 4, atmos: 0, hata: 0 };
    default:
      return { renk: karis(m, renkler.bitti, 0.35), parlak: 0.5, boyut: 4.5, atmos: 0.12, hata: 0 };
  }
}

/** Mevcut görünümü (geçiş ortasındaysa ara değeri) başlangıç alır, yeni hedefe 1.6 sn'de kayar. */
function gecisBaslat(g, simdi) {
  const h = gorselHedef(g);
  g.bas = { renk: g.renk.slice(), parlak: g.parlak, boyut: g.boyut, atmos: g.atmos, hata: g.hata, r: g.r };
  g.hedef = { ...h, r: g.rHedef };
  g.renkModel = modelRengi(g.model);
  g.gecisBas = azHareket ? null : simdi;
  if (azHareket) gorselUygula(g, 1);
}

function gorselUygula(g, k) {
  const a = g.bas;
  const b = g.hedef;
  g.renk = karis(a.renk, b.renk, k);
  g.parlak = lerp(a.parlak, b.parlak, k);
  g.boyut = lerp(a.boyut, b.boyut, k);
  g.atmos = lerp(a.atmos, b.atmos, k);
  g.hata = lerp(a.hata, b.hata, k);
  g.r = lerp(a.r, b.r, k);
}

function gezegenOlustur(ajan, i, simdi, dogus) {
  const h = hashStr(ajan.id);
  const R = rng(h);
  const egim = (R() - 0.5) * 0.08;
  const dugum = R() * Math.PI * 2;
  const n = new THREE.Vector3(Math.sin(egim) * Math.cos(dugum), Math.cos(egim), Math.sin(egim) * Math.sin(dugum)).normalize();
  const u = new THREE.Vector3(0, 0, 1).cross(n).normalize();
  const v = new THREE.Vector3().crossVectors(n, u).normalize();
  const g = {
    id: ajan.id,
    model: ajan.model || "diger",
    durum: ajan.durum,
    adim: ajan.aracSayisi || 0,
    ad: kisalt(ajan.aciklama || ajan.tur || "Adsız görev"),
    modelAd: modelAdi(ajan.model, ajan.modelTam),
    ux: u.x, uy: u.y, uz: u.z, vx: v.x, vy: v.y, vz: v.z,
    aci: i * ALTIN_ACI + R() * 0.4,
    r: dogus ? GUNES_R * 1.6 : 60,
    rHedef: 60,
    renk: modelRengi(ajan.model),
    parlak: dogus ? 0 : 1,
    boyut: 4,
    atmos: 0,
    hata: 0,
    hataG: 0,
    vurguG: 0,
    parlama: 0,
    solukG: 1,
    donusFaz: R() * 6.28,
    halkaR: -1,
    gorunumAnahtar: "",
    x: 0, y: 0, z: 0,
    sx: 0, sy: 0, sok: false, rPx: 0, derinlik: 0,
    bas: null, hedef: null, gecisBas: null,
  };
  return g;
}

/** Yörünge yarıçaplarını dağıtır: çalışanlar 30-58, bitenler 76-100; hata veren yerinde kalır. */
function yerlesim(simdi, aninda) {
  const ic = [];
  const dis = [];
  const sabit = [];
  for (const g of gezegenler.values()) {
    if (g.durum === "calisiyor") ic.push(g);
    else if (g.durum === "hata" && g.konumlandi) sabit.push(g);
    else dis.push(g);
  }
  for (const g of sabit) g.rYeni = g.rHedef;
  ic.forEach((g, i) => {
    g.rYeni = ic.length === 1 ? 42 : 30 + (i * 28) / (ic.length - 1);
  });
  dis.forEach((g, i) => {
    g.rYeni = dis.length === 1 ? 86 : 76 + (i * 24) / (dis.length - 1);
  });
  for (const g of [...ic, ...dis, ...sabit]) {
    g.konumlandi = true;
    if (aninda) {
      g.rHedef = g.rYeni;
      g.r = g.rYeni;
      const h = gorselHedef(g);
      Object.assign(g, { renk: h.renk, parlak: h.parlak, boyut: h.boyut, atmos: h.atmos, hata: h.hata });
      g.renkModel = modelRengi(g.model);
      g.bas = g.hedef = { ...h, r: g.r };
      g.gecisBas = null;
    } else if (Math.abs(g.rYeni - g.rHedef) > 0.01 || g.gorselDegisti) {
      g.rHedef = g.rYeni;
      g.gorselDegisti = false;
      gecisBaslat(g, simdi);
    }
  }
  sira = [...gezegenler.values()];
  etiketKirli = true;
}

function homeDist() {
  let rs = 62;
  for (const g of gezegenler.values()) rs = Math.max(rs, g.rHedef + 8);
  const aspect = gen / Math.max(1, yuk);
  const fitH = (rs * 1.08) / (0.86 * HALF_TAN * aspect);
  const fitV = (rs * Math.sin(HOME_PHI) * 1.05 + 18) / (0.92 * HALF_TAN);
  return clamp(Math.max(fitH, fitV, rs * 1.55), 160, MAX_DIST);
}

// ---------- kamera ----------

function kameraUygula() {
  const cp = Math.cos(st.phi);
  kamera.position.set(
    st.target.x + st.dist * Math.sin(st.theta) * cp,
    st.target.y + st.dist * Math.sin(st.phi),
    st.target.z + st.dist * Math.cos(st.theta) * cp,
  );
  const d = kamera.position.length();
  const min = GUNES_R * 3;
  if (d < min) kamera.position.multiplyScalar(min / Math.max(d, 1e-3));
  kamera.lookAt(st.target);
  kamera.setViewOffset(gen, yuk, st.ofs, 0, gen, yuk);
  kamera.updateMatrixWorld();
}

const tweenFrom = { theta: 0, phi: 0, dist: 0, target: new THREE.Vector3() };
function ucus(hedef, sure = 1.7) {
  tweenFrom.theta = st.theta;
  tweenFrom.phi = st.phi;
  tweenFrom.dist = st.dist;
  tweenFrom.target.copy(st.target);
  st.vTheta = st.vPhi = 0;
  if (azHareket) {
    st.theta = hedef.theta;
    st.phi = hedef.phi;
    st.dist = st.distGoal = hedef.dist;
    st.target.copy(hedef.target);
    st.tween = null;
  } else {
    st.tween = { t: 0, sure, from: tweenFrom, to: hedef };
  }
  gecersiz();
}
const yakinAci = (a) => a + Math.round((st.theta - a) / (Math.PI * 2)) * Math.PI * 2;

function eveDon(sure = 1.8) {
  st.evde = true;
  ucus({ theta: st.theta, phi: HOME_PHI, dist: homeDist(), target: new THREE.Vector3() }, sure);
}

function gezegeneUc(g) {
  st.evde = false;
  const hedef = new THREE.Vector3(g.x, g.y, g.z);
  const radyal = hedef.clone();
  if (radyal.lengthSq() < 1e-6) radyal.set(0, 0, 1);
  else radyal.normalize();
  const yan = kamera.position.clone().sub(hedef);
  yan.addScaledVector(radyal, -yan.dot(radyal));
  if (yan.lengthSq() < 1e-6) yan.crossVectors(radyal, new THREE.Vector3(0, 1, 0));
  yan.normalize();
  const n = radyal.multiplyScalar(0.45).addScaledVector(yan, 0.9).normalize();
  const th = Math.atan2(n.x, n.z);
  const ph = clamp(Math.asin(clamp(n.y, -1, 1)), 0.22, 0.85);
  ucus({ theta: yakinAci(th), phi: ph, dist: 45, target: hedef });
}

// ---------- girdi ----------

let basili = null;
const yerel = { x: 0, y: 0 };
function yerelKonum(e) {
  const k = tuval.getBoundingClientRect();
  yerel.x = (e.clientX - k.left) * (k.width > 0 ? gen / k.width : 1);
  yerel.y = (e.clientY - k.top) * (k.height > 0 ? yuk / k.height : 1);
}
function girdi() {
  sonGirdi = performance.now();
  gecersiz();
}
function basildi(e) {
  if (e.button !== 0) return;
  tuval.setPointerCapture?.(e.pointerId);
  basili = { lx: e.clientX, ly: e.clientY, hareket: 0 };
  st.dragging = true;
  st.vTheta = st.vPhi = 0;
  gecersiz();
}
function hareket(e) {
  if (basili) {
    const dx = e.clientX - basili.lx;
    const dy = e.clientY - basili.ly;
    basili.lx = e.clientX;
    basili.ly = e.clientY;
    basili.hareket += Math.abs(dx) + Math.abs(dy);
    if (basili.hareket > 4) {
      if (st.tween) st.tween = null;
      const k = 0.0052;
      st.theta -= dx * k;
      st.phi = clamp(st.phi + dy * k, -1.45, 1.45);
      st.vTheta = -dx * k * 60;
      st.vPhi = dy * k * 60;
      st.evde = false;
      if (uzerindeId) uzerindeAyarla(null);
      gecersiz();
    }
    return;
  }
  if (e.target !== tuval) return;
  yerelKonum(e);
  secimX = yerel.x;
  secimY = yerel.y;
  secimBekliyor = true;
  gecersiz();
}
function birakti(e) {
  if (!basili) return;
  const tik = basili.hareket <= 4;
  basili = null;
  st.dragging = false;
  if (tik && e.target === tuval) {
    yerelKonum(e);
    const id = sec(yerel.x, yerel.y);
    if (id) secimFn(id, tuval);
  }
  gecersiz();
}
function ayrildi() {
  secimBekliyor = false;
  if (!basili && uzerindeId) uzerindeAyarla(null);
  gecersiz();
}
function tekerlek(e) {
  e.preventDefault();
  if (st.tween && st.tween.to.dist !== undefined) {
    st.distGoal = st.tween.to.dist;
    st.tween.to.dist = undefined;
  }
  const dy = e.deltaMode === 1 ? e.deltaY * 16 : e.deltaY;
  st.distGoal = clamp(st.distGoal * Math.exp(dy * 0.0011), MIN_DIST, MAX_DIST);
  st.evde = false;
  gecersiz();
}

// ---------- seçim (CPU izdüşümü, ayırmasız) ----------

const proj = new THREE.Vector3();
const ileri = new THREE.Vector3();
let gunesSx = 0;
let gunesSy = 0;
let gunesRpx = 10;
let gunesDerinlik = 300;
let gunesEtkinR = GUNES_R;

function ekranGuncelle() {
  kamera.getWorldDirection(ileri);
  const cx = kamera.position.x;
  const cy = kamera.position.y;
  const cz = kamera.position.z;
  gunesDerinlik = -(cx * ileri.x + cy * ileri.y + cz * ileri.z);
  const pxBirim = yuk / (2 * HALF_TAN * Math.max(1, gunesDerinlik));
  gunesEtkinR = Math.max(GUNES_R, 15 / pxBirim);
  proj.set(0, 0, 0).project(kamera);
  gunesSx = (proj.x * 0.5 + 0.5) * gen;
  gunesSy = (-proj.y * 0.5 + 0.5) * yuk;
  gunesRpx = gunesEtkinR * pxBirim;
  for (const g of sira) {
    const derinlik = (g.x - cx) * ileri.x + (g.y - cy) * ileri.y + (g.z - cz) * ileri.z;
    g.derinlik = derinlik;
    g.sok = derinlik > kamera.near;
    proj.set(g.x, g.y, g.z).project(kamera);
    g.sx = (proj.x * 0.5 + 0.5) * gen;
    g.sy = (-proj.y * 0.5 + 0.5) * yuk;
    const pb = yuk / (2 * HALF_TAN * Math.max(1, derinlik));
    const att = clamp(330 / Math.max(1, derinlik), 0.8, 1.7);
    g.rPx = Math.max(1.8 * pb, g.boyut * att) * (1 + g.vurguG * 0.35);
  }
}

function sec(mx, my) {
  ekranGuncelle();
  let enIyi = null;
  let skor = Infinity;
  for (const g of sira) {
    if (!g.sok) continue;
    const dx = g.sx - mx;
    const dy = g.sy - my;
    if (dx > 50 || dx < -50 || dy > 50 || dy < -50) continue;
    const isabetR = Math.max(9, g.rPx * 1.6 + 4);
    const d = Math.sqrt(dx * dx + dy * dy);
    if (d > isabetR) continue;
    // güneşin arkasında ve diskin içinde kalan gezegen tıklanmaz
    if (g.derinlik > gunesDerinlik && Math.hypot(g.sx - gunesSx, g.sy - gunesSy) < gunesRpx) continue;
    const s = (d / isabetR + 0.15) / (0.35 + g.solukG) + g.derinlik * 1e-5;
    if (s < skor) {
      skor = s;
      enIyi = g.id;
    }
  }
  if (!enIyi && Math.hypot(mx - gunesSx, my - gunesSy) <= gunesRpx + 6) enIyi = SEF_ID;
  uzerindeAyarla(enIyi, mx, my);
  return enIyi;
}

function uzerindeAyarla(id, mx, my) {
  uzerindeId = id;
  tuval.dataset.uzerinde = id ? "true" : "false";
  if (!id) {
    etiket.ipucuGizle();
    return;
  }
  if (id === SEF_ID) {
    etiket.ipucuGoster("Şef: özeti ve dosya haritasını aç", mx, my, gen);
    return;
  }
  const g = gezegenler.get(id);
  if (g) etiket.ipucuGoster(`${g.ad}, ${g.modelAd}, ${(DURUM_METIN[g.durum] || g.durum).toLocaleLowerCase("tr")}`, mx, my, gen);
}

// ---------- etiket yerleşimi ----------

const KUTU_MAX = 64;
const kutular = new Float32Array(KUTU_MAX * 4);
let kutuN = 0;
function kutuEkle(a, b, c, d) {
  if (kutuN >= KUTU_MAX) return;
  const o = kutuN * 4;
  kutular[o] = a;
  kutular[o + 1] = b;
  kutular[o + 2] = c;
  kutular[o + 3] = d;
  kutuN += 1;
}
function carpisir(a, b, c, d) {
  for (let i = 0; i < kutuN; i += 1) {
    const o = i * 4;
    if (a < kutular[o + 2] && c > kutular[o] && b < kutular[o + 3] && d > kutular[o + 1]) return true;
  }
  return false;
}
const siraEt = [];
function etiketleriYerlestir() {
  kutuN = 0;
  // Şef hapı: güneşin hemen altında
  const sO = etiket.sefO;
  etiket.olc(sO);
  const hy = gunesSy + gunesRpx + 10;
  etiket.konum(sO, gunesSx, hy, true, 1);
  kutuEkle(gunesSx - sO.w / 2 - 4, hy - 2, gunesSx + sO.w / 2 + 4, hy + sO.h + 2);
  const aO = etiket.sefAltO;
  etiket.olc(aO);
  // önden geçen (güneşten kameraya yakın) gezegen sayacın ya da hapın üstüne binerse sayaç solar
  const ay = hy + sO.h + 4;
  let sayacOp = 1;
  for (const g of sira) {
    if (!g.sok || g.derinlik >= gunesDerinlik) continue;
    const r = g.rPx * 1.4 + 3;
    const ust = hy - r;
    const alt = ay + aO.h + r;
    const sol = gunesSx - Math.max(aO.w, sO.w) / 2 - r;
    const sag = gunesSx + Math.max(aO.w, sO.w) / 2 + r;
    if (g.sx > sol && g.sx < sag && g.sy > ust && g.sy < alt) sayacOp = 0.12;
  }
  etiket.konum(aO, gunesSx, ay, true, sayacOp);
  kutuEkle(gunesSx - aO.w / 2 - 4, hy + sO.h + 2, gunesSx + aO.w / 2 + 4, hy + sO.h + 4 + aO.h);
  kutuEkle(gunesSx - gunesRpx, gunesSy - gunesRpx, gunesSx + gunesRpx, gunesSy + gunesRpx);

  siraEt.length = 0;
  for (const g of sira) siraEt.push(g);
  siraEt.sort((a, b) => a.derinlik - b.derinlik);
  for (const g of siraEt) {
    const o = etiket.oge(g.id);
    const durumMetin = (DURUM_METIN[g.durum] || g.durum).toLocaleLowerCase("tr");
    etiket.metin(g.id, g.ad, `${g.modelAd}, ${durumMetin}`, `${g.ad}, ${g.modelAd}, ${durumMetin}: ayrıntıyı aç`);
    const goster = g.durum === "calisiyor" || g.id === uzerindeId || g.id === seciliId || (vurguSet && vurguSet.has(g.id));
    if (!goster || !g.sok) {
      etiket.konum(o, g.sx, g.sy, false, 0);
      continue;
    }
    etiket.olc(o);
    const w = o.w + 6;
    const h = o.h + 2;
    const rel = (g.derinlik - st.dist) / 100;
    let op = clamp(0.92 - 0.35 * rel, 0.5, 1) * (0.25 + 0.75 * g.solukG);
    if (g.derinlik > gunesDerinlik && Math.hypot(g.sx - gunesSx, g.sy - gunesSy) < gunesRpx * 1.4) op *= 0.3;
    let yer = NaN;
    for (let j = 0; j < DY.length; j += 1) {
      const y0 = g.sy + g.rPx + 5 + DY[j] * h * 0.6;
      const a = g.sx - w / 2;
      if (!carpisir(a, y0, a + w, y0 + h)) {
        yer = y0;
        kutuEkle(a, y0, a + w, y0 + h);
        break;
      }
    }
    if (yer === yer) etiket.konum(o, g.sx, yer, true, op);
    else etiket.konum(o, g.sx, g.sy + g.rPx + 5, true, op * 0.1);
  }
}

// ---------- döngü ----------

function gecersiz() {
  gerek = true;
  if (!raf && !birakildi && !kayip && !document.hidden) {
    sonKare = 0;
    raf = requestAnimationFrame(kare);
  }
}

function kare(simdi) {
  raf = 0;
  if (birakildi || kayip || document.hidden) return;
  const surekli = sonKare > 0;
  const dt = surekli ? Math.min(0.1, (simdi - sonKare) / 1000) : 1 / 60;
  sonKare = simdi;
  gerek = false;
  const t0 = performance.now();
  const devam = tik(dt, simdi);
  const ms = performance.now() - t0;
  sonCizimMs = ms;
  cizimToplam += ms;
  cizimAdet += 1;
  toplamKare += 1;
  if (devam || gerek) {
    raf = requestAnimationFrame(kare);
    fpsOlc(simdi, surekli);
  } else {
    sonKare = 0;
    fpsKare = 0;
    fpsBas = 0;
  }
}

/** Uyarlanabilir DPR: sürekli çizimde 3 sn üst üste < 50 fps → pr -= 0.25 (taban 1), geri yükseltme yok */
function fpsOlc(simdi, surekli) {
  if (!surekli || !fpsBas) {
    fpsBas = simdi;
    fpsKare = 0;
    return;
  }
  fpsKare += 1;
  const aralik = simdi - fpsBas;
  if (aralik < 1000) return;
  const fps = (fpsKare * 1000) / aralik;
  fpsKare = 0;
  fpsBas = simdi;
  tuval.dataset.kareHizi = String(Math.round(fps));
  if (fps < 50) {
    yavasSn += 1;
    if (yavasSn >= 3) {
      yavasSn = 0;
      if (pr > 1) {
        prCap = Math.max(1, pr - 0.25);
        boyutla();
      }
    }
  } else yavasSn = 0;
}

function tik(dt, simdi) {
  const canli = !azHareket;
  let calisan = 0;
  for (const g of sira) if (g.durum === "calisiyor") calisan += 1;
  if (canli) {
    zaman += dt;
    if (calisan > 0) gunesZaman += dt;
  }
  solmaT = azHareket ? 1 : Math.min(1, solmaT + dt / 2.6);
  const solma = easeInOut(solmaT);
  let hareketli = solmaT < 1;

  // --- gezegen durumu ---
  const secili = seciliId && seciliId !== SEF_ID ? gezegenler.get(seciliId) : null;
  for (const g of sira) {
    if (g.gecisBas !== null) {
      const t = Math.min(1, (simdi - g.gecisBas) / GECIS_MS);
      gorselUygula(g, easeInOut(t));
      if (t >= 1) g.gecisBas = null;
      else hareketli = true;
    }
    if (canli && g.durum !== "hata") g.aci += acisalHiz(g.r) * dt;
    if (canli && g.durum === "calisiyor") g.donusFaz += dt * 0.9;
    const c = Math.cos(g.aci) * g.r;
    const s = Math.sin(g.aci) * g.r;
    g.x = g.ux * c + g.vx * s;
    g.y = g.uy * c + g.vy * s;
    g.z = g.uz * c + g.vz * s;
    const vHedef = g.id === uzerindeId || g.id === seciliId || (vurguSet && vurguSet.has(g.id)) ? 1 : 0;
    const vk = 1 - Math.exp(-dt * 10);
    g.vurguG += (Math.max(vHedef, g.parlama) - g.vurguG) * vk;
    g.parlama = canli ? g.parlama * Math.exp(-dt * 10) : 0;
    if (g.parlama < 0.003) g.parlama = 0;
    let sHedef = 1;
    if (secili) sHedef = g === secili ? 1 : 0.25;
    else if (vurguSet) sHedef = vurguSet.has(g.id) ? 1 : 0.25;
    g.solukG += (sHedef - g.solukG) * (1 - Math.exp(-dt * 4));
    if (Math.abs(sHedef - g.solukG) < 0.003) g.solukG = sHedef;
    else hareketli = true;
    if (Math.abs(vHedef - g.vurguG) > 0.01 || g.parlama > 0) hareketli = true;
    g.hataG = g.hata * (canli ? 0.8 + 0.2 * Math.sin((zaman * Math.PI * 2) / 1.2) : 1);
  }

  // --- kamera ---
  if (st.tween) {
    const tw = st.tween;
    tw.t += dt / tw.sure;
    const k = easeInOut(Math.min(1, tw.t));
    if (secili) tw.to.target.set(secili.x, secili.y, secili.z);
    st.theta = lerp(tw.from.theta, tw.to.theta, k);
    st.phi = lerp(tw.from.phi, tw.to.phi, k);
    if (tw.to.dist !== undefined) {
      st.dist = lerp(tw.from.dist, tw.to.dist, k);
      st.distGoal = st.dist;
    }
    st.target.lerpVectors(tw.from.target, tw.to.target, k);
    if (tw.t >= 1) st.tween = null;
    hareketli = true;
  } else {
    if (secili) st.target.set(secili.x, secili.y, secili.z);
    if (!st.dragging) {
      st.theta += st.vTheta * dt;
      st.phi = clamp(st.phi + st.vPhi * dt, -1.45, 1.45);
      const sonum = Math.exp(-dt * 4.5);
      st.vTheta *= sonum;
      st.vPhi *= sonum;
      if (Math.abs(st.vTheta) < 1e-4) st.vTheta = 0;
      if (Math.abs(st.vPhi) < 1e-4) st.vPhi = 0;
      if (st.vTheta || st.vPhi) hareketli = true;
      if (canli && calisan > 0 && !secili) st.theta += OTO_HIZ * dt;
    } else hareketli = true;
  }
  if (!st.tween || st.tween.to.dist === undefined) {
    st.dist += (st.distGoal - st.dist) * (1 - Math.exp(-dt * 7));
    if (Math.abs(st.distGoal - st.dist) > 0.05) hareketli = true;
    else st.dist = st.distGoal;
  }
  st.ofs += (st.ofsGoal - st.ofs) * (azHareket ? 1 : 1 - Math.exp(-dt * 6));
  if (Math.abs(st.ofsGoal - st.ofs) > 0.3) hareketli = true;
  else st.ofs = st.ofsGoal;
  kameraUygula();

  // --- güneş ---
  const kHedef = (calisan > 0 ? 1 : 0.6) * (seciliId === SEF_ID ? 1.3 : 1);
  korona += (kHedef - korona) * (azHareket ? 1 : 1 - Math.exp(-dt * 4));
  if (Math.abs(kHedef - korona) > 0.003) hareketli = true;
  else korona = kHedef;
  gunesParlama = canli ? gunesParlama * Math.exp(-dt * 5) : 0;
  if (gunesParlama < 0.003) gunesParlama = 0;
  else hareketli = true;

  if (secimBekliyor && simdi - sonSecim >= SECIM_ARALIK) {
    secimBekliyor = false;
    sonSecim = simdi;
    sec(secimX, secimY);
  } else if (secimBekliyor) hareketli = true;

  ekranGuncelle();

  // --- çizim tamponları ---
  arka.guncelle(kamera, dt, zaman, solma, canli);
  kuyruklu.guncelle(zaman, solma, pr);
  gunes.guncelle({ kamera, zaman: gunesZaman, korona, parlama: gunesParlama, solma, pr, R: gunesEtkinR });
  const gu = gezegenCizim.u;
  gu.uPR.value = pr;
  gu.uViewH.value = yuk;
  gu.uSolma.value = solma;
  gu.uGunesDerinlik.value = gunesDerinlik;
  gu.uGunesPx.value.set(gunesSx * pr, (yuk - gunesSy) * pr);
  gu.uGunesRpx.value = gunesRpx * pr;
  gezegenCizim.yaz(sira);
  yorungeYaz(secili);
  yorungeler.u.uSolma.value = solma;
  atimlar.u.uSolma.value = solma;
  atimlar.bU.uPR.value = pr;
  if (atimlar.guncelle(simdi, ATIM_MS, gunesEtkinR)) hareketli = true;
  baglantiYaz(secili, solma);

  renderer.render(sahne, kamera);

  if (!sonKam.equals(kamera.position) || etiketKirli || calisan > 0 || hareketli) {
    sonKam.copy(kamera.position);
    etiketKirli = false;
    etiketleriYerlestir();
  }

  const girdiVar = !azHareket && simdi - sonGirdi < GIRDI_SURE;
  return (canli && calisan > 0) || hareketli || girdiVar;
}

const YORUNGE_RENK = [1.0, 0.97, 0.93];
function yorungeYaz(secili) {
  for (let i = 0; i < sira.length; i += 1) {
    const g = sira[i];
    if (Math.abs(g.halkaR - g.r) > 0.01) {
      yorungeler.halka(i, g);
      g.halkaR = g.r;
    }
    let renk = YORUNGE_RENK;
    let a = g.durum === "calisiyor" ? 0.045 : 0.03;
    if (g.id === seciliId || g.id === uzerindeId) {
      renk = g.renkModel || modelRengi(g.model);
      a = 0.12;
    } else if (secili || vurguSet) {
      a *= vurguSet && vurguSet.has(g.id) ? 1 : 0.1 + 0.9 * (g.solukG - 0.25) / 0.75;
    }
    const anahtar = `${renk[0]},${renk[1]},${renk[2]},${a.toFixed(3)}`;
    if (anahtar !== g.gorunumAnahtar) {
      g.gorunumAnahtar = anahtar;
      yorungeler.gorunum(i, renk[0], renk[1], renk[2], a);
    }
  }
  yorungeler.adet(sira.length);
}

const bagTampon = [];
function baglantiYaz(secili, solma) {
  bagTampon.length = 0;
  for (const b of baglantiListe) {
    const p = gezegenler.get(b.kaynak);
    const q = gezegenler.get(b.hedef);
    if (!p || !q) continue;
    let a = 0.85 * Math.min(p.solukG, q.solukG) ** 0.5;
    if (secili && p !== secili && q !== secili) a *= 0.35;
    bagTampon.push({ p, q, renk: b.tur === "duzeltme" ? renkler.duzeltme : renkler.denetim, a });
  }
  bagCizim.u.uSolma.value = solma;
  bagCizim.u.uZaman.value = zaman;
  bagCizim.guncelle(bagTampon);
}

function boyutla() {
  if (birakildi) return;
  gen = Math.max(1, kap.clientWidth);
  yuk = Math.max(1, kap.clientHeight);
  pr = Math.min(window.devicePixelRatio || 1, 2, prCap);
  renderer.setPixelRatio(pr);
  renderer.setSize(gen, yuk, false);
  kamera.aspect = gen / yuk;
  kamera.updateProjectionMatrix();
  arka.pr(pr);
  if (st.evde && !st.tween) st.dist = st.distGoal = homeDist();
  etiketKirli = true;
  gecersiz();
}

function ariaGuncelle() {
  let calisan = 0;
  for (const g of gezegenler.values()) if (g.durum === "calisiyor") calisan += 1;
  const n = gezegenler.size;
  const metin = n === 0 ? "Orkestrasyon sahnesi: ajan yok" : `Orkestrasyon sahnesi: ${n} ajan, ${calisan} tanesi çalışıyor`;
  if (tuval.getAttribute("aria-label") !== metin) tuval.setAttribute("aria-label", metin);
  etiket.sefMetin(n === 0 ? "Ajan bekleniyor" : "Şef", n === 0 ? "" : calisan > 0 ? `${calisan} / ${n} ajan çalışıyor` : `${n} ajan tamamlandı`);
  etiket.lejant(baglantiListe.some((b) => gezegenler.has(b.kaynak) && gezegenler.has(b.hedef)));
}

function panelOfseti() {
  const v = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--panel-w")) || 460;
  // panel sahnenin sağını örter: içerik görünen sol bölgenin ortasına kaysın
  return Math.min(v + 12, gen * 0.5) / 2;
}

// ---------- dışa açık API (sahne2d ile aynı) ----------

// ---------- yaşam döngüsü: dinleyiciler, bağlam kaybı, temizlik ----------

const KAYIP_BEKLEME_MS = 3000; // bağlam bu sürede geri gelmezse 2B sahneye düşülür
let mq = null;
let ro = null;
let kayip = false;
let kayipZaman = 0;
let onKayip = null;

function hareketTercihi(e) {
  azHareket = e.matches;
  gecersiz();
}

function gorunurluk() {
  if (document.hidden) {
    if (raf) cancelAnimationFrame(raf);
    raf = 0;
    sonKare = 0;
  } else gecersiz();
}

function baglamKaybi(e) {
  e.preventDefault(); // tarayıcı bağlamı geri verebilsin
  kayip = true;
  if (raf) cancelAnimationFrame(raf);
  raf = 0;
  sonKare = 0;
  clearTimeout(kayipZaman);
  kayipZaman = setTimeout(() => {
    if (kayip && !birakildi) onKayip?.();
  }, KAYIP_BEKLEME_MS);
}

function baglamGeldi() {
  // three.js kendi durumunu yeniden kurar; tamponlar ve dokular bir sonraki çizimde yeniden yüklenir
  kayip = false;
  clearTimeout(kayipZaman);
  for (const g of sira) {
    g.halkaR = -1;
    g.gorunumAnahtar = "";
  }
  etiketKirli = true;
  gecersiz();
}

/** Bütün dinleyicileri, gözlemciyi, DOM katmanını ve GPU kaynaklarını bırakır (yarım kurulumda da güvenli). */
export function sahneBirak() {
  birakildi = true;
  if (raf) cancelAnimationFrame(raf);
  raf = 0;
  clearTimeout(kayipZaman);
  mq?.removeEventListener("change", hareketTercihi);
  ro?.disconnect();
  ro = null;
  document.removeEventListener("visibilitychange", gorunurluk);
  window.removeEventListener("pointermove", hareket);
  window.removeEventListener("pointerup", birakti);
  for (const ad of ["pointermove", "pointerdown", "wheel", "keydown"]) {
    window.removeEventListener(ad, girdi, { capture: true });
  }
  if (tuval) {
    tuval.removeEventListener("pointerdown", basildi);
    tuval.removeEventListener("pointerleave", ayrildi);
    tuval.removeEventListener("wheel", tekerlek);
    tuval.removeEventListener("webglcontextlost", baglamKaybi);
    tuval.removeEventListener("webglcontextrestored", baglamGeldi);
  }
  etiket?.katman.remove();
  for (const p of [arka, kuyruklu, gunes, gezegenCizim, yorungeler, atimlar, bagCizim]) {
    try {
      p?.birak();
    } catch {
      // kayıp bağlamda bırakma hata verebilir; yok sayılır
    }
  }
  if (renderer) {
    renderer.dispose();
    if (!kayip) renderer.forceContextLoss?.(); // zaten kayıpsa uzantı yoktur, uyarı vermesin
  }
  gezegenler.clear();
  sira = [];
}

/**
 * secenek.onKayip: WebGL bağlamı kaybolup geri gelmezse çağrılır (seçici 2B sahneye geçer).
 * Kurulum yarıda hata verirse kurulan her şey bırakılır ve hata yukarı iletilir.
 */
export function sahneKur(el, onSec, secenek = {}) {
  tuval = el;
  kap = el.parentElement;
  secimFn = onSec;
  onKayip = secenek.onKayip || null;
  birakildi = false;
  try {
    kur();
  } catch (e) {
    sahneBirak();
    throw e;
  }
}

function kur() {
  mq = window.matchMedia("(prefers-reduced-motion: reduce)");
  azHareket = mq.matches;
  mq.addEventListener("change", hareketTercihi);

  renderer = new THREE.WebGLRenderer({ canvas: tuval, antialias: true, alpha: false, powerPreference: "high-performance" });
  renderer.setClearColor(0x000000, 1);
  renderer.outputColorSpace = THREE.LinearSRGBColorSpace;
  renderer.toneMapping = THREE.NoToneMapping;
  tuval.classList.add("gs-tuval");
  tuval.addEventListener("webglcontextlost", baglamKaybi);
  tuval.addEventListener("webglcontextrestored", baglamGeldi);

  Object.assign(renkler, {
    opus: cssRenk("--c-opus", "#a368f2"),
    sonnet: cssRenk("--c-sonnet", "#2f89ff"),
    haiku: cssRenk("--c-haiku", "#22df8f"),
    fable: cssRenk("--c-fable", "#ff7a24"),
    diger: cssRenk("--c-diger", "#8a8a8e"),
    bitti: cssRenk("--c-bitti", "#9a9a9c"),
    hata: cssRenk("--c-hata", "#ff5d6c"),
    denetim: cssRenk("--c-denetim", "#ffc98a"),
    duzeltme: cssRenk("--c-duzeltme", "#9fe6f0"),
  });

  sahne = new THREE.Scene();
  kamera = new THREE.PerspectiveCamera(FOV, 1, 0.5, 6000);
  const R = rng("ajan-izleyici");
  arka = arkaplanKur(R);
  kuyruklu = kuyrukluKur(R, 3);
  gunes = gunesKur(R);
  gezegenCizim = gezegenlerKur();
  gezegenCizim.u.uHataRenk.value.set(...renkler.hata);
  yorungeler = yorungelerKur();
  atimlar = atimlarKur();
  bagCizim = baglantilarKur();
  sahne.add(...arka.nesneler, kuyruklu.grup, yorungeler.grup, bagCizim.nesne, gunes.suru, gunes.mesh, atimlar.grup, gezegenCizim.grup);
  etiket = etiketlerKur(kap, { onSec: (id, oge) => secimFn(id, oge) });

  tuval.addEventListener("pointerdown", basildi);
  window.addEventListener("pointermove", hareket);
  window.addEventListener("pointerup", birakti);
  tuval.addEventListener("pointerleave", ayrildi);
  tuval.addEventListener("wheel", tekerlek, { passive: false });
  for (const ad of ["pointermove", "pointerdown", "wheel", "keydown"]) {
    window.addEventListener(ad, girdi, { passive: true, capture: true });
  }
  document.addEventListener("visibilitychange", gorunurluk);
  ro = new ResizeObserver(() => boyutla());
  ro.observe(kap);
  document.fonts?.ready.then(() => {
    if (birakildi) return;
    etiketKirli = true;
    gecersiz();
  });

  boyutla();
  st.dist = st.distGoal = homeDist();
  ariaGuncelle();
  // İlk kare koşulsuz (pencere odaksız açılsa bile ekranda bir şey olsun)
  tik(0, performance.now());
  toplamKare += 1;
  requestAnimationFrame(() => {
    if (birakildi) return;
    tuval.classList.add("gs-in");
    etiket.goster();
  });
  gecersiz();
}

export function sahneAjanlar(ajanlar) {
  gezegenler.clear();
  etiket.temizle();
  atimlar.temizle();
  const simdi = performance.now();
  ajanlar.forEach((a, i) => gezegenler.set(a.id, gezegenOlustur(a, i, simdi, false)));
  for (const g of gezegenler.values()) g.halkaR = -1;
  yerlesim(simdi, true);
  for (const g of sira) g.gorunumAnahtar = "";
  if (seciliId && seciliId !== SEF_ID && !gezegenler.has(seciliId)) seciliId = null;
  if (st.evde && !st.tween) st.distGoal = homeDist();
  ariaGuncelle();
  gecersiz();
}

export function sahneAjan(ajan) {
  if (ajan.id === SEF_ID) return;
  const simdi = performance.now();
  let g = gezegenler.get(ajan.id);
  if (!g) {
    g = gezegenOlustur(ajan, gezegenler.size, simdi, !azHareket);
    g.bas = { renk: g.renk.slice(), parlak: g.parlak, boyut: g.boyut, atmos: 0, hata: 0, r: g.r };
    g.rHedef = g.r;
    g.gorselDegisti = true;
    gezegenler.set(ajan.id, g);
  } else {
    const yeniAdim = ajan.aracSayisi || 0;
    if (g.durum !== ajan.durum || g.model !== (ajan.model || "diger") || Math.abs(yeniAdim - g.adim) >= 5) {
      g.gorselDegisti = true;
    }
    g.durum = ajan.durum;
    g.model = ajan.model || "diger";
    g.adim = yeniAdim;
    g.ad = kisalt(ajan.aciklama || ajan.tur || "Adsız görev");
    g.modelAd = modelAdi(ajan.model, ajan.modelTam);
    if (g.durum !== "calisiyor") atimlar.temizle(g);
  }
  yerlesim(simdi, false);
  if (st.evde && !st.tween) st.distGoal = homeDist();
  ariaGuncelle();
  gecersiz();
}

export function sahneAtim(ajanId) {
  if (azHareket) return;
  if (ajanId === SEF_ID) {
    gunesParlama = 1;
    gecersiz();
    return;
  }
  const g = gezegenler.get(ajanId);
  if (g && g.durum === "calisiyor") {
    atimlar.ekle(g, performance.now());
    gecersiz();
  }
}

export function sahneSecimi(id) {
  const onceki = seciliId;
  seciliId = id;
  etiket.sefSecili(id === SEF_ID);
  st.ofsGoal = id ? panelOfseti() : 0;
  if (id && id !== SEF_ID) {
    const g = gezegenler.get(id);
    if (g && onceki !== id) gezegeneUc(g);
  } else if (onceki !== id && (id === SEF_ID || (onceki && onceki !== SEF_ID))) {
    eveDon();
  }
  etiketKirli = true;
  gecersiz();
}

export function sahneBaglantilar(liste) {
  baglantiListe = Array.isArray(liste) ? liste : [];
  ariaGuncelle();
  gecersiz();
}

export function sahneVurgu(idler) {
  vurguSet = idler && idler.length ? new Set(idler) : null;
  etiketKirli = true;
  gecersiz();
}

export function sahneOlcum() {
  const ort = cizimAdet ? cizimToplam / cizimAdet : 0;
  return { tur: "3b", kareler: toplamKare, cizimMs: sonCizimMs, ortalamaMs: ort, dpr: pr, dongu: raf !== 0,
    gunes: [gunesSx, gunesSy, gunesRpx, gunesEtkinR], kamera: [st.theta, st.phi, st.dist, st.ofs] };
}

export function sahneOlcumSifirla() {
  cizimToplam = 0;
  cizimAdet = 0;
}
