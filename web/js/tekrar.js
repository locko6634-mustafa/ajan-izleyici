// Tekrar oynatma: /api/oturum/<sid>/kayit verisiyle sahne, kartlar ve atımlar seçilen ana göre sürülür.
// Oynatma saati yalnız oynarken requestAnimationFrame ile ilerler (duraklatınca döngü yok).
// Canlı SSE olayları bu sürede ana modülde biriktirilir; "Canlıya dön" güncel durumu yeniden yükler.

import { kayitAl } from "./api.js";
import { sure, zamanMs, ogeOlustur } from "./bicim.js";
import { SEF_ID } from "./durum.js";

const OLAY_KARE_SINIRI = 40; // bir karede sahneye iletilen en çok olay (64× hızda taşma olmasın)
const KART_TAZELEME_MS = 250;
const BOSLUK_ESIK_MS = 20000; // olaysız aralık bundan uzunsa "boşluk" sayılır
const BOSLUK_SURE_MS = 1500; // boşluk oynatmada en çok bu kadar (duvar saati) sürer

let el = {};
let geri = {};
let aktif = false;
let kayit = null;
let bas = 0;
let bit = 0;
let T = 0;
let oynuyor = false;
let hiz = 16;
let raf = 0;
let sonKare = 0;
let olayIdx = 0;
let ajanlar = []; // { id, model, aciklama, bas, bit, durum, olayZaman: number[] }
let gorunen = new Set();
let sonDurum = new Map();
let sonAdim = new Map();
let sonKartTazele = 0;
let sonSureMetin = "";
let yukKontrol = null;
let sid = null;
let bosluklar = []; // [{ a, b }] gerçek zaman (ms)
let atla = true;

export function tekrarAktif() {
  return aktif;
}

/**
 * geri = { oturum(): sid|null, canliAjan(id): Ajan|undefined,
 *          basla(), ajanlar(Ajan[]), ajan(Ajan), olay(olay), bitir() }
 */
export function tekrarKur(geriCagri) {
  geri = geriCagri;
  const $ = (id) => document.getElementById(id);
  el = {
    ac: $("tekrar-ac"),
    serit: $("tekrar"),
    oynat: $("tekrar-oynat"),
    konum: $("tekrar-konum"),
    gecen: $("tekrar-gecen"),
    toplam: $("tekrar-toplam"),
    canli: $("tekrar-canli"),
    ajanlar: $("tekrar-ajanlar"),
    hizlar: [...document.querySelectorAll(".tekrar__hiz-dugme")],
    atla: $("tekrar-atla"),
    kesikler: $("tekrar-kesikler"),
  };
  el.ac.addEventListener("click", () => (aktif ? tekrarBitir() : tekrarBasla()));
  el.oynat.addEventListener("click", () => oynat(!oynuyor));
  el.atla.addEventListener("click", () => {
    atla = !atla;
    el.atla.setAttribute("aria-pressed", atla ? "true" : "false");
    el.kesikler.hidden = !atla;
  });
  el.canli.addEventListener("click", () => tekrarBitir());
  for (const b of el.hizlar) {
    b.addEventListener("click", () => {
      hiz = Number(b.dataset.hiz) || 1;
      for (const x of el.hizlar) x.setAttribute("aria-pressed", x === b ? "true" : "false");
    });
  }
  el.konum.addEventListener("input", () => {
    if (!aktif) return;
    git(bas + (Number(el.konum.value) / 1000) * (bit - bas), true);
  });
  document.addEventListener("keydown", (e) => {
    if (!aktif || e.defaultPrevented) return;
    if (document.querySelector("dialog[open]")) return;
    const hedef = e.target;
    if (e.key === "Escape") {
      e.preventDefault();
      tekrarBitir();
    } else if (e.key === " " && !(hedef instanceof HTMLButtonElement) && !(hedef instanceof HTMLTextAreaElement)
      && !(hedef instanceof HTMLInputElement && hedef.type !== "range")) {
      e.preventDefault();
      oynat(!oynuyor);
    }
  });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      if (raf) cancelAnimationFrame(raf);
      raf = 0;
    } else if (oynuyor) kareIste();
  });
}

/** Üst başlıktaki düğme yalnız ajanı olan oturumda görünür. */
export function tekrarDugmesi(goster) {
  el.ac.hidden = !goster && !aktif;
}

function oynat(evet) {
  if (evet && T >= bit) git(bas, true);
  oynuyor = evet;
  el.serit.dataset.oynuyor = evet ? "true" : "false";
  el.oynat.setAttribute("aria-label", evet ? "Duraklat" : "Oynat");
  if (evet) kareIste();
  else if (raf) {
    cancelAnimationFrame(raf);
    raf = 0;
  }
}

function kareIste() {
  if (!raf && !document.hidden) {
    sonKare = 0;
    raf = requestAnimationFrame(kare);
  }
}

function kare(simdi) {
  raf = 0;
  if (!aktif || !oynuyor) return;
  const dt = sonKare ? Math.min(250, simdi - sonKare) : 16;
  sonKare = simdi;
  // boşluk içindeysek aralık ~1,5 sn'de geçilir (normal hız daha hızlıysa o kullanılır)
  let oran = hiz;
  if (atla) {
    const g = bosluk(T);
    if (g) oran = Math.max(hiz, (g.b - g.a) / BOSLUK_SURE_MS);
  }
  let yeni = Math.min(bit, T + dt * oran);
  // boşluk sınırını aşan adımda boşluğun sonunda dur (ardından normal hız)
  if (atla && oran !== hiz) {
    const g = bosluk(T);
    if (g && yeni > g.b) yeni = g.b;
  }
  git(yeni, false);
  if (yeni >= bit) {
    oynat(false);
    return;
  }
  raf = requestAnimationFrame(kare);
}

/** t'yi içeren boşluk (a < t < b) ya da null */
function bosluk(t) {
  for (const g of bosluklar) {
    if (t < g.a) return null;
    if (t < g.b) return g;
  }
  return null;
}

function bosluklariBul() {
  const anlar = [bas, bit];
  for (const o of kayit.olaylar) anlar.push(o._t);
  for (const a of ajanlar) {
    anlar.push(a.bas);
    if (a.bit !== null) anlar.push(a.bit);
  }
  anlar.sort((x, y) => x - y);
  bosluklar = [];
  for (let i = 1; i < anlar.length; i += 1) {
    const a = anlar[i - 1];
    const b = anlar[i];
    if (a >= bas && b <= bit && b - a > BOSLUK_ESIK_MS) bosluklar.push({ a, b });
  }
}

function sentetik(a, t) {
  const bitti = a.bit !== null && t >= a.bit;
  const canli = geri.canliAjan(a.id) || {};
  const sayi = altSinir(a.olayZaman, t);
  const son = sonAdim.get(a.id);
  return {
    id: a.id,
    oturum: sid,
    tur: canli.tur || "",
    aciklama: a.aciklama || canli.aciklama || "",
    model: a.model || canli.model || "diger",
    modelTam: canli.modelTam || null,
    durum: bitti ? a.durum : "calisiyor",
    baslangic: null,
    bitis: bitti ? new Date(a.bit).toISOString() : null,
    sureMs: Math.max(0, (bitti ? a.bit : t) - a.bas),
    token: bitti ? canli.token || null : null,
    aracSayisi: sayi,
    sonAdimlar: son ? [son] : [],
    toolUseId: canli.toolUseId || null,
    worktreeDali: null,
    tekrar: true,
  };
}

/** t'den küçük-eşit eleman sayısı (sıralı dizi) */
function altSinir(dizi, t) {
  let lo = 0;
  let hi = dizi.length;
  while (lo < hi) {
    const m = (lo + hi) >> 1;
    if (dizi[m] <= t) lo = m + 1;
    else hi = m;
  }
  return lo;
}

function olayAdimi(o) {
  // id sunucudan gelirse adım açılabilir; yoksa yalnız özet gösterilir
  return { zaman: o.zaman, tur: o.tur, arac: o.arac, ozet: o.ozet, hata: !!o.hata, id: o.id || null, dosya: null };
}

function git(yeniT, atlama) {
  const olaylar = kayit.olaylar;
  const onceki = T;
  T = yeniT;
  // olaylar: ileri giderken aradakiler sahneye iletilir; atlamada yalnız son adımlar kurulur
  if (atlama || yeniT < onceki) {
    olayIdx = 0;
    sonAdim = new Map();
    while (olayIdx < olaylar.length && olaylar[olayIdx]._t <= T) {
      const o = olaylar[olayIdx];
      sonAdim.set(o.ajan, olayAdimi(o));
      olayIdx += 1;
    }
  } else {
    let n = 0;
    while (olayIdx < olaylar.length && olaylar[olayIdx]._t <= T) {
      const o = olaylar[olayIdx];
      sonAdim.set(o.ajan, olayAdimi(o));
      if (n < OLAY_KARE_SINIRI) geri.olay(o, olayAdimi(o));
      n += 1;
      olayIdx += 1;
    }
  }

  // ajan çıktıysa (geri sarma) ya da atlamada tamamını kur; yalnız eklendiyse yeni ajanı doğuşuyla ekle
  const simdiGorunen = ajanlar.filter((a) => a.bas <= T);
  const kume = new Set(simdiGorunen.map((a) => a.id));
  let cikan = false;
  for (const id of gorunen) if (!kume.has(id)) cikan = true;
  const duvar = performance.now();
  const tazele = atlama || duvar - sonKartTazele > KART_TAZELEME_MS;
  if (cikan || atlama) {
    gorunen = kume;
    sonDurum = new Map();
    const liste = simdiGorunen.map((a) => sentetik(a, T));
    for (const a of liste) sonDurum.set(a.id, a.durum);
    geri.ajanlar(liste);
    sonKartTazele = duvar;
  } else {
    for (const a of simdiGorunen) {
      const yeni = !gorunen.has(a.id);
      const s = sentetik(a, T);
      if (yeni || sonDurum.get(a.id) !== s.durum || tazele) {
        sonDurum.set(a.id, s.durum);
        geri.ajan(s);
      }
    }
    gorunen = kume;
    if (tazele) sonKartTazele = duvar;
  }
  arayuzYaz();
}

function arayuzYaz() {
  const oran = bit > bas ? (T - bas) / (bit - bas) : 0;
  const v = String(Math.round(oran * 1000));
  if (el.konum.value !== v) el.konum.value = v;
  const m = sure(T - bas);
  if (m !== sonSureMetin) {
    sonSureMetin = m;
    el.gecen.textContent = m;
    el.konum.setAttribute("aria-valuetext", `${m} / ${sure(bit - bas)}`);
  }
}

function seritCiz() {
  const satir = Math.min(6, Math.max(1, ajanlar.length));
  el.ajanlar.style.setProperty("--satir", String(satir));
  const parca = document.createDocumentFragment();
  ajanlar.forEach((a, i) => {
    const s = ogeOlustur("span", "tekrar__ajan");
    s.dataset.model = a.model || "diger";
    const sol = ((a.bas - bas) / (bit - bas)) * 100;
    const sag = (((a.bit ?? bit) - bas) / (bit - bas)) * 100;
    s.style.left = `${Math.max(0, sol).toFixed(2)}%`;
    s.style.width = `${Math.max(0.4, sag - sol).toFixed(2)}%`;
    s.style.top = `${(i % satir) * 4}px`;
    parca.append(s);
  });
  el.ajanlar.replaceChildren(parca);
  // sıkıştırılan boşluklar: konum çubuğunda ince kesik işaretleri
  const kesik = document.createDocumentFragment();
  for (const g of bosluklar) {
    const k = ogeOlustur("span", "tekrar__kesik");
    const sol = ((g.a - bas) / (bit - bas)) * 100;
    k.style.left = `${sol.toFixed(2)}%`;
    k.style.width = `${Math.max(0.25, ((g.b - g.a) / (bit - bas)) * 100).toFixed(2)}%`;
    kesik.append(k);
  }
  el.kesikler.replaceChildren(kesik);
  el.kesikler.hidden = !atla;
  el.atla.title = bosluklar.length
    ? `${bosluklar.length} olaysız aralık oynatmada kısaltılıyor`
    : "Bu kayıtta kısaltılacak uzun olaysız aralık yok";
}

export async function tekrarBasla() {
  sid = geri.oturum();
  if (!sid || aktif) return;
  yukKontrol?.abort();
  yukKontrol = new AbortController();
  el.ac.disabled = true;
  try {
    const k = await kayitAl(sid, yukKontrol.signal);
    if (geri.oturum() !== sid) return;
    hazirla(k);
  } catch (e) {
    if (e.name !== "AbortError") geri.hata?.("Tekrar oynatma verisi yüklenemedi. Sunucu çalışıyorsa yeniden deneyin.");
    return;
  } finally {
    el.ac.disabled = false;
  }
  aktif = true;
  el.ac.setAttribute("aria-pressed", "true");
  el.serit.hidden = false;
  geri.basla();
  seritCiz();
  el.toplam.textContent = sure(bit - bas);
  git(bas, true);
  oynat(true);
  el.oynat.focus();
}

function hazirla(k) {
  kayit = k;
  const olaylar = Array.isArray(k.olaylar) ? k.olaylar : [];
  for (const o of olaylar) o._t = zamanMs(o.zaman) ?? 0;
  olaylar.sort((a, b) => a._t - b._t);
  kayit.olaylar = olaylar;
  // şef sözde ajandır: gezegen/kart olmaz, adımları güneşte atım olarak görünür
  ajanlar = (Array.isArray(k.ajanlar) ? k.ajanlar : []).filter((a) => a.id !== SEF_ID).map((a) => ({
    id: a.id,
    model: a.model,
    aciklama: a.aciklama,
    bas: zamanMs(a.baslangic) ?? 0,
    bit: zamanMs(a.bitis),
    durum: a.durum === "calisiyor" ? "calisiyor" : a.durum,
    olayZaman: olaylar.filter((o) => o.ajan === a.id).map((o) => o._t),
  }));
  bas = zamanMs(k.baslangic) ?? Math.min(...ajanlar.map((a) => a.bas), Date.now());
  bit = zamanMs(k.bitis) ?? Date.now();
  for (const a of ajanlar) {
    if (a.bit === null && a.durum !== "calisiyor") a.bit = a.olayZaman.length ? a.olayZaman[a.olayZaman.length - 1] : bit;
  }
  bit = Math.max(bit, bas + 1000);
  bosluklariBul();
  T = bas;
  olayIdx = 0;
  gorunen = new Set();
  sonDurum = new Map();
  sonAdim = new Map();
  sonSureMetin = "";
}

export function tekrarBitir() {
  yukKontrol?.abort();
  if (!aktif) return;
  aktif = false;
  oynat(false);
  el.ac.setAttribute("aria-pressed", "false");
  el.serit.hidden = true;
  kayit = null;
  ajanlar = [];
  geri.bitir();
  if (!el.ac.hidden) el.ac.focus();
}
