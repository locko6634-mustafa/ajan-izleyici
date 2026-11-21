// Yörünge sahnesi (Canvas 2D): WebGL açılamazsa kullanılan yedek sahne
// Şef ortada çekirdek; çalışan ajanlar iç yörüngede, bitenler dış yörüngede.
// Kare hızı: çalışan ajan ya da süren animasyon varken ekran yenilemesiyle (vsync),
// hiçbir şey hareket etmiyorsa çizim yok (yalnız olayda tek kare), sekme gizliyken çizim yok,
// prefers-reduced-motion'da yalnız veri değişince tek statik kare.

import { SEF_ID } from "./durum.js";

const SEF_YARICAP = 44; // şefe tıklama/halka yarıçapı (px)
const toplamGezegen = () => gezegenler.size;
const ATIM_MS = 900;
const GECIS_MS = 1600;
const EGIM = 0.36; // yörünge elipsinin dikey oranı (perspektif)
const IC_TUR_SN = 80;
const DIS_TUR_SN = 240;
const ETIKET_MAX = 30;

let tuval = null;
let ctx = null;
let gen = 0;
let yuk = 0;
let dpr = 1;
let renkler = {};
let secimFn = () => {};
let seciliId = null;
let uzerindeId = null;
let vurgulu = null; // Set<id> | null (dosya haritasından)
let baglantilar = [];
let sefParlama = 0;

const gezegenler = new Map(); // id -> Gezegen
const sprite = new Map(); // renk -> offscreen canvas
let cekirdekSprite = null;
let yildizKatmani = null;
let yanipSonen = [];

let icDonus = 0;
let disDonus = 0;
let sonKare = 0;
let rafId = 0;
let dongu = false; // önceki kare bir sonrakini istedi mi
let sonCalisan = 0;
let azHareket = false;
let kareSayaci = 0;
let olcumBaslangic = 0;
let etiketYazi = "500 11px sans-serif";
let sefYazi = "600 13px sans-serif";
let altYazi = "400 11px sans-serif";

// ---------- yardımcılar ----------

function cssRenk(ad, yedek) {
  const v = getComputedStyle(document.documentElement).getPropertyValue(ad).trim();
  return v || yedek;
}

function rgb(hex) {
  const h = hex.replace("#", "");
  const n = parseInt(h.length === 3 ? h.replace(/./g, "$&$&") : h, 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

function rgba(hex, a) {
  const [r, g, b] = rgb(hex);
  return `rgba(${r},${g},${b},${a})`;
}

const kolay = (t) => 1 - Math.pow(1 - t, 3);
const kisalt = (s) => (s.length > ETIKET_MAX ? `${s.slice(0, ETIKET_MAX - 1).trimEnd()}…` : s);

function aciFarki(a, b) {
  let d = (b - a) % (Math.PI * 2);
  if (d > Math.PI) d -= Math.PI * 2;
  if (d < -Math.PI) d += Math.PI * 2;
  return d;
}

/** Bir renk için ışıklı gezegen görüntüsü (bir kez çizilir, sonra drawImage) */
function gezegenSprite(renk) {
  let c = sprite.get(renk);
  if (c) return c;
  const S = 128;
  c = document.createElement("canvas");
  c.width = c.height = S;
  const g = c.getContext("2d");
  const m = S / 2;
  const hale = g.createRadialGradient(m, m, 0, m, m, m);
  hale.addColorStop(0, rgba(renk, 0.55));
  hale.addColorStop(0.18, rgba(renk, 0.32));
  hale.addColorStop(0.45, rgba(renk, 0.08));
  hale.addColorStop(1, rgba(renk, 0));
  g.fillStyle = hale;
  g.fillRect(0, 0, S, S);
  const R = 13;
  const disk = g.createRadialGradient(m - R * 0.35, m - R * 0.4, R * 0.1, m, m, R);
  disk.addColorStop(0, "rgba(255,255,255,0.95)");
  disk.addColorStop(0.35, rgba(renk, 1));
  disk.addColorStop(1, rgba(renk, 0.75));
  g.fillStyle = disk;
  g.beginPath();
  g.arc(m, m, R, 0, Math.PI * 2);
  g.fill();
  sprite.set(renk, c);
  return c;
}

function cekirdekOlustur() {
  const S = 256;
  const c = document.createElement("canvas");
  c.width = c.height = S;
  const g = c.getContext("2d");
  const m = S / 2;
  const renk = renkler.cekirdek;
  const hale = g.createRadialGradient(m, m, 0, m, m, m);
  hale.addColorStop(0, "rgba(255,255,255,1)");
  hale.addColorStop(0.07, rgba(renk, 0.95));
  hale.addColorStop(0.16, rgba(renk, 0.35));
  hale.addColorStop(0.4, rgba(renk, 0.08));
  hale.addColorStop(1, rgba(renk, 0));
  g.fillStyle = hale;
  g.fillRect(0, 0, S, S);
  return c;
}

/** Sabit yıldız tozu tek katmana çizilir; yanıp sönenler az sayıda ve ayrı */
function yildizlariOlustur() {
  yildizKatmani = document.createElement("canvas");
  yildizKatmani.width = Math.max(1, Math.round(gen * dpr));
  yildizKatmani.height = Math.max(1, Math.round(yuk * dpr));
  const g = yildizKatmani.getContext("2d");
  g.scale(dpr, dpr);
  let tohum = 7;
  const rnd = () => ((tohum = (tohum * 16807) % 2147483647) / 2147483647);
  const adet = Math.round((gen * yuk) / 2600);
  for (let i = 0; i < adet; i += 1) {
    const x = rnd() * gen;
    const y = rnd() * yuk;
    const r = rnd() < 0.92 ? 0.5 + rnd() * 0.5 : 1 + rnd() * 0.5;
    g.fillStyle = `rgba(255,255,255,${0.08 + rnd() * 0.32})`;
    g.beginPath();
    g.arc(x, y, r, 0, Math.PI * 2);
    g.fill();
  }
  yanipSonen = [];
  const yanip = Math.min(36, Math.round(adet / 8));
  for (let i = 0; i < yanip; i += 1) {
    yanipSonen.push({ x: rnd() * gen, y: rnd() * yuk, r: 0.7 + rnd() * 0.8, hiz: 0.25 + rnd() * 0.6, faz: rnd() * 6.28 });
  }
}

let dprSorgu = null;
let dprDeger = 0;

/** Pencere başka DPR'lı ekrana taşınırsa yeniden boyutla (tek dinleyici) */
function dprIzle() {
  if (dprSorgu && dprDeger === window.devicePixelRatio) return;
  dprSorgu?.removeEventListener("change", boyutla);
  dprDeger = window.devicePixelRatio;
  dprSorgu = window.matchMedia(`(resolution: ${dprDeger}dppx)`);
  dprSorgu.addEventListener("change", boyutla);
}

function boyutla() {
  const kutu = tuval.getBoundingClientRect();
  dpr = Math.min(window.devicePixelRatio || 1, 2);
  gen = Math.max(1, kutu.width);
  yuk = Math.max(1, kutu.height);
  tuval.width = Math.round(gen * dpr);
  tuval.height = Math.round(yuk * dpr);
  yildizlariOlustur();
  dprIzle();
  istek(true);
}

function geometri() {
  const cx = gen / 2;
  const cy = yuk * 0.56;
  const ic = Math.min(gen * 0.23, (yuk * 0.4) / EGIM, 290);
  const dis = Math.min(ic * 1.6, gen * 0.44, (yuk * 0.48) / EGIM);
  return { cx, cy, ic: Math.max(ic, 90), dis: Math.max(dis, 140) };
}

// ---------- gezegen durumu ----------

function gezegenRengi(g) {
  if (g.durum === "durduruldu") return renkler.diger;
  return renkler[g.model] || renkler.diger;
}

function yerlesimiYenile() {
  const ic = [];
  const dis = [];
  for (const g of gezegenler.values()) (g.durum === "calisiyor" ? ic : dis).push(g);
  ic.forEach((g, i) => {
    g.hedefFaz = (Math.PI * 2 * i) / ic.length;
    g.serit = ic.length > 6 ? i % 2 : 0;
  });
  dis.forEach((g, i) => {
    g.hedefFaz = (Math.PI * 2 * i) / dis.length + 0.4;
    g.serit = 0;
  });
}

function gezegenYaz(ajan, simdi) {
  let g = gezegenler.get(ajan.id);
  const calisiyor = ajan.durum === "calisiyor";
  if (!g) {
    g = {
      id: ajan.id,
      model: ajan.model,
      durum: ajan.durum,
      etiket: kisalt(ajan.aciklama || ajan.tur || ""),
      faz: null,
      hedefFaz: 0,
      serit: 0,
      // 0 = iç yörünge (çalışıyor), 1 = dış yörünge (bitti)
      gecis: calisiyor ? 0 : 1,
      gecisBas: null,
      gecisYon: calisiyor ? 0 : 1,
      parlama: 0,
      atimlar: [],
      x: 0,
      y: 0,
      r: 0,
    };
    gezegenler.set(ajan.id, g);
  } else if (g.durum !== ajan.durum) {
    const yeniYon = calisiyor ? 0 : 1;
    if (yeniYon !== g.gecisYon) {
      g.gecisBas = simdi;
      g.gecisBaslangicDeger = g.gecis;
      g.gecisYon = yeniYon;
    }
  }
  g.model = ajan.model;
  g.durum = ajan.durum;
  g.etiket = kisalt(ajan.aciklama || ajan.tur || "");
  return g;
}

// ---------- çizim ----------

function ciz(simdi) {
  // döngü durmuşken çizilen tek karede dönüş ilerlemez (gezegenler sıçramaz)
  const dt = dongu && sonKare ? Math.min(0.1, (simdi - sonKare) / 1000) : 0;
  sonKare = simdi;
  if (!azHareket) {
    icDonus += (dt * Math.PI * 2) / IC_TUR_SN;
    disDonus += (dt * Math.PI * 2) / DIS_TUR_SN;
  }

  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.globalCompositeOperation = "source-over";
  ctx.globalAlpha = 1;
  ctx.clearRect(0, 0, gen, yuk);
  if (yildizKatmani) ctx.drawImage(yildizKatmani, 0, 0, gen, yuk);

  // yanıp sönen yıldız tozu
  const sn = simdi / 1000;
  ctx.fillStyle = "#fff";
  for (const y of yanipSonen) {
    const a = azHareket ? 0.35 : 0.08 + 0.5 * (0.5 + 0.5 * Math.sin(sn * y.hiz + y.faz)) ** 3;
    ctx.globalAlpha = a;
    ctx.fillRect(y.x - y.r / 2, y.y - y.r / 2, y.r, y.r);
  }
  ctx.globalAlpha = 1;

  const { cx, cy, ic, dis } = geometri();

  // yörüngeler
  ctx.lineWidth = 1;
  ctx.strokeStyle = "rgba(255,255,255,0.075)";
  ctx.beginPath();
  ctx.ellipse(cx, cy, ic, ic * EGIM, 0, 0, Math.PI * 2);
  ctx.stroke();
  ctx.strokeStyle = "rgba(255,255,255,0.035)";
  ctx.beginPath();
  ctx.ellipse(cx, cy, ic * 0.45, ic * 0.45 * EGIM, 0, 0, Math.PI * 2);
  ctx.stroke();
  ctx.strokeStyle = "rgba(255,255,255,0.05)";
  ctx.beginPath();
  ctx.ellipse(cx, cy, dis, dis * EGIM, 0, 0, Math.PI * 2);
  ctx.stroke();

  // gezegen konumları
  let calisan = 0;
  let animasyon = false;
  const liste = [];
  for (const g of gezegenler.values()) {
    if (g.faz === null) g.faz = g.hedefFaz;
    if (azHareket) g.faz = g.hedefFaz;
    else {
      const d = aciFarki(g.faz, g.hedefFaz);
      if (Math.abs(d) > 0.002) {
        g.faz += d * Math.min(1, dt * 1.6);
        animasyon = true;
      } else g.faz = g.hedefFaz;
    }
    if (g.gecisBas !== null) {
      const t = azHareket ? 1 : Math.min(1, (simdi - g.gecisBas) / GECIS_MS);
      g.gecis = g.gecisBaslangicDeger + (g.gecisYon - g.gecisBaslangicDeger) * kolay(t);
      if (t >= 1) {
        g.gecisBas = null;
        g.gecis = g.gecisYon;
      } else animasyon = true;
    }
    const icR = ic * (g.serit ? 0.78 : 1);
    const R = icR + (dis - icR) * g.gecis;
    const donus = icDonus + (disDonus - icDonus) * g.gecis;
    const a = donus + g.faz;
    g.x = cx + Math.cos(a) * R;
    g.y = cy + Math.sin(a) * R * EGIM;
    g.derinlik = Math.sin(a); // -1 arkada, 1 önde
    if (g.durum === "calisiyor") calisan += 1;
    liste.push(g);
  }
  liste.sort((p, q) => p.derinlik - q.derinlik);

  // ışınlar ve atımlar (çekirdekten çalışan ajanlara)
  ctx.globalCompositeOperation = "lighter";
  for (const g of liste) {
    const isinAlfa = 1 - g.gecis;
    if (isinAlfa <= 0.01) continue;
    const renk = gezegenRengi(g);
    const grad = ctx.createLinearGradient(cx, cy, g.x, g.y);
    grad.addColorStop(0, rgba(renk, 0.02 * isinAlfa));
    grad.addColorStop(1, rgba(renk, 0.32 * isinAlfa));
    ctx.strokeStyle = grad;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.lineTo(g.x, g.y);
    ctx.stroke();

    if (g.atimlar.length) {
      const sp = gezegenSprite(renk);
      for (let i = g.atimlar.length - 1; i >= 0; i -= 1) {
        const t = (simdi - g.atimlar[i]) / ATIM_MS;
        if (t >= 1) {
          g.atimlar.splice(i, 1);
          g.parlama = 1;
          continue;
        }
        animasyon = true;
        const p = kolay(t);
        const kuyruk = Math.max(0, p - 0.22);
        const hx = cx + (g.x - cx) * p;
        const hy = cy + (g.y - cy) * p;
        const kx = cx + (g.x - cx) * kuyruk;
        const ky = cy + (g.y - cy) * kuyruk;
        const solma = Math.sin(Math.PI * Math.min(1, t * 1.15)) * isinAlfa;
        const iz = ctx.createLinearGradient(kx, ky, hx, hy);
        iz.addColorStop(0, rgba(renk, 0));
        iz.addColorStop(1, rgba(renk, 0.95 * solma));
        ctx.strokeStyle = iz;
        ctx.lineWidth = 2;
        ctx.lineCap = "round";
        ctx.beginPath();
        ctx.moveTo(kx, ky);
        ctx.lineTo(hx, hy);
        ctx.stroke();
        const s = 16;
        ctx.globalAlpha = solma;
        ctx.drawImage(sp, hx - s, hy - s, s * 2, s * 2);
        ctx.globalAlpha = 1;
      }
      ctx.globalAlpha = 1;
    }
  }

  // QA bağlantıları: iki gezegen arasında kavisli kesikli çizgi
  if (baglantilar.length) {
    ctx.lineWidth = 1;
    ctx.setLineDash([4, 5]);
    for (const b of baglantilar) {
      const p = gezegenler.get(b.kaynak);
      const q = gezegenler.get(b.hedef);
      if (!p || !q) continue;
      const mx = (p.x + q.x) / 2;
      const my = (p.y + q.y) / 2 - Math.hypot(p.x - q.x, p.y - q.y) * 0.25;
      ctx.strokeStyle = rgba(b.tur === "duzeltme" ? renkler.duzeltme : renkler.denetim, 0.55);
      ctx.beginPath();
      ctx.moveTo(p.x, p.y);
      ctx.quadraticCurveTo(mx, my, q.x, q.y);
      ctx.stroke();
    }
    ctx.setLineDash([]);
  }

  // çekirdekten arkada kalan gezegenler, çekirdek, öndekiler
  const arkada = liste.filter((g) => g.derinlik < 0);
  const onde = liste.filter((g) => g.derinlik >= 0);
  for (const g of arkada) gezegenCiz(g, dt);
  cekirdekCiz(cx, cy, sn, calisan);
  sefEtiketi(cx, cy, calisan, liste.length);
  for (const g of onde) gezegenCiz(g, dt);
  ctx.globalCompositeOperation = "source-over";

  // etiketler: çalışanlar, üzerine gelinen ve seçili
  ctx.font = etiketYazi;
  ctx.textBaseline = "middle";
  for (const g of liste) {
    const vurgulu = g.id === uzerindeId || g.id === seciliId;
    if (g.durum !== "calisiyor" && !vurgulu) continue;
    const sag = g.x >= cx;
    ctx.textAlign = sag ? "left" : "right";
    ctx.fillStyle = vurgulu ? "rgba(242,242,242,0.95)" : "rgba(201,201,201,0.6)";
    ctx.fillText(g.etiket, g.x + (sag ? g.r + 10 : -g.r - 10), g.y);
  }

  for (const g of liste) if (g.parlama > 0.01) animasyon = true;
  if (sefParlama > 0.01) animasyon = true;
  sonCalisan = calisan;

  kareSayaci += 1;
  if (simdi - olcumBaslangic >= 1000) {
    tuval.dataset.kareHizi = String(Math.round((kareSayaci * 1000) / (simdi - olcumBaslangic)));
    kareSayaci = 0;
    olcumBaslangic = simdi;
  }
  return animasyon;
}

function gezegenCiz(g, dt) {
  const renk = gezegenRengi(g);
  const sp = gezegenSprite(renk);
  const olcek = 0.82 + 0.3 * ((g.derinlik + 1) / 2);
  const parl = g.parlama;
  g.parlama = azHareket ? 0 : Math.max(0, g.parlama - dt * 2.2);
  const soluk = vurgulu && !vurgulu.has(g.id) ? 0.25 : 1;
  // çalışıyor: 7 px; bitti: 3.5 px ve sönük
  const taban = 8 - 3.5 * g.gecis;
  g.r = taban * olcek;
  const s = (g.r / 13) * 64 * (1 + parl * 0.5);
  ctx.globalAlpha = (1 - 0.4 * g.gecis) * (0.85 + 0.15 * olcek) * soluk;
  ctx.drawImage(sp, g.x - s, g.y - s, s * 2, s * 2);
  ctx.globalAlpha = 1;

  if (g.durum === "hata") {
    const hs = gezegenSprite(renkler.hata);
    const hb = 22 * olcek;
    ctx.globalAlpha = 0.55;
    ctx.drawImage(hs, g.x - hb, g.y - hb, hb * 2, hb * 2);
    ctx.globalAlpha = 1;
    ctx.strokeStyle = rgba(renkler.hata, 0.6);
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.arc(g.x, g.y, g.r + 5, 0, Math.PI * 2);
    ctx.stroke();
  }
  if (g.id === seciliId || g.id === uzerindeId || (vurgulu && vurgulu.has(g.id))) {
    ctx.strokeStyle = "rgba(255,255,255,0.55)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.arc(g.x, g.y, g.r + 8, 0, Math.PI * 2);
    ctx.stroke();
  }
}

/** Çekirdeğin altında "Şef" ve ajan sayısı; ajan yoksa "Ajan bekleniyor" */
function sefEtiketi(cx, cy, calisan, toplam) {
  ctx.globalCompositeOperation = "source-over";
  if (seciliId === SEF_ID || uzerindeId === SEF_ID) {
    ctx.strokeStyle = "rgba(255,255,255,0.45)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.arc(cx, cy, SEF_YARICAP, 0, Math.PI * 2);
    ctx.stroke();
  }
  ctx.textAlign = "center";
  ctx.textBaseline = "alphabetic";
  const y = cy + 40;
  if (toplam === 0) {
    ctx.font = altYazi;
    ctx.fillStyle = "rgba(201,201,201,0.5)";
    ctx.fillText("Ajan bekleniyor", cx, y);
  } else {
    ctx.font = sefYazi;
    ctx.fillStyle = "rgba(242,242,242,0.92)";
    ctx.fillText("Şef", cx, y);
    ctx.font = altYazi;
    ctx.fillStyle = "rgba(154,154,156,0.85)";
    const metin = calisan > 0 ? `${calisan} / ${toplam} ajan çalışıyor` : `${toplam} ajan tamamlandı`;
    ctx.fillText(metin, cx, y + 16);
  }
  ctx.globalCompositeOperation = "lighter";
}

function cekirdekCiz(cx, cy, sn, calisan) {
  const nefes = (azHareket ? 1 : 1 + 0.05 * Math.sin(sn * 1.3)) * (1 + sefParlama * 0.25);
  const guc = calisan > 0 ? 1 : 0.55;
  sefParlama = azHareket ? 0 : Math.max(0, sefParlama - 0.05);
  const s = 84 * nefes * (0.8 + 0.2 * guc);
  ctx.globalAlpha = guc;
  ctx.drawImage(cekirdekSprite, cx - s, cy - s, s * 2, s * 2);
  ctx.globalAlpha = 1;
}

// ---------- zamanlama ----------

// Çalışan ajan ya da süren geçiş/atım varken her ekran yenilemesinde (vsync) çizilir:
// sabit aralıklı kısma kare süresini düzensizleştirip takılma yaratıyordu.
// Hiçbir şey hareket etmiyorsa döngü tamamen durur; yalnız olayda tek kare çizilir.

let toplamKare = 0;
let sonCizimMs = 0;

function kare(simdi) {
  rafId = 0;
  const t0 = performance.now();
  const animasyon = ciz(simdi);
  sonCizimMs = performance.now() - t0;
  toplamKare += 1;
  dongu = !azHareket && !document.hidden && (animasyon || sonCalisan > 0);
  if (dongu) rafId = requestAnimationFrame(kare);
}

function durdur() {
  if (rafId) cancelAnimationFrame(rafId);
  rafId = 0;
  dongu = false;
}

/** Bir sonraki kareyi iste; döngü duruyorsa yeniden başlatır. */
function istek() {
  if (!ctx || document.hidden) return;
  if (!rafId) rafId = requestAnimationFrame(kare);
}

// ---------- dışa açık API ----------

export function sahneKur(el, onSec) {
  tuval = el;
  ctx = tuval.getContext("2d", { alpha: false });
  secimFn = onSec;
  renkler = {
    opus: cssRenk("--c-opus", "#a368f2"),
    sonnet: cssRenk("--c-sonnet", "#2f89ff"),
    haiku: cssRenk("--c-haiku", "#22df8f"),
    fable: cssRenk("--c-fable", "#ff7a24"),
    diger: cssRenk("--c-diger", "#8a8a8e"),
    hata: cssRenk("--c-hata", "#ff5d6c"),
    cekirdek: cssRenk("--c-cekirdek", "#e4e3c6"),
    denetim: cssRenk("--c-denetim", "#ffc98a"),
    duzeltme: cssRenk("--c-duzeltme", "#9fe6f0"),
  };
  cekirdekSprite = cekirdekOlustur();

  const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
  azHareket = mq.matches;
  mq.addEventListener("change", (e) => {
    azHareket = e.matches;
    durdur();
    istek(true);
  });

  const aile = getComputedStyle(tuval).fontFamily;
  etiketYazi = `500 11px ${aile}`;
  sefYazi = `600 13px ${aile}`;
  altYazi = `400 11px ${aile}`;
  document.fonts?.ready.then(() => istek(true));
  new ResizeObserver(() => boyutla()).observe(tuval);

  document.addEventListener("visibilitychange", () => {
    if (document.hidden) durdur();
    else {
      sonKare = performance.now();
      istek(true);
    }
  });

  tuval.addEventListener("pointermove", (e) => {
    const id = isabet(e);
    if (id !== uzerindeId) {
      uzerindeId = id;
      tuval.dataset.uzerinde = id ? "true" : "false";
      istek(true);
    }
  });
  tuval.addEventListener("pointerleave", () => {
    if (uzerindeId) {
      uzerindeId = null;
      tuval.dataset.uzerinde = "false";
      istek(true);
    }
  });
  tuval.addEventListener("click", (e) => {
    const id = isabet(e);
    if (id) secimFn(id, tuval);
  });
  olcumBaslangic = performance.now();
}

function isabet(e) {
  const kutu = tuval.getBoundingClientRect();
  const x = e.clientX - kutu.left;
  const y = e.clientY - kutu.top;
  let enIyi = null;
  let enYakin = 20;
  for (const g of gezegenler.values()) {
    const d = Math.hypot(g.x - x, g.y - y);
    if (d < enYakin) {
      enYakin = d;
      enIyi = g.id;
    }
  }
  if (!enIyi && toplamGezegen() > 0) {
    const { cx, cy } = geometri();
    if (Math.hypot(cx - x, cy - y) <= SEF_YARICAP) enIyi = SEF_ID;
  }
  return enIyi;
}

/** Seçili oturum değişince bütün gezegenleri yeniden kurar. */
export function sahneAjanlar(ajanlar) {
  gezegenler.clear();
  const simdi = performance.now();
  for (const a of ajanlar) gezegenYaz(a, simdi);
  yerlesimiYenile();
  for (const g of gezegenler.values()) g.faz = g.hedefFaz;
  etiketGuncelle();
  istek(true);
}

export function sahneAjan(ajan) {
  const simdi = performance.now();
  gezegenYaz(ajan, simdi);
  yerlesimiYenile();

  etiketGuncelle();
  istek(true);
}

/** `adim` olayı: şeften ajana ışık atımı */
export function sahneAtim(ajanId) {
  if (ajanId === SEF_ID) {
    if (!azHareket) sefParlama = 1;
    istek(true);
    return;
  }
  const g = gezegenler.get(ajanId);
  const simdi = performance.now();

  if (g && g.durum === "calisiyor" && !azHareket && g.atimlar.length < 4) g.atimlar.push(simdi);
  istek(true);
}

export function sahneSecimi(ajanId) {
  seciliId = ajanId;
  istek(true);
}

/** QA bağlantıları: [{kaynak, hedef, tur}] */
export function sahneBaglantilar(liste) {
  baglantilar = Array.isArray(liste) ? liste : [];
  istek(true);
}

/** Dosya haritasından gelen vurgu: kimlik listesi ya da null */
export function sahneVurgu(idler) {
  vurgulu = idler && idler.length ? new Set(idler) : null;
  istek(true);
}

/** Ölçüm: { kareler, cizimMs } */
export function sahneOlcum() {
  return { kareler: toplamKare, cizimMs: sonCizimMs, tur: "2b" };
}

function etiketGuncelle() {
  let calisan = 0;
  for (const g of gezegenler.values()) if (g.durum === "calisiyor") calisan += 1;
  const n = gezegenler.size;
  const metin = n === 0
    ? "Orkestrasyon sahnesi: ajan yok"
    : `Orkestrasyon sahnesi: ${n} ajan, ${calisan} tanesi çalışıyor`;
  if (tuval.getAttribute("aria-label") !== metin) tuval.setAttribute("aria-label", metin);
}
