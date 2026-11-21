"""Tek ajan için meta + jsonl okuyucu (salt okunur, artımlı)."""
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


class AjanOkuyucu:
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
        self._tool_idleri = set()
        self._arac_adim = {}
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
                    self._ofset += len(parca)
                    self._isle(parca)
        except OSError:
            return False
        return True

    def _isle(self, parca):
        veri = self._tampon + parca
        self._tampon = b""
        if self._atla:
            i = veri.find(b"\n")
            if i < 0:
                return
            veri = veri[i + 1:]
            self._atla = False
        satirlar = veri.split(b"\n")
        kalan = satirlar.pop()
        if len(kalan) > MAKS_SATIR:
            self._atla = True
        else:
            self._tampon = kalan
        for satir in satirlar:
            satir = satir.strip()
            if not satir or len(satir) > MAKS_SATIR:
                continue
            if len(satir) > ON_ELEME_ESIGI and any(e in satir for e in _ELE):
                continue
            self._satir(satir)

    # ---- satır ayrıştırma ----
    def _satir(self, satir):
        try:
            d = json.loads(satir)
        except ValueError:
            return
        if not isinstance(d, dict):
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
            self._user(d, ts)
        else:
            self._assistant(d, ts)

    def _user(self, d, ts):
        mesaj = d.get("message")
        icerik = mesaj.get("content") if isinstance(mesaj, dict) else None
        if not self._brief_goruldu:
            self._brief_goruldu = True
            if isinstance(icerik, str):
                self._brief = icerik
            elif isinstance(icerik, list):
                self._brief = "\n".join(
                    b.get("text", "") for b in icerik
                    if isinstance(b, dict) and b.get("type") == "text")
        if isinstance(icerik, list):
            for b in icerik:
                if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("is_error"):
                    adim = self._arac_adim.get(b.get("tool_use_id"))
                    if adim is not None:
                        adim["hata"] = True

    def _assistant(self, d, ts):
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
        for b in icerik:
            if not isinstance(b, dict):
                continue
            t = b.get("type")
            if t == "text":
                metin = b.get("text")
                if isinstance(metin, str) and metin.strip():
                    metinler.append(metin)
                    self._adim_ekle({"zaman": ts, "tur": "metin", "arac": None,
                                     "ozet": _tek_satir(metin), "hata": False})
            elif t == "tool_use":
                bid = b.get("id")
                if bid in self._tool_idleri:
                    continue
                if bid:
                    self._tool_idleri.add(bid)
                ad = b.get("name") or "?"
                girdi = b.get("input")
                if ad == "SubagentHandback":
                    rapor = girdi.get("message") if isinstance(girdi, dict) else None
                    if isinstance(rapor, str):
                        self._handback = rapor
                    ilk = _tek_satir(rapor if isinstance(rapor, str) else "")
                    adim = {"zaman": ts, "tur": "sonuc", "arac": ad,
                            "ozet": (f"{ad} · {ilk}" if ilk else ad)[:OZET_MAKS], "hata": False}
                else:
                    self._arac_sayisi += 1
                    adim = {"zaman": ts, "tur": "arac", "arac": ad,
                            "ozet": adim_ozeti(ad, girdi), "hata": False}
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
            del self._adimlar[:n]
            self._arac_adim = {k: v for k, v in self._arac_adim.items() if id(v) not in silinen}
        self._adimlar.append(adim)
        self._yeni.append(adim)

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
                "toplam": g + c + o + y}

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

    def detay_dict(self, simdi=None):
        d = self.ajan_dict(simdi)
        d["brief"] = self._brief or ""
        d["sonuc"] = self.sonuc()
        d["adimlar"] = [dict(a) for a in self._adimlar]
        return d
