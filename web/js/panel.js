// Detay paneli: yerel <dialog>, ESC ile kapanır, kapanınca odak açan öğeye döner

import { ajanAl } from "./api.js";
import { SEF_ID } from "./durum.js";
import {
  adimParcalari, tokenTam, tokenKisa, sure, ajanSuresi, modelAdi, DURUM_METIN, saat, tarihSaat, yaz, ozellik, ogeOlustur,
} from "./bicim.js";

const ADIM_SINIRI = 300; // DOM'da tutulan en çok adım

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
  const li = ogeOlustur("li", "adim");
  li.dataset.tur = adim.tur || "arac";
  li.dataset.hata = adim.hata ? "true" : "false";
  const z = ogeOlustur("time", "adim__zaman", saat(adim.zaman));
  if (adim.zaman) z.dateTime = adim.zaman;
  const { etiket, metin } = adimParcalari(adim);
  const ozet = ogeOlustur("span", "adim__ozet");
  if (etiket) ozet.append(ogeOlustur("span", "arac-etiketi", etiket));
  if (metin) ozet.append(ogeOlustur("span", "adim__metin", metin));
  li.append(z, ozet);
  return li;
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

  const t = { girdi: 0, cikti: 0, onbellekOkuma: 0, onbellekYazma: 0, toplam: 0 };
  for (const a of ajanlar) for (const k of Object.keys(t)) t[k] += a.token?.[k] || 0;
  tokenYaz(t);
}

let sefAjanSec = () => {};

/** Şefe tıklanınca oturum özetini ve ajan listesini açar. */
export function panelSefAc(oturum, ajanlar, acanOge, onAjanSec) {
  istekKontrol?.abort();
  acan = acanOge || document.activeElement;
  sefAjanSec = onAjanSec;
  acik = { sef: true, id: SEF_ID, oturum };
  modAyarla(true);
  sefYaz(oturum, ajanlar);
  if (!dlg.open) dlg.showModal();
  el.kapat.focus();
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
