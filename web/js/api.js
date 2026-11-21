// Sunucu ile iletişim: JSON uçları ve yeniden bağlanan SSE

async function jsonAl(yol, sinyal) {
  const yanit = await fetch(yol, { cache: "no-store", signal: sinyal });
  if (!yanit.ok) throw new Error(`${yol}: ${yanit.status}`);
  return yanit.json();
}

export const oturumlariAl = (sinyal) => jsonAl("/api/oturumlar", sinyal);
export const oturumAl = (sid, sinyal) => jsonAl(`/api/oturum/${encodeURIComponent(sid)}`, sinyal);
/** secenek.son: yalnız son N adım (sunucu desteklemiyorsa tümü döner) */
export const ajanAl = (sid, id, sinyal, secenek = {}) =>
  jsonAl(`/api/ajan/${encodeURIComponent(sid)}/${encodeURIComponent(id)}${secenek.son ? `?son=${secenek.son}` : ""}`, sinyal);
const e = encodeURIComponent;
/** Tek adımın tam ayrıntısı: girdi, çıktı, fark (sözleşme v2) */
export const adimAl = (sid, ajanId, adimId, sinyal) => jsonAl(`/api/adim/${e(sid)}/${e(ajanId)}/${e(adimId)}`, sinyal);
export const dosyalarAl = (sid, sinyal) => jsonAl(`/api/oturum/${e(sid)}/dosyalar`, sinyal);
export const kayitAl = (sid, sinyal) => jsonAl(`/api/oturum/${e(sid)}/kayit`, sinyal);

/**
 * EventSource'u açar; tarayıcı kendi kendine yeniden bağlanamazsa (CLOSED)
 * artan beklemeyle yeniden kurar. Tek bir kaynak açık kalır.
 */
export function olaylariDinle({ oturumlar, ajan, adim, baglandi, koptu }) {
  let kaynak = null;
  let bekleme = 1000;
  let zamanlayici = 0;

  const coz = (fn) => (e) => {
    let veri;
    try {
      veri = JSON.parse(e.data);
    } catch {
      return;
    }
    fn(veri);
  };

  function kur() {
    zamanlayici = 0;
    // Sunucunun açtığı uygulama penceresi (?pencere=1) kendini öyle tanıtır; sıradan sekmeler
    // pencere açma kararında sayılmaz.
    const pencere = new URLSearchParams(location.search).get("pencere") === "1";
    kaynak = new EventSource(pencere ? "/olaylar?pencere=1" : "/olaylar");
    kaynak.addEventListener("open", () => {
      bekleme = 1000;
      baglandi();
    });
    kaynak.addEventListener("oturumlar", coz(oturumlar));
    kaynak.addEventListener("ajan", coz(ajan));
    kaynak.addEventListener("adim", coz(adim));
    kaynak.addEventListener("error", () => {
      koptu();
      if (kaynak.readyState === EventSource.CLOSED) {
        kaynak.close();
        kaynak = null;
        if (!zamanlayici) {
          zamanlayici = setTimeout(kur, bekleme);
          bekleme = Math.min(bekleme * 2, 15000);
        }
      }
    });
  }

  kur();
}
