"""Ajanlar arası bağlantı sezgisi (QA -> yazar, düzeltme -> QA); saf fonksiyonlar."""
import re

from .okuyucu import zaman_coz

_QA = re.compile(r"\bqa\b|denetim|denetle|incele|review|kontrol")
_DUZELTME = re.compile(r"duzelt|\bfix|\bonar")
_ASCII = str.maketrans({"ı": "i", "İ": "i", "I": "i", "ü": "u", "Ü": "u", "ö": "o", "Ö": "o",
                        "ş": "s", "Ş": "s", "ç": "c", "Ç": "c", "ğ": "g", "Ğ": "g"})


def katla(metin):
    """Türkçe büyük/küçük harf ve aksan farkını yok eder (İ/I/ı -> i, ü -> u ...), küçük harfe çevirir."""
    return (metin or "").translate(_ASCII).lower()


def ajan_rolu(aciklama):
    """'duzeltme' | 'qa' | None; yalnız ajan açıklamasına (meta.description) bakılır.
    Her iki desen de eşleşirse düzeltme ajanı sayılır ("QA düzeltmeleri")."""
    metin = katla(aciklama)
    if _DUZELTME.search(metin):
        return "duzeltme"
    if _QA.search(metin):
        return "qa"
    return None


def baglantilari_bul(ajanlar, yazma_zamanlari):
    """Ajan sözlüklerinden bağlantıları üretir: [{kaynak, hedef, tur}].

    ajanlar: Ajan sözlükleri (id, aciklama, baslangic); şef verilmez.
    yazma_zamanlari: {ajan_id: [yazma adımlarının ISO zaman damgaları]}.

    Devam ettirilen (SendMessage) ajan aynı kimlikle yeniden çalıştığı için `bitis` güvenilir değildir;
    kurallar yalnız başlangıç ve yazma adımı zamanlarına dayanır.
    - QA ajanı: QA olmayan ve QA'nın başlangıcından önce zaman damgalı yazma adımı olan ajanlara
      `denetim` (QA -> yazar). Önceki QA ajanı varsa, yazma adımı onun başlangıcından sonra olmalıdır.
    - Düzeltme ajanı: kendi başlangıcından önce başlamış en son QA ajanına `duzeltme` (düzeltme -> QA).
    """
    kayit = []
    for a in ajanlar:
        bas = zaman_coz(a.get("baslangic"))
        if bas is None:
            continue
        yazmalar = [t for t in (zaman_coz(z) for z in (yazma_zamanlari.get(a["id"]) or [])) if t]
        rol = ajan_rolu(a.get("aciklama"))
        kayit.append({"id": a["id"], "bas": bas, "yazmalar": yazmalar, "rol": rol})
    kayit.sort(key=lambda k: (k["bas"], k["id"]))
    baglantilar = []
    onceki_qa = None  # başlangıç sırasına göre son QA ajanı
    for k in kayit:
        if k["rol"] == "qa":
            alt = onceki_qa["bas"] if onceki_qa is not None else None
            for b in kayit:
                if b is k or b["rol"] == "qa":
                    continue
                if any(t < k["bas"] and (alt is None or t > alt) for t in b["yazmalar"]):
                    baglantilar.append({"kaynak": k["id"], "hedef": b["id"], "tur": "denetim"})
            onceki_qa = k
        elif k["rol"] == "duzeltme":
            adaylar = [q for q in kayit if q["rol"] == "qa" and q["bas"] < k["bas"]]
            if adaylar:
                baglantilar.append({"kaynak": k["id"], "hedef": adaylar[-1]["id"], "tur": "duzeltme"})
    return baglantilar
