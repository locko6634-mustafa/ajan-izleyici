// Detay paneli: yerel <dialog>, ESC ile kapanır, kapanınca odak açan öğeye döner

import { ajanAl, dosyalarAl } from "./api.js";
import { SEF_ID } from "./durum.js";
import { adimOgesi as adimBileseni } from "./adim.js";
import {
  tokenTam, tokenKisa, sure, ajanSuresi, modelAdi, DURUM_METIN, tarihSaat, yaz, ozellik, ogeOlustur,
} from "./bicim.js";

const ADIM_SINIRI = 300; // DOM'da tutulan en çok adım
const DOSYA_SINIRI = 200;

let dlg;
let el = {};
let acik = null; // { sid, id, ajan, adimSayisi, gosterilen }
let acan = null;
let istekKontrol = null;
let kapaninca = () => {};

export function panelKur(dialog, onKapan) {
  dlg = dialog;
  kapaninca = onKapan;
  const $ = (id) => document.getElementById(id);
  el = {
    model: $("panel-model"),
    baslik: $("panel-baslik"),
    durum: $("panel-durum"),
    bilgi: $("panel-bilgi"),
    brief: $("panel-brief"),
    sonuc: $("panel-sonuc"),
    adimSayi: $("panel-adim-sayi"),
    adimNot: $("panel-adim-not"),
    adimlar: $("panel-adimlar"),
    token: $("panel-token"),
    kapat: $("panel-kapat"),
    ajanlarBolum: $("panel-bolum-ajanlar"),
    ajanlar: $("panel-ajanlar"),
    sefAdimSayi: $("panel-sef-adim-sayi"),
    sefAdimNot: $("panel-sef-adim-not"),
    sefAdimlar: $("panel-sef-adimlar"),
    dosyalar: $("panel-dosyalar"),
    dosyaUyari: $("panel-dosya-uyari"),
    dosyaNot: $("panel-dosya-not"),
  };
  el.kapat.addEventListener("click", () => dlg.close());
  // Arka plana (dialog kutusunun dışına) tıklayınca kapan
  dlg.addEventListener("click", (e) => {
    if (e.target !== dlg) return;
    const k = dlg.getBoundingClientRect();
    const icinde = e.clientX >= k.left && e.clientX <= k.right && e.clientY >= k.top && e.clientY <= k.bottom;
    if (!icinde) dlg.close();
  });
  dlg.addEventListener("close", () => {
    istekKontrol?.abort();
    dosyaKontrol?.abort();
    clearTimeout(dosyaZaman);
    if (seciliDosya) {
      seciliDosya = null;
      vurguFn(null);
    }
    const id = acik?.id;
    acik = null;
    kapaninca(id);
    if (acan && acan.isConnected) acan.focus();
    acan = null;
  });
}

export function panelAcikAjan() {
  return acik ? acik.id : null;
}

function bilgiYaz(ajan) {
  const satirlar = [
    ["Ajan türü", ajan.tur || "Bilinmiyor"],
    ["Model", ajan.modelTam || modelAdi(ajan.model, ajan.modelTam)],
    ["Başladı", tarihSaat(ajan.baslangic)],
    ["Bitti", ajan.bitis ? tarihSaat(ajan.bitis) : "Henüz bitmedi"],
    ["Araç kullanımı", `${ajan.aracSayisi ?? 0} kez`],
  ];
  if (ajan.worktreeDali) satirlar.push(["Çalışma dalı", ajan.worktreeDali]);
  const parca = document.createDocumentFragment();
  for (const [k, v] of satirlar) parca.append(ogeOlustur("dt", null, k), ogeOlustur("dd", null, v));
  el.bilgi.replaceChildren(parca);
}

function tokenYaz(t = {}) {
  const satirlar = [
    ["Girdi", t.girdi],
    ["Çıktı", t.cikti],
    ["Önbellekten okunan", t.onbellekOkuma],
    ["Önbelleğe yazılan", t.onbellekYazma],
    ["Toplam (önbellekten okunan hariç)", t.toplam],
  ];
  const parca = document.createDocumentFragment();
  for (const [k, v] of satirlar) parca.append(ogeOlustur("dt", null, k), ogeOlustur("dd", null, tokenTam(v)));
  el.token.replaceChildren(parca);
}

function durumYaz(ajan) {
  const d = DURUM_METIN[ajan.durum] || ajan.durum;
  yaz(el.durum, `${d}, ${sure(ajanSuresi(ajan))}`);
  ozellik(el.durum, "data-durum", ajan.durum);
}

function ustYaz(ajan) {
  ozellik(dlg, "data-model", ajan.model || "diger");
  yaz(el.model, modelAdi(ajan.model, ajan.modelTam));
  yaz(el.baslik, ajan.aciklama || ajan.tur || "Adsız görev");
  durumYaz(ajan);
}

function sonucYaz(ajan, sonuc) {
  el.sonuc.dataset.durum = ajan.durum;
  if (sonuc) {
    yaz(el.sonuc, sonuc);
    el.sonuc.dataset.bos = "false";
  } else {
    el.sonuc.dataset.bos = "true";
    yaz(el.sonuc, ajan.durum === "calisiyor"
      ? "Ajan bitince raporu burada görünecek."
      : "Bu ajan bir rapor bırakmadı.");
  }
}

function adimOgesi(adim) {
  return adimBileseni(adim, { sid: acik?.sid, ajanId: acik?.id });
}

function adimSayisiYaz() {
  yaz(el.adimSayi, acik.adimSayisi ? String(acik.adimSayisi) : "");
  const gizli = acik.adimSayisi - el.adimlar.childElementCount;
  el.adimNot.hidden = gizli <= 0;
  if (gizli > 0) yaz(el.adimNot, `En yeni ${el.adimlar.childElementCount} adım gösteriliyor, ${gizli} eski adım gizli.`);
}

function adimlariKur(adimlar) {
  const son = adimlar.slice(-ADIM_SINIRI).reverse(); // en yeni üstte
  const parca = document.createDocumentFragment();
  for (const a of son) parca.append(adimOgesi(a));
  el.adimlar.replaceChildren(parca);
  acik.adimSayisi = adimlar.length;
  adimSayisiYaz();
}

// ---------- şef (oturum) özeti ----------

function modAyarla(sef) {
  dlg.dataset.sef = sef ? "true" : "false";
  el.ajanlarBolum.hidden = !sef;
  for (const b of dlg.querySelectorAll("[data-ajan-bolumu]")) b.hidden = sef;
  for (const b of dlg.querySelectorAll("[data-sef-bolumu]")) b.hidden = !sef;
}

// ---------- şefin adımları ----------

function sefAdimSayisiYaz() {
  const n = el.sefAdimlar.childElementCount;
  yaz(el.sefAdimSayi, acik.sefAdimSayisi ? String(acik.sefAdimSayisi) : "");
  const gizli = (acik.sefAdimSayisi || 0) - n;
  el.sefAdimNot.hidden = n > 0 && gizli <= 0;
  if (n === 0) yaz(el.sefAdimNot, "Şefin kayıtlı adımı yok.");
  else if (gizli > 0) yaz(el.sefAdimNot, `En yeni ${n} adım gösteriliyor, ${gizli} eski adım gizli.`);
}

/**
 * Şefin adım listesini kurar (en yeni üstte), kimliğe göre tekilleştirir.
 * toplam: bilinen toplam adım sayısı (metin adımları dahil); bilinmiyorsa listedeki sayı.
 */
function sefAdimlariKur(adimlar, toplam) {
  const gorulen = new Set();
  const tekil = [];
  for (const a of adimlar || []) {
    if (a.id) {
      if (gorulen.has(a.id)) continue;
      gorulen.add(a.id);
    }
    tekil.push(a);
  }
  const son = tekil.slice(-ADIM_SINIRI).reverse();
  const parca = document.createDocumentFragment();
  for (const a of son) parca.append(adimBileseni(a, { sid: acik.sid, ajanId: SEF_ID }));
  el.sefAdimlar.replaceChildren(parca);
  acik.sefIdler = gorulen;
  acik.sefAdimSayisi = Math.max(toplam || 0, tekil.length);
  sefAdimSayisiYaz();
}

// ---------- dosya etki haritası ----------

let dosyaKontrol = null;
let dosyaZaman = 0;
let seciliDosya = null;
let seciliVurgu = null;
let vurguFn = () => {};
let adBul = () => ({ ad: "", model: "diger" });

function dosyaParcalari(yol) {
  const s = String(yol || "");
  const i = Math.max(s.lastIndexOf("/"), s.lastIndexOf("\\"));
  return i < 0 ? { dizin: "", ad: s } : { dizin: s.slice(0, i + 1), ad: s.slice(i + 1) };
}

function isaret(id, islem) {
  const { ad, model } = adBul(id);
  const i = ogeOlustur("span", "dosya__isaret");
  i.dataset.model = model;
  i.dataset.islem = islem;
  i.title = `${ad}: ${islem === "yazma" ? "yazdı" : "okudu"}`;
  return i;
}

function dosyaSatiri(d) {
  const li = ogeOlustur("li");
  const b = ogeOlustur("button", "dosya");
  b.type = "button";
  b.dataset.cakisma = d.cakisma ? "true" : "false";
  b.setAttribute("aria-pressed", seciliDosya === d.yol ? "true" : "false");
  const { dizin, ad } = dosyaParcalari(d.yol);
  const yol = ogeOlustur("span", "dosya__yol");
  yol.title = d.yol;
  yol.append(ogeOlustur("span", "dosya__dizin", dizin), ogeOlustur("span", "dosya__ad", ad));
  const isaretler = ogeOlustur("span", "dosya__isaretler");
  const yazanlar = d.yazanlar || [];
  const okuyanlar = (d.okuyanlar || []).filter((x) => !yazanlar.includes(x));
  for (const id of yazanlar) isaretler.append(isaret(id, "yazma"));
  for (const id of okuyanlar) isaretler.append(isaret(id, "okuma"));
  b.append(yol, isaretler);
  if (d.cakisma) b.append(ogeOlustur("span", "dosya__uyari", "Birden çok ajan yazdı"));
  const kimler = [...yazanlar, ...okuyanlar].map((id) => adBul(id).ad).join(", ");
  b.setAttribute("aria-label", `${d.yol}. ${d.cakisma ? "Çakışma: birden çok ajan yazdı. " : ""}Dokunanlar: ${kimler}`);
  b.addEventListener("click", () => {
    seciliDosya = seciliDosya === d.yol ? null : d.yol;
    for (const x of el.dosyalar.querySelectorAll(".dosya")) x.setAttribute("aria-pressed", "false");
    b.setAttribute("aria-pressed", seciliDosya ? "true" : "false");
    const idler = seciliDosya ? [...yazanlar, ...okuyanlar] : null;
    seciliVurgu = idler;
    ajanVurgula(idler);
    vurguFn(idler);
  });
  li.append(b);
  return li;
}

function ajanVurgula(idler) {
  const kume = idler ? new Set(idler) : null;
  for (const b of el.ajanlar.querySelectorAll(".sef-ajan")) {
    b.dataset.vurgu = kume ? (kume.has(b.dataset.id) ? "evet" : "hayir") : "";
  }
}

function dosyalariCiz(liste) {
  const sirali = [...liste].sort((a, b) => Number(b.cakisma) - Number(a.cakisma));
  const cakisan = sirali.filter((d) => d.cakisma).length;
  el.dosyaUyari.hidden = cakisan === 0;
  if (cakisan) yaz(el.dosyaUyari, `${cakisan} dosyaya birden çok ajan yazdı. Bu dosyalar en üstte.`);
  const parca = document.createDocumentFragment();
  for (const d of sirali.slice(0, DOSYA_SINIRI)) parca.append(dosyaSatiri(d));
  el.dosyalar.replaceChildren(parca);
  const fazla = sirali.length - DOSYA_SINIRI;
  el.dosyaNot.hidden = sirali.length > 0 && fazla <= 0;
  if (!sirali.length) yaz(el.dosyaNot, "Bu oturumda okunan ya da yazılan dosya yok.");
  else if (fazla > 0) yaz(el.dosyaNot, `${fazla} dosya daha var; ilk ${DOSYA_SINIRI} gösteriliyor.`);
}

async function dosyalariYukle() {
  if (!acik?.sef || !acik.sid) return;
  dosyaKontrol?.abort();
  dosyaKontrol = new AbortController();
  try {
    const liste = await dosyalarAl(acik.sid, dosyaKontrol.signal);
    if (!acik?.sef) return;
    dosyalariCiz(Array.isArray(liste) ? liste : []);
  } catch (e) {
    if (e.name === "AbortError" || !acik?.sef) return;
    el.dosyalar.replaceChildren();
    el.dosyaUyari.hidden = true;
    el.dosyaNot.hidden = false;
    yaz(el.dosyaNot, "Dosya haritası yüklenemedi. Paneli kapatıp yeniden açın.");
  }
}

function sefYaz(oturum, ajanlar) {
  const calisan = ajanlar.filter((a) => a.durum === "calisiyor").length;
  ozellik(dlg, "data-model", "sef");
  yaz(el.model, "Şef");
  yaz(el.baslik, oturum?.baslik || "Orkestrasyon");
  yaz(el.durum, calisan > 0 ? `${calisan} / ${ajanlar.length} ajan çalışıyor` : `${ajanlar.length} ajan, hepsi tamamlandı`);
  ozellik(el.durum, "data-durum", calisan > 0 ? "calisiyor" : "bitti");

  const satirlar = [
    ["Proje", oturum?.proje || "Bilinmiyor"],
    ["Başladı", tarihSaat(oturum?.baslangic)],
    ["Son etkinlik", tarihSaat(oturum?.sonEtkinlik)],
    ["Ajan sayısı", String(ajanlar.length)],
  ];
  const bilgi = document.createDocumentFragment();
  for (const [k, v] of satirlar) bilgi.append(ogeOlustur("dt", null, k), ogeOlustur("dd", null, v));
  el.bilgi.replaceChildren(bilgi);

  const liste = document.createDocumentFragment();
  for (const a of ajanlar) {
    const li = ogeOlustur("li");
    const b = ogeOlustur("button", "sef-ajan");
    b.type = "button";
    b.dataset.id = a.id;
    b.dataset.model = a.model || "diger";
    b.dataset.durum = a.durum;
    const ust = ogeOlustur("span", "sef-ajan__ust");
    ust.append(
      ogeOlustur("span", "sef-ajan__model", modelAdi(a.model, a.modelTam)),
      ogeOlustur("span", "sef-ajan__durum", DURUM_METIN[a.durum] || a.durum),
    );
    const alt = ogeOlustur("span", "sef-ajan__alt");
    alt.append(
      ogeOlustur("span", "sef-ajan__ad", a.aciklama || a.tur || "Adsız görev"),
      ogeOlustur("span", "sef-ajan__token", `${tokenKisa(a.token?.toplam)} token`),
    );
    b.append(ust, alt);
    b.addEventListener("click", () => sefAjanSec(a.id));
    li.append(b);
    liste.append(li);
  }
  el.ajanlar.replaceChildren(liste);
  if (seciliDosya) ajanVurgula(seciliVurgu);

  const t = { girdi: 0, cikti: 0, onbellekOkuma: 0, onbellekYazma: 0, toplam: 0 };
  for (const a of ajanlar) for (const k of Object.keys(t)) t[k] += a.token?.[k] || 0;
  tokenYaz(t);
}

let sefAjanSec = () => {};

/**
 * Şefe tıklanınca oturum özetini, ajan listesini, şefin kendi adımlarını ve dosya etki haritasını açar.
 * secenek = { sef: Ajan|null, adBul(id) -> {ad, model}, onVurgu(idler|null) }
 */
export function panelSefAc(oturum, ajanlar, acanOge, onAjanSec, secenek = {}) {
  istekKontrol?.abort();
  acan = acanOge || document.activeElement;
  sefAjanSec = onAjanSec;
  vurguFn = secenek.onVurgu || (() => {});
  adBul = secenek.adBul || adBul;
  seciliDosya = null;
  seciliVurgu = null;
  acik = { sef: true, id: SEF_ID, oturum, sid: oturum?.id, sefAdimSayisi: 0 };
  modAyarla(true);
  sefYaz(oturum, ajanlar);
  // tam liste gelene kadar son adımlar; toplam bilinmediği için gizli adım notu çıkmaz
  sefAdimlariKur(secenek.sef?.sonAdimlar, 0);
  el.dosyalar.replaceChildren();
  el.dosyaUyari.hidden = true;
  el.dosyaNot.hidden = false;
  yaz(el.dosyaNot, "Yükleniyor…");
  if (!dlg.open) dlg.showModal();
  el.kapat.focus();
  dosyalariYukle();
  sefAdimlariYukle();
}

/** Şefin tüm adımları: /api/ajan/<sid>/__sef__ (ajan detayıyla aynı biçim). Gelene kadar son 10 adım görünür. */
async function sefAdimlariYukle() {
  if (!acik?.sef || !acik.sid) return;
  istekKontrol?.abort();
  istekKontrol = new AbortController();
  const sid = acik.sid;
  try {
    const d = await ajanAl(sid, SEF_ID, istekKontrol.signal, { son: ADIM_SINIRI });
    if (!acik?.sef || acik.sid !== sid || !Array.isArray(d.adimlar)) return;
    // istek sürerken SSE ile gelip listede olmayan adımlar korunur
    const yeni = d.adimlar.map((a) => a.id).filter(Boolean);
    const kimlik = new Set(yeni);
    const bekleyen = [...el.sefAdimlar.children].map((li) => li._adim).filter((a) => a && a.id && !kimlik.has(a.id)
      && a.zaman >= (d.adimlar[d.adimlar.length - 1]?.zaman || ""));
    const toplam = Number.isFinite(d.adimSayisi) ? d.adimSayisi : d.adimlar.length;
    sefAdimlariKur([...d.adimlar, ...bekleyen.reverse()], toplam + bekleyen.length);
  } catch {
    // son adımlar zaten gösteriliyor; tam liste alınamazsa öyle kalır
  }
}

/** Şef paneli açıkken dosyaya dokunan yeni adım gelince harita kısa bir beklemeyle tazelenir. */
function dosyaTazele() {
  clearTimeout(dosyaZaman);
  dosyaZaman = setTimeout(dosyalariYukle, 1500);
}

/** Şef paneli açıkken ajan ya da oturum değişince yeniden çizer. */
export function panelSefGuncelle(oturum, ajanlar) {
  if (!acik?.sef) return;
  acik.oturum = oturum || acik.oturum;
  sefYaz(acik.oturum, ajanlar);
}

/** Ajan detayını açar; önce eldeki özetle çizer, sonra tam veriyi yükler. */
export async function panelAc(sid, ajan, acanOge) {
  acan = acik?.sef ? acan : acanOge || document.activeElement;
  dosyaKontrol?.abort();
  if (seciliDosya) {
    seciliDosya = null;
    seciliVurgu = null;
    vurguFn(null);
  }
  acik = { sid, id: ajan.id, ajan, adimSayisi: 0 };
  modAyarla(false);
  ustYaz(ajan);
  bilgiYaz(ajan);
  tokenYaz(ajan.token);
  yaz(el.brief, "Yükleniyor…");
  sonucYaz(ajan, null);
  el.adimlar.replaceChildren();
  adimlariKur(ajan.sonAdimlar || []);
  if (!dlg.open) dlg.showModal();
  el.kapat.focus();
  await detayYukle();
}

async function detayYukle() {
  if (!acik) return;
  const { sid, id } = acik;
  istekKontrol?.abort();
  istekKontrol = new AbortController();
  try {
    const d = await ajanAl(sid, id, istekKontrol.signal);
    if (!acik || acik.id !== id) return;
    acik.ajan = d;
    ustYaz(d);
    bilgiYaz(d);
    tokenYaz(d.token);
    yaz(el.brief, d.brief || "Görev metni bulunamadı.");
    sonucYaz(d, d.sonuc);
    adimlariKur(d.adimlar || []);
  } catch (e) {
    if (e.name === "AbortError" || !acik) return;
    yaz(el.brief, "Ayrıntılar yüklenemedi. Sunucu çalışıyorsa paneli kapatıp yeniden açın.");
  }
}

/** `ajan` olayı: açık ajan güncellendiyse başlık, bilgi ve token yenilenir */
export function panelAjan(ajan) {
  if (!acik || acik.sef || acik.id !== ajan.id) return;
  const oncekiDurum = acik.ajan.durum;
  acik.ajan = { ...acik.ajan, ...ajan };
  ustYaz(acik.ajan);
  bilgiYaz(acik.ajan);
  tokenYaz(ajan.token);
  // Bitince sonuç raporu için tam detayı yeniden al
  if (oncekiDurum === "calisiyor" && ajan.durum !== "calisiyor") detayYukle();
}

/** `adim` olayı: açık ajana yeni adım eklenir, liste sınırlı tutulur */
export function panelAdim(ajanId, adim) {
  if (acik?.sef) {
    if (adim.dosya) dosyaTazele();
    if (ajanId !== SEF_ID) return;
    if (adim.id) {
      if (acik.sefIdler?.has(adim.id)) return; // tam liste ile yarış: aynı adım iki kez eklenmez
      acik.sefIdler?.add(adim.id);
    }
    el.sefAdimlar.prepend(adimBileseni(adim, { sid: acik.sid, ajanId: SEF_ID }));
    while (el.sefAdimlar.childElementCount > ADIM_SINIRI) el.sefAdimlar.lastElementChild.remove();
    acik.sefAdimSayisi += 1;
    sefAdimSayisiYaz();
    return;
  }
  if (!acik || acik.id !== ajanId) return;
  el.adimlar.prepend(adimOgesi(adim));
  while (el.adimlar.childElementCount > ADIM_SINIRI) el.adimlar.lastElementChild.remove();
  acik.adimSayisi += 1;
  adimSayisiYaz();
}

export function panelSureYenile() {
  if (acik && !acik.sef && acik.ajan.durum === "calisiyor") durumYaz(acik.ajan);
}

export function panelKapat() {
  if (dlg.open) dlg.close();
}
