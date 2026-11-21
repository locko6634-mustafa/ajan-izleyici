// Sol sohbet listesi: satırlar kimliğe göre tutulur, yalnız değişen alanlar yazılır

import { tokenKisa, tokenTam, yaz, ozellik, ogeOlustur, goreli } from "./bicim.js";

const satirlar = new Map(); // sid -> { li, dugme, baslik, proje, token, rozet }
let secimFn = () => {};
let seciliId = null;

const gruplar = {};

export function listeKur(kok, onSec) {
  secimFn = onSec;
  for (const g of kok.querySelectorAll("[data-grup]")) {
    gruplar[g.dataset.grup] = g.querySelector(".liste__ogeler");
  }
  // Ok tuşlarıyla satırlar arasında gezinme
  kok.addEventListener("keydown", (e) => {
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    const dugmeler = [...kok.querySelectorAll(".sohbet")].filter((d) => d.offsetParent !== null);
    const i = dugmeler.indexOf(document.activeElement);
    if (i < 0) return;
    e.preventDefault();
    const j = Math.min(dugmeler.length - 1, Math.max(0, i + (e.key === "ArrowDown" ? 1 : -1)));
    dugmeler[j].focus();
  });
}

function grupAdi(o) {
  if (!o.orkestrasyon) return "diger";
  return o.aktif ? "canli" : "gecmis";
}

function satirOlustur(o) {
  const li = ogeOlustur("li", "liste__oge");
  const dugme = ogeOlustur("button", "sohbet");
  dugme.type = "button";
  const baslik = ogeOlustur("span", "sohbet__baslik");
  const proje = ogeOlustur("span", "sohbet__proje");
  const token = ogeOlustur("span", "sohbet__token");
  const rozet = ogeOlustur("span", "sohbet__rozet");
  dugme.append(baslik, token, proje, rozet);
  li.append(dugme);
  dugme.addEventListener("click", () => secimFn(o.id, true));
  return { li, dugme, baslik, proje, token, rozet };
}

function satirGuncelle(s, o) {
  yaz(s.baslik, o.baslik);
  const g = grupAdi(o);
  yaz(s.proje, g === "gecmis" ? `${o.proje}, ${goreli(o.sonEtkinlik)}` : o.proje);
  yaz(s.token, tokenKisa(o.token?.toplam));
  ozellik(s.token, "title", `${tokenTam(o.token?.toplam)} token`);
  s.rozet.hidden = !(o.calisanAjan > 0);
  yaz(s.rozet, o.calisanAjan > 0 ? String(o.calisanAjan) : "");
  ozellik(s.rozet, "title", `${o.calisanAjan} ajan çalışıyor`);
  const ajanMetni = o.calisanAjan > 0 ? `, ${o.calisanAjan} ajan çalışıyor` : "";
  ozellik(s.dugme, "aria-label", `${o.baslik}, ${o.proje}${ajanMetni}, ${tokenTam(o.token?.toplam)} token`);
  ozellik(s.dugme, "aria-current", o.id === seciliId ? "true" : "false");
}

/** Liste sırasını ve içeriğini günceller; DOM'u yalnız gerektiğinde taşır. */
export function listeGuncelle(oturumlar) {
  const gorulen = new Set();
  const sirali = { canli: [], diger: [], gecmis: [] };
  for (const o of oturumlar) {
    gorulen.add(o.id);
    let s = satirlar.get(o.id);
    if (!s) {
      s = satirOlustur(o);
      satirlar.set(o.id, s);
    }
    satirGuncelle(s, o);
    sirali[grupAdi(o)].push(s.li);
  }
  for (const [id, s] of satirlar) {
    if (!gorulen.has(id)) {
      s.li.remove();
      satirlar.delete(id);
    }
  }
  for (const [ad, liler] of Object.entries(sirali)) {
    const ul = gruplar[ad];
    if (!ul) continue;
    // Sıra aynıysa dokunma; değiştiyse yalnız yerinde olmayanları taşı
    liler.forEach((li, i) => {
      if (ul.children[i] !== li) ul.insertBefore(li, ul.children[i] || null);
    });
  }
}

export function listeSecimi(sid) {
  seciliId = sid;
  for (const [id, s] of satirlar) ozellik(s.dugme, "aria-current", id === sid ? "true" : "false");
}
