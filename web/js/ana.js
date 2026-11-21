// Giriş noktası: veri akışını modüllere dağıtır

import { oturumAl, olaylariDinle } from "./api.js";
import { durum, SEF_ID, seciliOturum, oturumTokenToplami, calisanSayisi, durumGecisi } from "./durum.js";
import { listeKur, listeGuncelle, listeSecimi } from "./liste.js";
import { kartlarKur, kartlariKur, kartGuncelleYaDaEkle, kartAdim, sureleriYenile, kartSecimi, kartDugmesi } from "./kartlar.js";
import { sahneKur, sahneAjanlar, sahneAjan, sahneAtim, sahneSecimi } from "./sahne.js";
import { panelKur, panelAc, panelSefAc, panelSefGuncelle, panelAjan, panelAdim, panelSureYenile, panelAcikAjan, panelKapat } from "./panel.js";
import { bildirimKur, ajanBildir } from "./bildirim.js";
import { tokenKisa, tokenTam, yaz, goreli, zamanMs } from "./bicim.js";

const $ = (id) => document.getElementById(id);
const ogeler = {
  baslik: $("baslik"),
  altBaslik: $("alt-baslik"),
  token: $("toplam-token"),
  tokenDeger: $("toplam-token-deger"),
  baglanti: $("baglanti"),
  bos: $("bos-durum"),
  kartlar: $("kartlar"),
};

let yukleKontrol = null;
let sureZamanlayici = 0;

// ---------- üst başlık ----------

function ustGuncelle() {
  const o = seciliOturum();
  if (!o) {
    yaz(ogeler.baslik, durum.secili ? "Sohbet bulunamadı" : "Sohbet seçilmedi");
    yaz(ogeler.altBaslik, "Soldaki listeden bir sohbet seçin.");
    ogeler.token.hidden = true;
    document.title = "Ajan İzleyici";
    return;
  }
  yaz(ogeler.baslik, o.baslik);
  const n = durum.ajanlar.size || o.toplamAjan;
  const calisan = durum.ajanlar.size ? calisanSayisi() : o.calisanAjan;
  const parcalar = [o.proje];
  parcalar.push(calisan > 0 ? `${calisan} / ${n} ajan çalışıyor` : `${n} ajan, hepsi tamamlandı`);
  if (!o.aktif) parcalar.push(`son etkinlik ${goreli(o.sonEtkinlik)}`);
  yaz(ogeler.altBaslik, parcalar.join(", "));
  const toplam = durum.ajanlar.size ? oturumTokenToplami() : o.token?.toplam || 0;
  yaz(ogeler.tokenDeger, tokenKisa(toplam));
  ogeler.token.title = `${tokenTam(toplam)} token`;
  ogeler.token.hidden = false;
  document.title = calisan > 0 ? `(${calisan}) ${o.baslik} - Ajan İzleyici` : `${o.baslik} - Ajan İzleyici`;
}

function bosDurumGuncelle() {
  const secili = !!seciliOturum();
  ogeler.bos.hidden = secili && durum.ajanlar.size > 0;
  if (secili && durum.ajanlar.size === 0) {
    yaz(ogeler.bos, "Bu sohbette henüz ajan başlatılmadı.");
  } else if (!secili) {
    yaz(ogeler.bos, "Şu an çalışan orkestrasyon yok. Orkestrasyon şefi kullanıldığında burada görünecek.");
  }
}

// ---------- süre sayacı: yalnız çalışan ajan varken ve görünürken ----------

function sureSayaciniAyarla() {
  const gerek = calisanSayisi() > 0 && !document.hidden;
  if (gerek && !sureZamanlayici) {
    sureZamanlayici = setInterval(() => {
      const simdi = Date.now();
      sureleriYenile(simdi);
      panelSureYenile();
    }, 1000);
  } else if (!gerek && sureZamanlayici) {
    clearInterval(sureZamanlayici);
    sureZamanlayici = 0;
  }
}

// ---------- seçim ----------

async function oturumSec(sid, elle = false) {
  if (elle) durum.elleSecildi = true;
  if (sid === durum.secili && durum.ajanlar.size) return;
  panelKapat();
  durum.secili = sid;
  durum.ajanlar = new Map();
  listeSecimi(sid);
  kartlariKur([]);
  sahneAjanlar([]);
  ustGuncelle();
  bosDurumGuncelle();
  await oturumYukle();
}

async function oturumYukle() {
  const sid = durum.secili;
  if (!sid) return;
  yukleKontrol?.abort();
  yukleKontrol = new AbortController();
  try {
    const d = await oturumAl(sid, yukleKontrol.signal);
    if (durum.secili !== sid) return;
    durum.ajanlar = new Map((d.ajanlar || []).map((a) => [a.id, a]));
    for (const a of durum.ajanlar.values()) durumGecisi(a);
    kartlariKur(d.ajanlar || []);
    sahneAjanlar(d.ajanlar || []);
    const acikId = panelAcikAjan();
    kartSecimi(acikId);
    sahneSecimi(acikId);
    ustGuncelle();
    bosDurumGuncelle();
    sureSayaciniAyarla();
  } catch (e) {
    if (e.name === "AbortError") return;
    yaz(ogeler.bos, "Sohbetin ajanları yüklenemedi. Bağlantı gelince yeniden denenecek.");
    ogeler.bos.hidden = false;
  }
}

function sefSec(acan) {
  kartSecimi(null);
  sahneSecimi(SEF_ID);
  panelSefAc(seciliOturum(), [...durum.ajanlar.values()], acan, (id) => ajanSec(id, kartDugmesi(id)));
}

function ajanSec(id, acan) {
  if (id === SEF_ID) return sefSec(acan);
  const a = durum.ajanlar.get(id);
  if (!a) return;
  kartSecimi(id);
  sahneSecimi(id);
  // Sahneden açıldıysa kapanınca odak ilgili karta dönsün
  const odak = acan instanceof HTMLCanvasElement ? kartDugmesi(id) || acan : acan;
  panelAc(durum.secili, a, odak);
}

function otomatikSec() {
  if (durum.elleSecildi && durum.secili && seciliOturum()) return;
  if (durum.secili && seciliOturum()) {
    // Otomatik seçilmiş oturum bittiyse ve yeni bir canlı orkestrasyon varsa ona geç
    const o = seciliOturum();
    if (o.aktif || durum.elleSecildi) return;
  }
  const canli = durum.oturumlar.find((o) => o.orkestrasyon && o.aktif);
  if (canli && canli.id !== durum.secili) oturumSec(canli.id);
}

// ---------- olaylar ----------

function oturumlarGeldi(liste) {
  durum.oturumlar = Array.isArray(liste) ? liste : [];
  listeGuncelle(durum.oturumlar);
  const o = seciliOturum();
  // Kaçırılan ajan varsa (ör. yeniden bağlanma) seçili oturumu tazele
  if (o && o.toplamAjan > durum.ajanlar.size) oturumYukle();
  otomatikSec();
  ustGuncelle();
  bosDurumGuncelle();
}

function ajanGeldi(ajan) {
  const onceki = durumGecisi(ajan);
  const sonuclandi = ajan.durum === "bitti" || ajan.durum === "hata";
  // Hiç çalışırken görülmemiş (başka sohbette, sayfa açıldığında zaten çalışan) ajan yeni bittiyse de bildir
  const yeniBitti = onceki === undefined && sonuclandi && Date.now() - (zamanMs(ajan.bitis) ?? 0) < 30000;
  if ((onceki === "calisiyor" && sonuclandi) || yeniBitti) {
    const o = durum.oturumlar.find((x) => x.id === ajan.oturum);
    ajanBildir(ajan, o && o.id !== durum.secili ? o.baslik : "");
  }
  if (ajan.oturum !== durum.secili) return;
  durum.ajanlar.set(ajan.id, ajan);
  kartGuncelleYaDaEkle(ajan);
  sahneAjan(ajan);
  panelAjan(ajan);
  panelSefGuncelle(seciliOturum(), [...durum.ajanlar.values()]);
  ustGuncelle();
  bosDurumGuncelle();
  sureSayaciniAyarla();
}

function adimGeldi({ oturum, ajan, adim }) {
  if (oturum !== durum.secili || !adim) return;
  sahneAtim(ajan);
  kartAdim(ajan, adim);
  panelAdim(ajan, adim);
}

function baglantiDurumu(bagli) {
  durum.bagli = bagli;
  ogeler.baglanti.hidden = bagli;
  if (!bagli) yaz(ogeler.baglanti, "Sunucuyla bağlantı koptu, yeniden deneniyor");
}

// ---------- başlat ----------

function baslat() {
  listeKur(document.querySelector(".liste"), oturumSec);
  kartlarKur(ogeler.kartlar, ajanSec);
  sahneKur($("sahne"), ajanSec);
  panelKur($("panel"), () => {
    kartSecimi(null);
    sahneSecimi(null);
  });
  bildirimKur($("toastlar"));
  document.addEventListener("visibilitychange", sureSayaciniAyarla);

  let ilkBaglanti = true;
  olaylariDinle({
    oturumlar: oturumlarGeldi,
    ajan: ajanGeldi,
    adim: adimGeldi,
    baglandi: () => {
      baglantiDurumu(true);
      if (!ilkBaglanti) oturumYukle(); // kopukken kaçan güncellemeleri al
      ilkBaglanti = false;
    },
    koptu: () => baglantiDurumu(false),
  });
}

baslat();
