// Adım bileşeni: zaman çizelgesindeki tek satır. Araç adımları <details> ile açılır; açılınca
// /api/adim/... tembel yüklenir: komutun/girdinin tamamı, çıktının tamamı (satır numaralı, kopyalanabilir),
// Edit/Write için satır farkı. Ajan ve şef adımlarında aynı bileşen kullanılır. Tüm metin textContent ile.

import { adimAl } from "./api.js";
import { adimParcalari, saat, ogeOlustur } from "./bicim.js";
import { satirFarki, satirlar, daralt } from "./fark.js";

const SATIR_SINIRI = 20000; // bir blokta çizilen en çok satır
const FARK_SATIR_SINIRI = 4000;
const KABUK = new Set(["Bash", "PowerShell"]);

const tamSayi = new Intl.NumberFormat("tr-TR");

function dosyaParcalari(yol) {
  const s = String(yol || "");
  const i = Math.max(s.lastIndexOf("/"), s.lastIndexOf("\\"));
  return i < 0 ? { dizin: "", ad: s } : { dizin: s.slice(0, i + 1), ad: s.slice(i + 1) };
}

async function kopyala(metin, dugme) {
  let tamam = false;
  try {
    await navigator.clipboard.writeText(metin);
    tamam = true;
  } catch {
    tamam = false;
  }
  dugme.textContent = tamam ? "Kopyalandı" : "Kopyalanamadı";
  dugme.dataset.durum = tamam ? "tamam" : "hata";
  clearTimeout(dugme._zaman);
  dugme._zaman = setTimeout(() => {
    dugme.textContent = "Kopyala";
    delete dugme.dataset.durum;
  }, 1600);
}

/** Başlıklı, satır numaralı, kaydırılabilir kod bloğu */
function kodBlok(baslik, metin, { hata = false, not = "", sar = false } = {}) {
  const kok = ogeOlustur("section", "kod");
  if (hata) kok.dataset.hata = "true";
  if (sar) kok.dataset.sar = "true"; // düz yazı: satırlar kaydırılmadan sarılır
  const ust = ogeOlustur("header", "kod__ust");
  const l = satirlar(metin);
  const bilgi = l.length > 1 ? `${tamSayi.format(l.length)} satır` : "";
  ust.append(ogeOlustur("span", "kod__baslik", baslik));
  if (bilgi) ust.append(ogeOlustur("span", "kod__bilgi", bilgi));
  const dugme = ogeOlustur("button", "kod__kopyala", "Kopyala");
  dugme.type = "button";
  dugme.setAttribute("aria-label", `${baslik} metnini kopyala`);
  dugme.addEventListener("click", () => kopyala(String(metin ?? ""), dugme));
  ust.append(dugme);
  const pre = ogeOlustur("pre", "kod__govde ince-kaydirma");
  pre.tabIndex = 0;
  pre.setAttribute("aria-label", baslik);
  const code = ogeOlustur("code");
  const parca = document.createDocumentFragment();
  const n = Math.min(l.length, SATIR_SINIRI);
  for (let i = 0; i < n; i += 1) parca.append(ogeOlustur("span", "kod__satir", l[i] || " "));
  code.append(parca);
  pre.append(code);
  kok.append(ust, pre);
  if (l.length > SATIR_SINIRI) {
    kok.append(ogeOlustur("p", "kod__not", `İlk ${tamSayi.format(SATIR_SINIRI)} satır gösteriliyor. Tamamı için Kopyala'yı kullanın.`));
  }
  if (not) kok.append(ogeOlustur("p", "kod__not", not));
  return kok;
}

/** Tek dosyanın satır farkı: eklenen yeşil, silinen kırmızı, uzun aynı bölümler daraltılmış */
function farkBlok(f) {
  const kok = ogeOlustur("section", "fark");
  const ust = ogeOlustur("header", "fark__ust");
  const { dizin, ad } = dosyaParcalari(f.dosya);
  const yol = ogeOlustur("span", "fark__dosya");
  yol.title = f.dosya || "";
  yol.append(ogeOlustur("span", "fark__dizin", dizin), ogeOlustur("span", "fark__ad", ad || "Dosya"));
  ust.append(yol);

  const yeniDosya = f.eski == null;
  const yeniSatir = satirlar(f.yeni);
  if (yeniDosya && yeniSatir.length > FARK_SATIR_SINIRI) {
    ust.append(ogeOlustur("span", "fark__sayi fark__sayi--ekle", `+${tamSayi.format(yeniSatir.length)}`));
    kok.append(ust, kodBlok("Yeni içerik", f.yeni));
    return kok;
  }
  const sonuc = satirFarki(f.eski ?? "", f.yeni ?? "");
  if (sonuc.buyuk) {
    ust.append(ogeOlustur("span", "fark__sayi", "Fark satır satır hesaplanamayacak kadar büyük"));
    const yan = ogeOlustur("div", "fark__yan");
    yan.append(kodBlok("Eski", f.eski), kodBlok("Yeni", f.yeni));
    kok.append(ust, yan);
    return kok;
  }
  const sayilar = ogeOlustur("span", "fark__sayilar");
  sayilar.append(
    ogeOlustur("span", "fark__sayi fark__sayi--ekle", `+${tamSayi.format(sonuc.eklenen)}`),
    ogeOlustur("span", "fark__sayi fark__sayi--sil", `−${tamSayi.format(sonuc.silinen)}`),
  );
  ust.append(sayilar);
  kok.append(ust);
  if (!sonuc.eklenen && !sonuc.silinen) {
    kok.append(ogeOlustur("p", "kod__not", "Eski ve yeni metin aynı."));
    return kok;
  }
  const govde = ogeOlustur("div", "fark__govde ince-kaydirma");
  govde.tabIndex = 0;
  govde.setAttribute("role", "table");
  govde.setAttribute("aria-label", `${ad} farkı`);
  const parca = document.createDocumentFragment();
  let n = 0;
  for (const s of daralt(sonuc.satirlar, 3)) {
    if (n++ > FARK_SATIR_SINIRI) {
      parca.append(ogeOlustur("p", "kod__not", "Fark çok uzun; ilk bölüm gösteriliyor."));
      break;
    }
    if (s.tur === "atla") {
      parca.append(ogeOlustur("div", "fark__atla", `${tamSayi.format(s.adet)} satır aynı`));
      continue;
    }
    const satir = ogeOlustur("div", "fark__satir");
    satir.setAttribute("role", "row");
    satir.dataset.tur = s.tur;
    const isaret = s.tur === "ekle" ? "+" : s.tur === "sil" ? "−" : " ";
    satir.append(
      ogeOlustur("span", "fark__no", s.eskiNo ?? ""),
      ogeOlustur("span", "fark__no", s.yeniNo ?? ""),
      ogeOlustur("span", "fark__isaret", isaret),
      ogeOlustur("span", "fark__metin", s.metin || " "),
    );
    if (s.tur !== "ayni") satir.setAttribute("aria-label", `${s.tur === "ekle" ? "Eklendi" : "Silindi"}: ${s.metin}`);
    parca.append(satir);
  }
  govde.append(parca);
  kok.append(govde);
  return kok;
}

function girdiMetni(d) {
  const g = d.girdi;
  if (g == null) return null;
  if (KABUK.has(d.arac) && typeof g.command === "string") return { baslik: "Komut", metin: g.command };
  if (Array.isArray(d.fark) && d.fark.length) {
    // içerik farkta gösteriliyor; girdiden yalnız kalan alanlar
    const kalan = { ...g };
    for (const k of ["old_string", "new_string", "content", "edits", "new_source"]) delete kalan[k];
    return { baslik: "Girdi", metin: JSON.stringify(kalan, null, 2) };
  }
  return { baslik: "Girdi", metin: JSON.stringify(g, null, 2) };
}

function ayrintiCiz(kap, d, tur) {
  const parca = document.createDocumentFragment();
  // metin ve sonuç adımları: girdi yok, çıktı alanı tam metindir
  if (tur === "metin" || tur === "sonuc") {
    // sonuç adımı SubagentHandback çağrısıdır: rapor girdi.message'ta; metin adımında cikti
    const metin = d.cikti || (typeof d.girdi?.message === "string" ? d.girdi.message : "") || (typeof d.girdi?.text === "string" ? d.girdi.text : "");
    parca.append(metin
      ? kodBlok(tur === "sonuc" ? "Rapor" : "Metin", metin, { sar: true, not: d.ciktiKesildi ? "Metin çok uzun olduğu için 200 000 karakterde kesildi." : "" })
      : ogeOlustur("p", "kod__not", "Bu adımın metni yok."));
    kap.replaceChildren(parca);
    return;
  }
  if (KABUK.has(d.arac) && typeof d.girdi?.description === "string" && d.girdi.description) {
    parca.append(ogeOlustur("p", "adim__aciklama", d.girdi.description));
  }
  const g = girdiMetni(d);
  if (g) parca.append(kodBlok(g.baslik, g.metin));
  for (const f of Array.isArray(d.fark) ? d.fark : []) parca.append(farkBlok(f));
  if (d.cikti == null) {
    parca.append(ogeOlustur("p", "kod__not", "Araç henüz sonuç dönmedi."));
  } else {
    const not = d.ciktiKesildi ? "Çıktı çok uzun olduğu için 200 000 karakterde kesildi." : "";
    parca.append(kodBlok(d.hata ? "Hata çıktısı" : "Çıktı", d.cikti || "(boş çıktı)", { hata: !!d.hata, not }));
  }
  kap.replaceChildren(parca);
}

async function yukle(kap, baglam, adim, det) {
  if (det._yuklendi || det._yukleniyor) return;
  det._yukleniyor = true;
  kap.replaceChildren(ogeOlustur("p", "kod__not", "Yükleniyor…"));
  try {
    const d = await adimAl(baglam.sid, baglam.ajanId, adim.id);
    det._yuklendi = true;
    ayrintiCiz(kap, d, adim.tur || "arac");
  } catch {
    const p = ogeOlustur("p", "kod__not kod__not--hata", "Adımın ayrıntısı yüklenemedi. ");
    const b = ogeOlustur("button", "metin-dugme", "Yeniden dene");
    b.type = "button";
    b.addEventListener("click", () => yukle(kap, baglam, adim, det));
    p.append(b);
    kap.replaceChildren(p);
  } finally {
    det._yukleniyor = false;
  }
}

function ozetSatiri(adim, etiketAdi) {
  const z = ogeOlustur("time", "adim__zaman", saat(adim.zaman));
  if (adim.zaman) z.dateTime = adim.zaman;
  const { etiket, metin } = adimParcalari(adim);
  const ozet = ogeOlustur(etiketAdi, "adim__ozet");
  if (etiket) ozet.append(ogeOlustur("span", "arac-etiketi", etiket));
  if (metin) ozet.append(ogeOlustur("span", "adim__metin", metin));
  return [z, ozet];
}

/**
 * Zaman çizelgesi öğesi. baglam = { sid, ajanId }.
 * Araç adımı ve kimliği varsa açılır-kapanır; açılınca tam ayrıntı yüklenir.
 */
export function adimOgesi(adim, baglam) {
  const li = ogeOlustur("li", "adim");
  li._adim = adim; // tekilleştirme için kaynak adım
  li.dataset.tur = adim.tur || "arac";
  li.dataset.hata = adim.hata ? "true" : "false";
  // kimliği olan her adım açılır: araç (girdi + çıktı + fark), metin ve sonuç (tam metin)
  const acilir = !!(adim.id && baglam?.sid && baglam?.ajanId);
  if (!acilir) {
    const satir = ogeOlustur("div", "adim__satir");
    satir.append(...ozetSatiri(adim, "span"));
    li.append(satir);
    return li;
  }
  const det = ogeOlustur("details", "adim__ac");
  const sum = ogeOlustur("summary", "adim__satir");
  sum.append(...ozetSatiri(adim, "span"));
  const kap = ogeOlustur("div", "adim__ayrinti");
  det.append(sum, kap);
  det.addEventListener("toggle", () => {
    if (det.open) yukle(kap, baglam, adim, det);
  });
  li.append(det);
  return li;
}
