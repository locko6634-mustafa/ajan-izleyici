// Uygulamanın tek durum kaynağı

/** Şef (oturum özeti) seçimi için ajan kimliği yerine kullanılan özel kimlik */
export const SEF_ID = "__sef__";

export const durum = {
  /** Son gelen Oturum[] */
  oturumlar: [],
  /** Seçili oturum kimliği ya da null */
  secili: null,
  /** Kullanıcı bir sohbeti kendisi seçti mi (otomatik seçim bir kez yapılır) */
  elleSecildi: false,
  /** Seçili oturumun ajanları: id -> Ajan */
  ajanlar: new Map(),
  /** Bildirim için tüm oturumlardaki ajanların son bilinen durumu: "sid/id" -> durum */
  sonDurumlar: new Map(),
  bagli: false,
  /** Seçili oturumun şefi (sözde ajan, id "__sef__") */
  sef: null,
  /** QA bağlantıları: [{ kaynak, hedef, tur }] */
  baglantilar: [],
};

export function seciliOturum() {
  return durum.oturumlar.find((o) => o.id === durum.secili) || null;
}

export function oturumTokenToplami() {
  let t = 0;
  for (const a of durum.ajanlar.values()) t += a.token?.toplam || 0;
  return t;
}

export function calisanSayisi() {
  let n = 0;
  for (const a of durum.ajanlar.values()) if (a.durum === "calisiyor") n += 1;
  return n;
}

/** Ajan durum geçişini kaydeder; önceki durumu döndürür (ilk görülüşte undefined). */
export function durumGecisi(ajan) {
  const anahtar = `${ajan.oturum}/${ajan.id}`;
  const onceki = durum.sonDurumlar.get(anahtar);
  durum.sonDurumlar.set(anahtar, ajan.durum);
  return onceki;
}
