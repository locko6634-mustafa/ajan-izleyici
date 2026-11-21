// Sahnenin HTML katmanı (Galaksi labels.js): gezegen etiketleri, güneşin altında "Şef" hapı, ipucu,
// QA bağlantı açıklaması. Canvas'a metin çizilmez. DOM yalnız değer değişince yazılır.

import { ogeOlustur } from "../bicim.js";

export function etiketlerKur(kap, { onSec }) {
  const katman = ogeOlustur("div", "gs-katman");
  kap.append(katman);

  const sef = ogeOlustur("button", "gs-sef");
  sef.type = "button";
  const sefAd = ogeOlustur("span", "gs-sef__ad", "Şef");
  sef.append(sefAd);
  sef.setAttribute("aria-label", "Şef özetini aç");
  const sefAlt = ogeOlustur("span", "gs-sef-alt");
  katman.append(sef, sefAlt);
  sef.addEventListener("click", (e) => {
    e.stopPropagation();
    onSec("__sef__", sef);
  });
  sef.addEventListener("pointerdown", (e) => e.stopPropagation());

  const ipucu = ogeOlustur("div", "gs-ipucu");
  ipucu.setAttribute("aria-hidden", "true");
  katman.append(ipucu);

  const lejant = ogeOlustur("div", "gs-lejant");
  lejant.hidden = true;
  const satir = (tur, metin) => {
    const s = ogeOlustur("span", "gs-lejant__satir");
    s.dataset.tur = tur;
    const c = ogeOlustur("span", "gs-lejant__cizgi");
    c.setAttribute("aria-hidden", "true");
    s.append(c, ogeOlustur("span", null, metin));
    return s;
  };
  lejant.append(satir("denetim", "QA denetimi"), satir("duzeltme", "Düzeltme"));
  katman.append(lejant);

  const ogeler = new Map(); // id -> { el, ad, alt, w, h, lx, ly, lv, lo }

  function oge(id) {
    let o = ogeler.get(id);
    if (o) return o;
    const el = ogeOlustur("button", "gs-etiket");
    el.type = "button";
    const ad = ogeOlustur("span", "gs-etiket__ad");
    const alt = ogeOlustur("span", "gs-etiket__alt");
    el.append(ad, alt);
    el.addEventListener("click", (e) => {
      e.stopPropagation();
      onSec(id, el);
    });
    el.addEventListener("pointerdown", (e) => e.stopPropagation());
    katman.append(el);
    o = { el, ad, alt, w: 0, h: 0, lx: NaN, ly: NaN, lv: null, lo: -1, metin: "", altMetin: "" };
    ogeler.set(id, o);
    return o;
  }

  function konum(o, x, y, gorunur, op) {
    const rx = Math.round(x * 2) / 2;
    const ry = Math.round(y * 2) / 2;
    const ro = Math.round(op * 50) / 50;
    if (rx === o.lx && ry === o.ly && gorunur === o.lv && ro === o.lo) return;
    o.lx = rx;
    o.ly = ry;
    o.lv = gorunur;
    o.lo = ro;
    o.el.style.transform = `translate(${rx}px, ${ry}px) translate(-50%, 0)`;
    o.el.style.visibility = gorunur ? "visible" : "hidden";
    o.el.style.opacity = String(ro);
  }

  const sefO = { el: sef, w: 0, h: 0, lx: NaN, ly: NaN, lv: null, lo: -1 };
  const sefAltO = { el: sefAlt, w: 0, h: 0, lx: NaN, ly: NaN, lv: null, lo: -1 };

  return {
    katman,
    oge,
    konum,
    sefO,
    sefAltO,
    metin(id, ad, alt, etiket) {
      const o = oge(id);
      if (o.metin !== ad) {
        o.metin = ad;
        o.ad.textContent = ad;
        o.w = 0;
      }
      if (o.altMetin !== alt) {
        o.altMetin = alt;
        o.alt.textContent = alt;
        o.w = 0;
      }
      if (o.el.getAttribute("aria-label") !== etiket) o.el.setAttribute("aria-label", etiket);
    },
    kaldir(id) {
      const o = ogeler.get(id);
      if (o) {
        o.el.remove();
        ogeler.delete(id);
      }
    },
    temizle() {
      for (const o of ogeler.values()) o.el.remove();
      ogeler.clear();
    },
    olc(o) {
      if (!o.w) {
        o.w = o.el.offsetWidth;
        o.h = o.el.offsetHeight;
      }
      return o.w > 0;
    },
    sefMetin(ad, alt) {
      if (sefAd.textContent !== ad) {
        sefAd.textContent = ad;
        sefO.w = 0;
      }
      if (sefAlt.textContent !== alt) {
        sefAlt.textContent = alt;
        sefAltO.w = 0;
      }
    },
    sefSecili(secili) {
      sef.dataset.secili = secili ? "true" : "false";
    },
    ipucuGoster(metin, x, y, gen) {
      if (ipucu.textContent !== metin) ipucu.textContent = metin;
      const tw = ipucu.offsetWidth || 120;
      let tx = x + 14;
      let ty = y - 30;
      if (tx + tw > gen - 8) tx = x - tw - 14;
      if (ty < 6) ty = y + 16;
      ipucu.style.transform = `translate(${tx}px, ${ty}px)`;
      ipucu.classList.add("gs-acik");
    },
    ipucuGizle() {
      ipucu.classList.remove("gs-acik");
    },
    lejant(goster) {
      lejant.hidden = !goster;
    },
    goster() {
      katman.classList.add("gs-in");
    },
  };
}
