// Sahne seçici: WebGL açılabiliyorsa 3B güneş sistemi (three.js), yoksa Canvas 2D yedek sahne.
// İki sahne aynı API'yi sunar. Seçici son durumu (ajanlar, seçim, bağlantılar, vurgu) tutar:
// sahne geç yüklenirse ya da WebGL bağlamı kaybolup geri gelmezse yeni sahneye aynen uygulanır.
// Test anahtarı: adres satırında ?webgl=0 → doğrudan 2B sahne.

let impl = null;
let tuvalEl = null;
let secimCb = null;
const son = { ajanlar: new Map(), secim: null, baglantilar: [], vurgu: null };

function webglVar() {
  if (new URLSearchParams(location.search).get("webgl") === "0") return false;
  try {
    const c = document.createElement("canvas");
    const gl = c.getContext("webgl2") || c.getContext("webgl");
    if (!gl) return false;
    gl.getExtension("WEBGL_lose_context")?.loseContext();
    return true;
  } catch {
    return false;
  }
}

function durumuUygula() {
  impl.sahneAjanlar([...son.ajanlar.values()]);
  impl.sahneBaglantilar(son.baglantilar);
  impl.sahneSecimi(son.secim);
  impl.sahneVurgu(son.vurgu);
}

/** WebGL bağlamı alınmış tuvale 2B bağlam açılamaz: aynı öznitelikli temiz bir kopya koyar. */
function temizTuval() {
  const yeni = tuvalEl.cloneNode(false);
  yeni.classList.remove("gs-tuval", "gs-in");
  delete yeni.dataset.uzerinde;
  tuvalEl.replaceWith(yeni);
  tuvalEl = yeni;
}

async function ikiBoyutaGec() {
  const m = await import("./sahne2d.js");
  m.sahneKur(tuvalEl, secimCb);
  impl = m;
  tuvalEl.dataset.sahne = "2b";
  durumuUygula();
}

/** 3B sahnenin WebGL bağlamı kaybolup geri gelmedi: bırak, 2B'ye geç. */
async function baglamKayboldu() {
  console.warn("WebGL bağlamı geri gelmedi, 2B sahneye geçiliyor.");
  impl?.sahneBirak?.();
  impl = null;
  temizTuval();
  await ikiBoyutaGec();
}

/** Sahneyi kurar; hangi sahnenin seçildiğini ("3b" | "2b") döndürür. */
export async function sahneKur(tuval, onSec) {
  tuvalEl = tuval;
  secimCb = onSec;
  if (webglVar()) {
    try {
      const m = await import("./sahne3d/sahne3d.js");
      m.sahneKur(tuvalEl, onSec, { onKayip: baglamKayboldu });
      impl = m;
      tuvalEl.dataset.sahne = "3b";
      durumuUygula();
      return "3b";
    } catch (e) {
      // 3B kurulum kendi dinleyicilerini ve kaynaklarını bırakıp hatayı iletir
      console.warn("3B sahne açılamadı, 2B sahneye geçiliyor:", e);
      impl = null;
      temizTuval();
    }
  }
  await ikiBoyutaGec();
  return "2b";
}

export function sahneAjanlar(ajanlar) {
  son.ajanlar = new Map(ajanlar.map((a) => [a.id, a]));
  impl?.sahneAjanlar(ajanlar);
}

export function sahneAjan(ajan) {
  son.ajanlar.set(ajan.id, ajan);
  impl?.sahneAjan(ajan);
}

export function sahneAtim(ajanId) {
  impl?.sahneAtim(ajanId);
}

export function sahneSecimi(id) {
  son.secim = id;
  impl?.sahneSecimi(id);
}

export function sahneBaglantilar(liste) {
  son.baglantilar = Array.isArray(liste) ? liste : [];
  impl?.sahneBaglantilar(son.baglantilar);
}

export function sahneVurgu(idler) {
  son.vurgu = idler;
  impl?.sahneVurgu(idler);
}

export function sahneOlcum() {
  return impl ? impl.sahneOlcum() : null;
}
