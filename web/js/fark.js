// Satır bazlı fark (diff): ortak baş/son kırpılır, kalan kısım küçükse LCS ile hizalanır.
// Çok büyükse hizalama yapılmaz; çağıran eski/yeni blokları yan yana gösterir.

const LCS_SINIR = 4_000_000; // n*m hücre (Uint32 tablo ≈ 16 MB üst sınır)

export function satirlar(metin) {
  if (metin == null) return [];
  const s = String(metin).replace(/\r\n?/g, "\n");
  const l = s.split("\n");
  if (l.length > 1 && l[l.length - 1] === "") l.pop();
  return l;
}

/**
 * eski/yeni metinden satır işlemleri üretir.
 * Dönen: { satirlar: [{ tur: "ayni"|"ekle"|"sil", metin, eskiNo, yeniNo }], buyuk: bool, eklenen, silinen }
 * buyuk = true ise satirlar boştur (yan yana gösterim).
 */
export function satirFarki(eski, yeni) {
  const a = satirlar(eski);
  const b = satirlar(yeni);
  let bas = 0;
  while (bas < a.length && bas < b.length && a[bas] === b[bas]) bas += 1;
  let son = 0;
  while (son < a.length - bas && son < b.length - bas && a[a.length - 1 - son] === b[b.length - 1 - son]) son += 1;
  const ao = a.slice(bas, a.length - son);
  const bo = b.slice(bas, b.length - son);
  const n = ao.length;
  const m = bo.length;
  if (n * m > LCS_SINIR) return { satirlar: [], buyuk: true, eklenen: b.length, silinen: a.length };

  const cikti = [];
  let eNo = 1;
  let yNo = 1;
  const ayni = (metin) => cikti.push({ tur: "ayni", metin, eskiNo: eNo++, yeniNo: yNo++ });
  const sil = (metin) => cikti.push({ tur: "sil", metin, eskiNo: eNo++, yeniNo: null });
  const ekle = (metin) => cikti.push({ tur: "ekle", metin, eskiNo: null, yeniNo: yNo++ });

  for (let i = 0; i < bas; i += 1) ayni(a[i]);
  if (n === 0) for (const x of bo) ekle(x);
  else if (m === 0) for (const x of ao) sil(x);
  else {
    // LCS uzunluk tablosu (sondan), sonra baştan yürü
    const w = m + 1;
    const t = new Uint32Array((n + 1) * w);
    for (let i = n - 1; i >= 0; i -= 1) {
      for (let j = m - 1; j >= 0; j -= 1) {
        t[i * w + j] = ao[i] === bo[j] ? t[(i + 1) * w + j + 1] + 1 : Math.max(t[(i + 1) * w + j], t[i * w + j + 1]);
      }
    }
    let i = 0;
    let j = 0;
    while (i < n && j < m) {
      if (ao[i] === bo[j]) {
        ayni(ao[i]);
        i += 1;
        j += 1;
      } else if (t[(i + 1) * w + j] >= t[i * w + j + 1]) {
        sil(ao[i]);
        i += 1;
      } else {
        ekle(bo[j]);
        j += 1;
      }
    }
    while (i < n) sil(ao[i++]);
    while (j < m) ekle(bo[j++]);
  }
  for (let i = a.length - son; i < a.length; i += 1) ayni(a[i]);
  let eklenen = 0;
  let silinen = 0;
  for (const s of cikti) {
    if (s.tur === "ekle") eklenen += 1;
    else if (s.tur === "sil") silinen += 1;
  }
  return { satirlar: cikti, buyuk: false, eklenen, silinen };
}

/**
 * Uzun "aynı" bölümleri daraltır: değişikliğin çevresinde `baglam` satır kalır.
 * Dönen öğeler satır ya da { tur: "atla", adet }.
 */
export function daralt(liste, baglam = 3) {
  const goster = new Uint8Array(liste.length);
  liste.forEach((s, i) => {
    if (s.tur === "ayni") return;
    for (let k = Math.max(0, i - baglam); k <= Math.min(liste.length - 1, i + baglam); k += 1) goster[k] = 1;
  });
  const cikti = [];
  let atla = 0;
  for (let i = 0; i < liste.length; i += 1) {
    if (goster[i]) {
      if (atla) cikti.push({ tur: "atla", adet: atla });
      atla = 0;
      cikti.push(liste[i]);
    } else atla += 1;
  }
  if (atla) cikti.push({ tur: "atla", adet: atla });
  return cikti;
}
