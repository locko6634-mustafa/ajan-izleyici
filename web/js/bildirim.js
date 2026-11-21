// Ajan bitince/hata verince bildirim: pencere odaktaysa ya da izin yoksa uygulama içi toast

import { modelAdi, sure, ajanSuresi, ogeOlustur } from "./bicim.js";

const TOAST_MS = 6000;
const TOAST_MAX = 3;
let kap = null;

export function bildirimKur(kapsayici) {
  kap = kapsayici;
  if ("Notification" in window && Notification.permission === "default") {
    Notification.requestPermission().catch(() => {});
  }
}

function toast(baslik, govde, ajan) {
  if (!kap) return;
  const el = ogeOlustur("div", "toast");
  el.dataset.model = ajan.model || "diger";
  el.dataset.durum = ajan.durum;
  el.append(ogeOlustur("p", "toast__baslik", baslik), ogeOlustur("p", "toast__govde", govde));
  kap.append(el);
  while (kap.childElementCount > TOAST_MAX) kap.firstElementChild.remove();
  setTimeout(() => {
    el.dataset.cikiyor = "true";
    setTimeout(() => el.remove(), 300);
  }, TOAST_MS);
}

/** Uygulama içi kısa bilgi (ör. yükleme hatası) */
export function bilgiBildir(metin) {
  toast("Bilgi", metin, { model: "diger", durum: "hata" });
}

/** calisiyor -> bitti/hata geçişinde çağrılır */
export function ajanBildir(ajan, oturumBasligi) {
  const ad = ajan.aciklama || ajan.tur || "Ajan";
  const baslik = ajan.durum === "hata" ? `${ad} hata verdi` : `${ad} bitti`;
  const govde = `${modelAdi(ajan.model, ajan.modelTam)}, ${sure(ajanSuresi(ajan))} sürdü. ${oturumBasligi || ""}`.trim();
  const odakta = document.hasFocus() && !document.hidden;
  if (!odakta && "Notification" in window && Notification.permission === "granted") {
    try {
      const n = new Notification(baslik, { body: govde, tag: `${ajan.oturum}/${ajan.id}`, silent: false });
      n.addEventListener("click", () => {
        window.focus();
        n.close();
      });
      return;
    } catch {
      // bazı ortamlarda sayfa içinden Notification oluşturulamaz; toast'a düş
    }
  }
  toast(baslik, govde, ajan);
}
