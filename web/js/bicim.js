// Türkçe sayı, süre ve zaman biçimleri

const tamSayi = new Intl.NumberFormat("tr-TR");
const ondalik = new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 1 });
const saatBicim = new Intl.DateTimeFormat("tr-TR", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
const tarihBicim = new Intl.DateTimeFormat("tr-TR", { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" });

/** 12400 -> "12,4 B", 1250000 -> "1,3 M" */
export function tokenKisa(n) {
  const v = Number(n) || 0;
  if (v < 1000) return tamSayi.format(v);
  if (v < 1e6) return `${v < 1e5 ? ondalik.format(v / 1e3) : tamSayi.format(Math.round(v / 1e3))} B`;
  return `${v < 1e8 ? ondalik.format(v / 1e6) : tamSayi.format(Math.round(v / 1e6))} M`;
}

export function tokenTam(n) {
  return tamSayi.format(Number(n) || 0);
}

/** 134000 -> "2 dk 14 sn" */
export function sure(ms) {
  const s = Math.max(0, Math.floor((Number(ms) || 0) / 1000));
  if (s < 60) return `${s} sn`;
  const dk = Math.floor(s / 60);
  if (dk < 60) return `${dk} dk ${s % 60} sn`;
  const sa = Math.floor(dk / 60);
  return `${sa} sa ${dk % 60} dk`;
}

export function zamanMs(iso) {
  const t = Date.parse(iso);
  return Number.isFinite(t) ? t : null;
}

export function saat(iso) {
  const t = zamanMs(iso);
  return t === null ? "" : saatBicim.format(t);
}

export function tarihSaat(iso) {
  const t = zamanMs(iso);
  return t === null ? "" : tarihBicim.format(t);
}

/** "3 gün önce", "az önce" */
export function goreli(iso, simdi = Date.now()) {
  const t = zamanMs(iso);
  if (t === null) return "";
  const s = Math.round((simdi - t) / 1000);
  if (s < 60) return "az önce";
  const dk = Math.round(s / 60);
  if (dk < 60) return `${dk} dk önce`;
  const sa = Math.round(dk / 60);
  if (sa < 24) return `${sa} saat önce`;
  const gun = Math.round(sa / 24);
  return `${gun} gün önce`;
}

const MODEL_AD = { opus: "Opus", sonnet: "Sonnet", haiku: "Haiku", fable: "Fable", diger: "Diğer model" };

/** "claude-sonnet-5-5" -> "Sonnet 5.5"; tanınmazsa ailenin adı */
export function modelAdi(model, modelTam) {
  const ad = MODEL_AD[model] || MODEL_AD.diger;
  if (model !== "diger" && typeof modelTam === "string") {
    const m = modelTam.match(new RegExp(`${model}-(\\d+)(?:-(\\d+))?`));
    if (m) return `${ad} ${m[1]}${m[2] ? `.${m[2]}` : ""}`;
  }
  return ad;
}

export const DURUM_METIN = {
  calisiyor: "Çalışıyor",
  bitti: "Bitti",
  hata: "Hata verdi",
  durduruldu: "Durduruldu",
};

/** Çalışan ajanın süresi canlı, bitenin sabit */
export function ajanSuresi(ajan, simdi = Date.now()) {
  if (ajan.durum === "calisiyor") {
    const b = zamanMs(ajan.baslangic);
    if (b !== null) return Math.max(ajan.sureMs || 0, simdi - b);
  }
  return ajan.sureMs || 0;
}

/** Metni yalnız değiştiyse yaz (gereksiz yeniden yerleşimi önler) */
export function yaz(el, metin) {
  const s = metin == null ? "" : String(metin);
  if (el.textContent !== s) el.textContent = s;
}

export function ozellik(el, ad, deger) {
  const s = String(deger);
  if (el.getAttribute(ad) !== s) el.setAttribute(ad, s);
}

export function ogeOlustur(etiket, sinif, metin) {
  const el = document.createElement(etiket);
  if (sinif) el.className = sinif;
  if (metin != null) el.textContent = metin;
  return el;
}

/** Araç adını sadeleştirir: "mcp__Sunucu__arac_adi" -> "arac_adi" */
function aracAdi(ad) {
  if (!ad) return "";
  if (ad.startsWith("mcp__")) return ad.split("__").pop() || ad;
  return ad;
}

/**
 * Adım özetini etiket + metin olarak ayırır (" · " ayracı gösterilmez).
 * arac: { etiket: "Read", metin: "index.html" }; metin: { etiket: "", metin }; sonuc: { etiket: "Rapor", metin }
 */
export function adimParcalari(adim) {
  const ozet = adim?.ozet || "";
  const i = ozet.indexOf(" · ");
  if (adim?.tur === "sonuc") {
    return { etiket: "Rapor", metin: i >= 0 ? ozet.slice(i + 3) : "Raporunu teslim etti" };
  }
  if (adim?.tur === "metin") return { etiket: "", metin: ozet };
  const arac = adim?.arac || (i >= 0 ? ozet.slice(0, i) : "");
  let metin = ozet;
  if (arac && ozet.startsWith(`${arac} · `)) metin = ozet.slice(arac.length + 3);
  else if (arac && ozet === arac) metin = "";
  return { etiket: aracAdi(arac), metin };
}
