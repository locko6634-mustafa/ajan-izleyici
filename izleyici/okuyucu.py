"""Tek ajan için meta + jsonl okuyucu (salt okunur, artımlı)."""
import itertools
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path

MAKS_SATIR = 2 * 1024 * 1024          # bundan büyük satırlar ayrıştırılmadan atlanır
ON_ELEME_ESIGI = 16 * 1024            # bu boyutun üstünde satırlarda hızlı tür elemesi
BAYATLIK_SN = 30 * 60
OZET_MAKS = 120
SON_ADIM_SAYISI = 10
ADIM_TAVAN = 20000
CIKTI_MAKS = 200000                   # adım ayrıntısında çıktı karakter sınırı
SEF_ID = "__sef__"
SEF_CALISIYOR_SN = 2 * 60
YAZMA_ARACLARI = ("Edit", "MultiEdit", "Write", "NotebookEdit")
MODELLER = ("opus", "sonnet", "haiku", "fable")
_ELE = (b'"type":"api-request', b'"type":"attachment"')


def model_ailesi(ad):
    """Model adından aile: opus/sonnet/haiku/fable ya da None."""
    if not isinstance(ad, str):
        return None
    k = ad.lower()
    for m in MODELLER:
        if m in k:
            return m
    return None


def zaman_coz(s):
    if not isinstance(s, str):
        return None
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d


def epoch_iso(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _tek_satir(metin, maks=OZET_MAKS):
    metin = (metin or "").strip()
    ilk = metin.splitlines()[0].strip() if metin else ""
    ilk = re.sub(r"\s+", " ", ilk)
    return ilk[:maks]


def _son_parca(yol):
    if not isinstance(yol, str) or not yol:
        return ""
    return re.split(r"[\\/]", yol.rstrip("\\/"))[-1]


def adim_ozeti(ad, girdi):
    """Araç çağrısı için tek satır özet (sözleşme: Adım özeti)."""
    if not isinstance(girdi, dict):
        girdi = {}
    detay = ""
    if ad in ("Read", "Edit", "Write", "NotebookEdit"):
        detay = _son_parca(girdi.get("file_path") or girdi.get("notebook_path"))
    elif ad in ("Bash", "PowerShell"):
        detay = _tek_satir(girdi.get("description"), OZET_MAKS)
        if not detay:
            komut = girdi.get("command")
            if isinstance(komut, str):
                detay = re.sub(r"\s+", " ", komut.strip())[:80]
    elif ad in ("Grep", "Glob"):
        detay = _tek_satir(str(girdi.get("pattern") or ""), OZET_MAKS)
    elif ad in ("Agent", "Task"):
        detay = _tek_satir(girdi.get("description"), OZET_MAKS)
    ozet = f"{ad} · {detay}" if detay else str(ad)
    return ozet[:OZET_MAKS]


def _basi_kirp(sozluk, sinir):
    """Sıralı sözlükte `sinir` aşılırsa en eski %10'u (en az bir) siler."""
    if len(sozluk) > sinir:
        for k in list(itertools.islice(sozluk, max(1, sinir // 10))):
            del sozluk[k]


def adim_dosyasi(ad, girdi):
    """Araç çağrısının dokunduğu dosya: {yol, islem} ya da None (sözleşme: Adım.dosya)."""
    if not isinstance(girdi, dict):
        return None
    if ad == "Read":
        yol, islem = girdi.get("file_path"), "okuma"
    elif ad in YAZMA_ARACLARI:
        yol, islem = girdi.get("file_path") or girdi.get("notebook_path"), "yazma"
    else:
        return None
    if isinstance(yol, str) and yol:
        return {"yol": yol, "islem": islem}
    return None


def adim_farki(ad, girdi):
    """Edit/MultiEdit/Write için fark listesi (sözleşme: Fark[]); diğerleri []."""
    if not isinstance(girdi, dict):
        return []
    dosya = girdi.get("file_path")
    if ad == "Edit":
        return [{"dosya": dosya, "eski": girdi.get("old_string"), "yeni": girdi.get("new_string")}]
    if ad == "MultiEdit":
        return [{"dosya": dosya, "eski": e.get("old_string"), "yeni": e.get("new_string")}
                for e in (girdi.get("edits") or []) if isinstance(e, dict)]
    if ad == "Write":
        return [{"dosya": dosya, "eski": None, "yeni": girdi.get("content")}]
    return []


def sonuc_metni(icerik):
    """tool_result `content` -> düz metin (resim blokları `[görsel]`)."""
    if isinstance(icerik, str):
        return icerik
    if isinstance(icerik, list):
        parcalar = []
        for b in icerik:
            if isinstance(b, str):
                parcalar.append(b)
            elif isinstance(b, dict):
                if b.get("type") == "text" and isinstance(b.get("text"), str):
                    parcalar.append(b["text"])
                elif b.get("type") == "image":
                    parcalar.append("[görsel]")
        return "\n".join(parcalar)
    return None


class AjanOkuyucu:
    BRIEF_VAR = True

    def __init__(self, meta_yolu, jsonl_yolu):
        self.meta_yolu = Path(meta_yolu)
        self.jsonl_yolu = Path(jsonl_yolu)
        govde = self.jsonl_yolu.stem
        self.id = govde[len("agent-"):] if govde.startswith("agent-") else govde
        self.oturum = self.jsonl_yolu.parent.parent.name
        self._meta = {}
        self._meta_imza = None
        self._meta_mtime = None
        self._ofset = 0
        self._tampon = b""
        self._atla = False
        self._jsonl_mtime = None
        self._sifirla()

    def _sifirla(self):
        self._ofset = 0
        self._tampon = b""
        self._atla = False
        self.baslangic_str = None
        self.son_str = None
        self._brief = None
        self._brief_goruldu = False
        self._usage = {}
        self._toplam = [0, 0, 0, 0]
        self._model_tam = None
        self._model_aile = None
        self._son_hata = False
        self._arac_sayisi = 0
        self._tool_idleri = {}  # sıralı: yalnız son kimlikler tekilleştirme için tutulur
        self._adim_toplam = 0   # şimdiye kadar eklenen adım sayısı (kırpılanlar dahil)
        self._arac_adim = {}
        self._adim_konum = {}   # adım kimliği -> (tool_use satır ofseti, tool_result satır ofseti | None)
        self._dosyalar = {}     # dosya yolu -> [okundu, yazıldı]
        self._yazma_sayisi = 0
        self._yazma_zamanlari = []  # yazma adımlarının zaman damgaları (ISO)
        self._adimlar = []
        self._yeni = []
        self._son_metin = None
        self._handback = None

    # ---- dosya okuma ----
    def guncelle(self):
        """Dosyaları kaldığı yerden okur; bir şey değiştiyse True döner."""
        degisti = self._meta_oku()
        if self._jsonl_oku():
            degisti = True
        return degisti

    def _meta_oku(self):
        try:
            st = self.meta_yolu.stat()
        except OSError:
            return False
        imza = (st.st_mtime_ns, st.st_size)
        if imza == self._meta_imza:
            return False
        try:
            with open(self.meta_yolu, "rb") as f:
                veri = json.loads(f.read().decode("utf-8", "replace"))
        except (OSError, ValueError):
            return False  # yazım sürüyor olabilir; imza güncellenmez, tekrar denenir
        if not isinstance(veri, dict):
            return False
        self._meta = veri
        self._meta_imza = imza
        self._meta_mtime = st.st_mtime
        return True

    def _jsonl_oku(self):
        try:
            st = os.stat(self.jsonl_yolu)
        except OSError:
            return False
        self._jsonl_mtime = st.st_mtime
        if st.st_size < self._ofset:  # kesilmiş/yeniden yazılmış dosya
            self._sifirla()
        if st.st_size == self._ofset:
            return False
        try:
            with open(self.jsonl_yolu, "rb") as f:
                f.seek(self._ofset)
                while True:
                    parca = f.read(1 << 20)
                    if not parca:
                        break
                    bas = self._ofset
                    self._ofset += len(parca)
                    self._isle(parca, bas)
        except OSError:
            return False
        return True

    def _yabanci(self, d):
        """Bu okuyucuya ait olmayan satır mı (şefte alt ajan satırları)."""
        return False

    def _ele_mi(self, satir):
        """Ayrıştırmadan atlanacak satır mı (büyük api-request/attachment satırları)."""
        return len(satir) > ON_ELEME_ESIGI and any(e in satir for e in _ELE)

    def _isle(self, parca, parca_ofset=0):
        veri = self._tampon + parca
        bas = parca_ofset - len(self._tampon)  # `veri`nin dosyadaki başlangıç ofseti
        self._tampon = b""
        if self._atla:
            i = veri.find(b"\n")
            if i < 0:
                return
            veri = veri[i + 1:]
            bas += i + 1
            self._atla = False
        satirlar = veri.split(b"\n")
        kalan = satirlar.pop()
        if len(kalan) > MAKS_SATIR:
            self._atla = True
        else:
            self._tampon = kalan
        for ham in satirlar:
            ofset = bas
            bas += len(ham) + 1
            satir = ham.strip()
            if not satir or len(satir) > MAKS_SATIR:
                continue
            if self._ele_mi(satir):
                continue
            self._satir(satir, ofset)

    # ---- satır ayrıştırma ----
    def _satir(self, satir, ofset=0):
        try:
            d = json.loads(satir)
        except ValueError:
            return
        if not isinstance(d, dict) or self._yabanci(d):
            return
        tip = d.get("type")
        if tip not in ("user", "assistant"):
            return
        ts = d.get("timestamp")
        if isinstance(ts, str):
            if self.baslangic_str is None:
                self.baslangic_str = ts
            self.son_str = ts
        else:
            ts = ""
        if tip == "user":
            self._user(d, ts, ofset)
        else:
            self._assistant(d, ts, ofset)

    def _user(self, d, ts, ofset=0):
        mesaj = d.get("message")
        icerik = mesaj.get("content") if isinstance(mesaj, dict) else None
        if self.BRIEF_VAR and not self._brief_goruldu:
            self._brief_goruldu = True
            if isinstance(icerik, str):
                self._brief = icerik
            elif isinstance(icerik, list):
                self._brief = "\n".join(
                    b.get("text", "") for b in icerik
                    if isinstance(b, dict) and b.get("type") == "text")
        if isinstance(icerik, list):
            for b in icerik:
                if not (isinstance(b, dict) and b.get("type") == "tool_result"):
                    continue
                tid = b.get("tool_use_id")
                konum = self._adim_konum.get(tid)
                if konum is not None:
                    self._adim_konum[tid] = (konum[0], ofset)
                if b.get("is_error"):
                    adim = self._arac_adim.get(tid)
                    if adim is not None:
                        adim["hata"] = True

    def _assistant(self, d, ts, ofset=0):
        mesaj = d.get("message")
        if not isinstance(mesaj, dict):
            return
        model = mesaj.get("model")
        if isinstance(model, str) and model and not model.startswith("<"):
            self._model_tam = model
            aile = model_ailesi(model)
            if aile:
                self._model_aile = aile
        self._kullanim(mesaj.get("id") or d.get("uuid"), mesaj.get("usage"))
        self._son_hata = bool(d.get("isApiErrorMessage") or d.get("error"))
        icerik = mesaj.get("content")
        if isinstance(icerik, str):
            icerik = [{"type": "text", "text": icerik}]
        if not isinstance(icerik, list):
            return
        metinler = []
        uid = d.get("uuid") or f"o{ofset}"
        for sira, b in enumerate(icerik):
            if not isinstance(b, dict):
                continue
            t = b.get("type")
            if t == "text":
                metin = b.get("text")
                if isinstance(metin, str) and metin.strip():
                    metinler.append(metin)
                    aid = f"{uid}:{sira}"
                    self._adim_konum[aid] = (ofset, None)
                    self._adim_ekle({"id": aid, "zaman": ts, "tur": "metin", "arac": None,
                                     "ozet": _tek_satir(metin), "hata": False, "dosya": None})
            elif t == "tool_use":
                bid = b.get("id")
                if bid in self._tool_idleri:
                    continue
                if bid:
                    self._tool_idleri[bid] = 1
                ad = b.get("name") or "?"
                girdi = b.get("input")
                aid = bid or f"{uid}:{sira}"
                self._adim_konum[aid] = (ofset, None)
                if ad == "SubagentHandback":
                    rapor = girdi.get("message") if isinstance(girdi, dict) else None
                    if isinstance(rapor, str):
                        self._handback = rapor
                    ilk = _tek_satir(rapor if isinstance(rapor, str) else "")
                    adim = {"id": aid, "zaman": ts, "tur": "sonuc", "arac": ad,
                            "ozet": (f"{ad} · {ilk}" if ilk else ad)[:OZET_MAKS], "hata": False,
                            "dosya": None}
                else:
                    self._arac_sayisi += 1
                    dosya = adim_dosyasi(ad, girdi)
                    if dosya:
                        islemler = self._dosyalar.setdefault(dosya["yol"], [False, False])
                        if dosya["islem"] == "yazma":
                            islemler[1] = True
                            self._yazma_sayisi += 1
                            self._yazma_zamanlari.append(ts)
                        else:
                            islemler[0] = True
                    adim = {"id": aid, "zaman": ts, "tur": "arac", "arac": ad,
                            "ozet": adim_ozeti(ad, girdi), "hata": False, "dosya": dosya}
                self._adim_ekle(adim)
                if bid:
                    self._arac_adim[bid] = adim
        if metinler:
            self._son_metin = "\n".join(metinler)

    def _kullanim(self, mid, usage):
        if not mid or not isinstance(usage, dict):
            return

        def say(k):
            v = usage.get(k)
            return v if isinstance(v, int) and v > 0 else 0

        yeni = [say("input_tokens"), say("output_tokens"),
                say("cache_read_input_tokens"), say("cache_creation_input_tokens")]
        eski = self._usage.get(mid)
        if eski is not None:
            yeni = [max(a, b) for a, b in zip(eski, yeni)]  # mesaj başına bir kez
        else:
            eski = [0, 0, 0, 0]
        self._usage[mid] = yeni
        for i in range(4):
            self._toplam[i] += yeni[i] - eski[i]

    def _adim_ekle(self, adim):
        if len(self._adimlar) >= ADIM_TAVAN:
            n = max(1, ADIM_TAVAN // 10)
            silinen = {id(a) for a in self._adimlar[:n]}
            for a in self._adimlar[:n]:
                self._adim_konum.pop(a.get("id"), None)
            del self._adimlar[:n]
            self._arac_adim = {k: v for k, v in self._arac_adim.items() if id(v) not in silinen}
        self._adimlar.append(adim)
        self._yeni.append(adim)
        self._adim_toplam += 1
        sinir = 2 * ADIM_TAVAN
        if len(self._yazma_zamanlari) > ADIM_TAVAN:
            del self._yazma_zamanlari[:len(self._yazma_zamanlari) - ADIM_TAVAN]
        _basi_kirp(self._tool_idleri, sinir)
        _basi_kirp(self._usage, sinir)  # toplam (`_toplam`) korunur; yalnız eski kimlikler unutulur

    # ---- dışa açılan durum ----
    def yeni_adimlar(self):
        """Son çağrıdan beri eklenen adımlar."""
        y, self._yeni = self._yeni, []
        return [dict(a) for a in y]

    @property
    def meta(self):
        return self._meta

    def _etkinlik_epoch(self):
        for t in (self._jsonl_mtime, self._meta_mtime):
            if t is not None:
                return t
        return None

    def durum(self, simdi=None):
        simdi = time.time() if simdi is None else simdi
        m = self._meta
        if m.get("stoppedByUser"):
            return "durduruldu"
        if m.get("finished"):
            return "bitti"
        if self._son_hata:
            return "hata"
        t = self._etkinlik_epoch()
        if t is not None and simdi - t > BAYATLIK_SN:
            return "durduruldu"
        return "calisiyor"

    def _model(self):
        aile = self._model_aile or model_ailesi(self._meta.get("model")) or "diger"
        return aile, self._model_tam

    def baslangic(self):
        if self.baslangic_str:
            return self.baslangic_str
        t = self._meta_mtime or self._jsonl_mtime
        return epoch_iso(t) if t else epoch_iso(time.time())

    def son_etkinlik(self):
        """ISO string: son satır zamanı, yoksa dosya zamanı."""
        if self.son_str:
            return self.son_str
        t = self._etkinlik_epoch()
        return epoch_iso(t) if t else self.baslangic()

    def token(self):
        g, c, o, y = self._toplam
        return {"girdi": g, "cikti": c, "onbellekOkuma": o, "onbellekYazma": y,
                "toplam": g + c + y}  # önbellekten okunan hariç (kota algısını şişirir)

    def sonuc(self):
        if self._handback is not None:
            return self._handback
        if self.durum() == "calisiyor":
            return None
        return self._son_metin

    def ajan_dict(self, simdi=None):
        simdi = time.time() if simdi is None else simdi
        durum = self.durum(simdi)
        bas = self.baslangic()
        bas_dt = zaman_coz(bas)
        if durum == "calisiyor":
            bitis = None
            sure = simdi - bas_dt.timestamp() if bas_dt else 0
        else:
            bitis = self.son_etkinlik()
            bit_dt = zaman_coz(bitis)
            sure = (bit_dt - bas_dt).total_seconds() if bas_dt and bit_dt else 0
        aile, tam = self._model()
        return {
            "id": self.id,
            "oturum": self.oturum,
            "tur": self._meta.get("agentType") or "diger",
            "aciklama": self._meta.get("description") or "",
            "model": aile,
            "modelTam": tam,
            "durum": durum,
            "baslangic": bas,
            "bitis": bitis,
            "sureMs": max(0, int(sure * 1000)),
            "token": self.token(),
            "aracSayisi": self._arac_sayisi,
            "sonAdimlar": [dict(a) for a in self._adimlar[-SON_ADIM_SAYISI:]],
            "toolUseId": self._meta.get("toolUseId"),
            "worktreeDali": self._meta.get("worktreeBranch") or None,
        }

    def detay_dict(self, simdi=None, son=None):
        """`son`: verilirse adımların yalnız sondan `son` tanesi (varsayılan tümü)."""
        d = self.ajan_dict(simdi)
        d["brief"] = self._brief or ""
        d["sonuc"] = self.sonuc()
        adimlar = self._adimlar
        if isinstance(son, int) and son >= 0:
            adimlar = adimlar[len(adimlar) - son:] if son else []
        d["adimlar"] = [dict(a) for a in adimlar]
        return d

    # ---- sürüm 2: kaynak satırlarından ayrıntı, dosya ve kayıt verisi ----
    def yazma_zamanlari(self):
        """Ajanın yazma adımlarının zaman damgaları (devam ettirilen ajanda sonradan eklenenler dahil)."""
        return list(self._yazma_zamanlari)

    def yazma_var(self):
        """Ajan en az bir yazma adımı attı mı (Edit/MultiEdit/Write/NotebookEdit)."""
        return self._yazma_sayisi > 0

    def dosya_islemleri(self):
        """{yol: (okundu, yazildi)} — ajanın dokunduğu dosyalar."""
        return {y: (o, w) for y, (o, w) in self._dosyalar.items()}

    def kayit_olaylari(self):
        """Tekrar oynatma için adım özetleri: [{zaman, ajan, tur, arac, ozet, hata}]."""
        return [{"id": a["id"], "zaman": a["zaman"], "ajan": self.id, "tur": a["tur"], "arac": a["arac"],
                 "ozet": a["ozet"], "hata": a["hata"]} for a in self._adimlar]

    def _satir_oku(self, ofset):
        """Verilen bayt ofsetindeki tek jsonl satırını ayrıştırır (yoksa None)."""
        if ofset is None:
            return None
        try:
            with open(self.jsonl_yolu, "rb") as f:
                f.seek(ofset)
                ham = f.readline(MAKS_SATIR + 2)
            d = json.loads(ham)
        except (OSError, ValueError):
            return None
        return d if isinstance(d, dict) else None

    def adim_detay(self, adim_id):
        """Adımın tam ayrıntısı; kaynak satırlar istek anında diskten okunur. Yoksa None."""
        konum = self._adim_konum.get(adim_id)
        adim = next((a for a in reversed(self._adimlar) if a.get("id") == adim_id), None)
        if konum is None or adim is None:
            return None
        satir = self._satir_oku(konum[0])
        if satir is None:
            return None
        mesaj = satir.get("message")
        icerik = mesaj.get("content") if isinstance(mesaj, dict) else None
        if isinstance(icerik, str):
            icerik = [{"type": "text", "text": icerik}]
        blok = None
        if isinstance(icerik, list):
            if adim["tur"] == "metin":
                sira = adim_id.rsplit(":", 1)[-1]
                if sira.isdigit() and int(sira) < len(icerik) and isinstance(icerik[int(sira)], dict):
                    blok = icerik[int(sira)]
            else:
                blok = next((b for b in icerik if isinstance(b, dict)
                             and b.get("type") == "tool_use" and b.get("id") == adim_id), None)
        if blok is None:
            return None
        girdi, cikti, hata = None, None, bool(adim["hata"])
        if adim["tur"] == "metin":
            cikti = blok.get("text") if isinstance(blok.get("text"), str) else None
        else:
            girdi = blok.get("input") if isinstance(blok.get("input"), dict) else None
            sonuc = self._satir_oku(konum[1])
            if sonuc is not None:
                m = sonuc.get("message")
                govde = m.get("content") if isinstance(m, dict) else None
                for b in govde if isinstance(govde, list) else []:
                    if (isinstance(b, dict) and b.get("type") == "tool_result"
                            and b.get("tool_use_id") == adim_id):
                        cikti = sonuc_metni(b.get("content"))
                        hata = hata or bool(b.get("is_error"))
                        break
        kesildi = isinstance(cikti, str) and len(cikti) > CIKTI_MAKS
        if kesildi:
            cikti = cikti[:CIKTI_MAKS]
        return {"id": adim_id, "arac": adim["arac"], "zaman": adim["zaman"], "girdi": girdi,
                "cikti": cikti, "ciktiKesildi": kesildi, "hata": hata,
                "fark": adim_farki(adim["arac"], girdi)}


class SefOkuyucu(AjanOkuyucu):
    """Ana konuşma (`<sid>.jsonl`) için okuyucu: yalnız `isSidechain` true olmayan satırlar şefindir."""
    BRIEF_VAR = False
    _SIDECHAIN = b'"isSidechain":true'

    def __init__(self, jsonl_yolu):
        super().__init__(jsonl_yolu, jsonl_yolu)
        self.id = SEF_ID
        self.oturum = Path(jsonl_yolu).stem
        self._meta = {"agentType": "sef", "description": "Şef"}

    def _meta_oku(self):
        return False  # meta dosyası yok

    def _ele_mi(self, satir):
        return self._SIDECHAIN in satir or super()._ele_mi(satir)

    def _yabanci(self, d):
        return d.get("isSidechain") is True

    def durum(self, simdi=None):
        simdi = time.time() if simdi is None else simdi
        t = self._jsonl_mtime
        return "calisiyor" if t is not None and simdi - t <= SEF_CALISIYOR_SN else "bitti"
