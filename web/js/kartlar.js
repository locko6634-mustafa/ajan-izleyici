// Ajan kartları: kimliğe göre tutulur, olay başına yalnız ilgili kart güncellenir

import { adimParcalari, tokenKisa, tokenTam, sure, ajanSuresi, modelAdi, DURUM_METIN, yaz, ozellik, ogeOlustur } from "./bicim.js";

const kartlar = new Map(); // ajan id -> { li, dugme, model, durumMetin, aciklama, adim, sure, token, ajan }
let ul = null;
let secimFn = () => {};

export function kartlarKur(kok, onSec) {
  ul = kok;
  secimFn = onSec;
}

function kartOlustur(ajan) {
  const li = ogeOlustur("li");
  const dugme = ogeOlustur("button", "kart");
  dugme.type = "button";
  dugme.setAttribute("aria-haspopup", "dialog");
  const ust = ogeOlustur("span", "kart__ust");
  const model = ogeOlustur("span", "kart__model");
  const durumKap = ogeOlustur("span", "kart__durum");
  const nokta = ogeOlustur("span", "kart__nokta");
  nokta.setAttribute("aria-hidden", "true");
  const durumMetin = ogeOlustur("span");
  durumKap.append(nokta, durumMetin);
  ust.append(model, durumKap);
  const aciklama = ogeOlustur("span", "kart__aciklama");
  const adim = ogeOlustur("span", "kart__adim");
  const adimEtiket = ogeOlustur("span", "arac-etiketi");
  const adimOzet = ogeOlustur("span", "kart__adim-metin");
  adim.append(adimEtiket, adimOzet);
  const alt = ogeOlustur("span", "kart__alt");
  const [sureKap, sureEl] = olcu("kart__olcu", "süre");
  const [tokenKap, token] = olcu("kart__olcu kart__olcu--token", "token");
  alt.append(sureKap, tokenKap);
  const isik = ogeOlustur("span", "kart__isik");
  isik.setAttribute("aria-hidden", "true");
  dugme.append(isik, ust, aciklama, adim, alt);
  li.append(dugme);
  const k = { li, dugme, model, durumMetin, aciklama, adim, adimEtiket, adimOzet, sure: sureEl, token, ajan };
  dugme.addEventListener("click", () => secimFn(k.ajan.id, dugme));
  return k;
}

/** Büyük sayı + küçük birim */
function olcu(sinif, birim) {
  const kap = ogeOlustur("span", sinif);
  const deger = ogeOlustur("span", "kart__deger");
  kap.append(deger, ogeOlustur("span", "kart__birim", birim));
  return [kap, deger];
}

function sonAdimMetni(ajan) {
  return ajan.sonAdimlar?.[ajan.sonAdimlar.length - 1] || null;
}

function adimYaz(k, adim) {
  if (adim) {
    k.adimVar = true;
    const { etiket, metin } = adimParcalari(adim);
    yaz(k.adimEtiket, etiket);
    k.adimEtiket.hidden = !etiket;
    yaz(k.adimOzet, metin);
    ozellik(k.adim, "data-hata", adim.hata ? "true" : "false");
    ozellik(k.adim, "data-tur", adim.tur || "arac");
  } else if (!k.adimVar) {
    k.adimEtiket.hidden = true;
    yaz(k.adimOzet, k.ajan.durum === "calisiyor" ? "Başlıyor" : "Adım kaydı yok");
  }
}

function kartGuncelle(k, ajan) {
  k.ajan = ajan;
  ozellik(k.dugme, "data-model", ajan.model || "diger");
  ozellik(k.dugme, "data-durum", ajan.durum);
  yaz(k.model, modelAdi(ajan.model, ajan.modelTam));
  yaz(k.durumMetin, DURUM_METIN[ajan.durum] || ajan.durum);
  yaz(k.aciklama, ajan.aciklama || ajan.tur || "Adsız görev");
  adimYaz(k, sonAdimMetni(ajan));
  yaz(k.sure, sure(ajanSuresi(ajan)));
  // tekrar oynatmada token yalnız bitmiş ajan için bilinir
  const tokenYok = ajan.tekrar && !ajan.token;
  yaz(k.token, tokenYok ? "—" : tokenKisa(ajan.token?.toplam));
  ozellik(k.token, "title", tokenYok ? "Token bu anda bilinmiyor" : `${tokenTam(ajan.token?.toplam)} token`);
  ozellik(
    k.dugme,
    "aria-label",
    `${ajan.aciklama || ajan.tur}, ${modelAdi(ajan.model, ajan.modelTam)}, ${DURUM_METIN[ajan.durum] || ""}, ` +
      `${sure(ajanSuresi(ajan))}, ${tokenTam(ajan.token?.toplam)} token`
  );
}

/** Seçili oturum değişince bütün kartları yeniden kurar. */
export function kartlariKur(ajanlar) {
  kartlar.clear();
  const parca = document.createDocumentFragment();
  for (const a of ajanlar) {
    const k = kartOlustur(a);
    kartGuncelle(k, a);
    kartlar.set(a.id, k);
    parca.append(k.li);
  }
  ul.replaceChildren(parca);
}

/** Tek ajanı ekler ya da günceller (başlangıç sırası korunur: yeni ajan sona eklenir). */
export function kartGuncelleYaDaEkle(ajan) {
  let k = kartlar.get(ajan.id);
  if (!k) {
    k = kartOlustur(ajan);
    kartlar.set(ajan.id, k);
    ul.append(k.li);
  }
  kartGuncelle(k, ajan);
}

export function kartAdim(ajanId, adim) {
  const k = kartlar.get(ajanId);
  if (k) adimYaz(k, adim);
}

/** Çalışan kartların süresini canlı sayar (saniyede bir çağrılır). */
export function sureleriYenile(simdi = Date.now()) {
  for (const k of kartlar.values()) {
    if (k.ajan.durum === "calisiyor") yaz(k.sure, sure(ajanSuresi(k.ajan, simdi)));
  }
}

export function kartSecimi(ajanId) {
  for (const [id, k] of kartlar) ozellik(k.dugme, "aria-expanded", id === ajanId ? "true" : "false");
}

export function kartOdakla(ajanId) {
  kartlar.get(ajanId)?.dugme.focus();
}

export function kartDugmesi(ajanId) {
  return kartlar.get(ajanId)?.dugme || null;
}

export function kartSayisi() {
  return kartlar.size;
}
