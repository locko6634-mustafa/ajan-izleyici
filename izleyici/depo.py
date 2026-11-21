"""Tüm oturumların durumu: tarama, artımlı okuma ve olay üretimi."""
import json
import os
import threading
import time
from pathlib import Path

from .baglanti import baglantilari_bul
from .okuyucu import SEF_ID, AjanOkuyucu, SefOkuyucu, epoch_iso, zaman_coz

TAM_TARAMA_SN = 30
SICAK_SN = 15 * 60
PENCERE_SN = 24 * 3600
BOSALT_SN = 3600  # bitmiş ve bu kadar süredir değişmemiş ajanın okuyucusu bellekten atılır
KAYIT_OLAY_TAVAN = 5000


def proje_adi(slug):
    """`C--Users-Mustafa-Desktop-Vault` -> `Vault` (son `-Desktop-` sonrası; yoksa son parça)."""
    if not slug:
        return ""
    i = slug.rfind("-Desktop-")
    if i >= 0 and slug[i + 9:]:
        return slug[i + 9:]
    parca = slug.rstrip("-").rsplit("-", 1)[-1]
    return parca or slug


def _mtime(yol):
    try:
        return os.stat(yol).st_mtime
    except OSError:
        return None


class _Kayit:
    """Bir ajanın okuyucusu ve son yayınlanan hali."""
    __slots__ = ("meta", "jsonl", "okuyucu", "imza", "son", "son_etk", "mtime", "sef", "bilinen")

    def __init__(self, meta, jsonl, sef=False):
        self.meta = meta
        self.jsonl = jsonl
        self.sef = sef
        self.bilinen = None  # boşaltılan şef okuyucusunun o ana dek saydığı adım sayısı
        # şef (ana jsonl) okuyucusu tembel kurulur: soğuk oturumlarda büyük dosya okunmaz
        self.okuyucu = None if sef else AjanOkuyucu(meta, jsonl)
        self.son_etk = None
        self.mtime = 0.0
        self.imza = None
        self.son = None

    def kur(self):
        return SefOkuyucu(self.jsonl) if self.sef else AjanOkuyucu(self.meta, self.jsonl)


class _Oturum:
    def __init__(self, sid, dizin, slug):
        self.sid = sid
        self.dizin = Path(dizin)
        self.slug = slug
        self.proje = proje_adi(slug)
        self.ajanlar = {}
        self.sef = _Kayit(None, self.dizin.parent / f"{sid}.jsonl", sef=True)
        self.baslik = None
        self.baslik_imza = "?"
        self.dizin_mtime = None
        self.son_mtime = 0.0
        self.isaretli = False


def _sirasiz(d):
    return {k: v for k, v in d.items() if k != "sureMs"}


class Depo:
    def __init__(self, projeler_koku, isaret_dosyasi, simdi=time.time):
        self.kok = Path(projeler_koku)
        self.isaret_dosyasi = Path(isaret_dosyasi)
        self._simdi = simdi
        self._kilit = threading.RLock()
        self._oturumlar = {}
        self._isaret = {}
        self._isaret_imza = "?"
        self._son_tam = 0.0
        self._ilk = True
        self._liste = []
        self._yok = set()

    # ---- işaretler ----
    def _isaretleri_oku(self):
        try:
            st = os.stat(self.isaret_dosyasi)
            imza = (st.st_mtime_ns, st.st_size)
        except OSError:
            imza = None
        if imza == self._isaret_imza:
            return
        self._isaret_imza = imza
        yeni = {}
        if imza is not None:
            try:
                with open(self.isaret_dosyasi, "rb") as f:
                    ham = f.read().decode("utf-8", "replace")
            except OSError:
                ham = ""
            for satir in ham.splitlines():
                try:
                    k = json.loads(satir)
                except ValueError:
                    continue
                if isinstance(k, dict) and isinstance(k.get("session_id"), str) and k["session_id"]:
                    yeni.setdefault(k["session_id"], k)
        self._isaret = yeni
        self._yok.clear()

    def _isaretli_coz(self):
        """İşaretli ama henüz izlenmeyen oturumları transcript_path ipucuyla bul (ucuz)."""
        for sid, k in self._isaret.items():
            if sid in self._oturumlar or sid in self._yok:
                continue
            tp = k.get("transcript_path")
            if not isinstance(tp, str) or not tp:
                continue
            dizin = Path(tp).with_suffix("")
            if dizin.name == sid and dizin.is_dir():
                self._ekle(sid, dizin, dizin.parent.name)
            else:
                self._yok.add(sid)

    def _ekle(self, sid, dizin, slug):
        o = _Oturum(sid, dizin, slug)
        self._oturumlar[sid] = o
        return o

    # ---- tarama ----
    def tara(self, tam=False):
        with self._kilit:
            simdi = self._simdi()
            tam = tam or self._ilk or simdi - self._son_tam >= TAM_TARAMA_SN
            self._isaretleri_oku()
            yeniler = set()
            if tam:
                yeniler = self._tam_tarama(simdi)
                self._son_tam = simdi
            else:
                onceki = set(self._oturumlar)
                self._isaretli_coz()
                yeniler = set(self._oturumlar) - onceki
            olaylar = []
            for o in list(self._oturumlar.values()):
                o.isaretli = o.sid in self._isaret
                if tam or o.sid in yeniler or self._taranmali(o, simdi):
                    bastir = self._ilk or o.sid in yeniler
                    olaylar += self._oturum_tara(o, simdi, bastir)
            if tam:
                self._bosalt(simdi)
            liste = self._liste_olustur(simdi)
            ilk = self._ilk
            self._ilk = False
            if liste != self._liste or ilk:
                self._liste = liste
                olaylar.insert(0, ("oturumlar", liste))
            return olaylar

    def _taranmali(self, o, simdi):
        if simdi - o.son_mtime < SICAK_SN:
            return True
        for k in o.ajanlar.values():
            if k.son and k.son["durum"] == "calisiyor":
                return True
        # yeni ajan dosyası eklendiyse klasör mtime'ı değişir
        return _mtime(o.dizin / "subagents") != o.dizin_mtime

    def _tam_tarama(self, simdi):
        """Adayları bul; pencere dışına düşenleri at. Yeni izlenen oturum kimliklerini döndürür."""
        adaylar = {}
        try:
            projeler = [p for p in os.scandir(self.kok) if p.is_dir()]
        except OSError:
            projeler = []
        for p in projeler:
            try:
                oturumlar = [s for s in os.scandir(p.path) if s.is_dir()]
            except OSError:
                continue
            for s in oturumlar:
                sub = os.path.join(s.path, "subagents")
                isaretli = s.name in self._isaret
                if not os.path.isdir(sub):
                    if isaretli:
                        adaylar[s.name] = (s.path, p.name)
                    continue
                if isaretli or self._etkinlik(sub) > simdi - PENCERE_SN:
                    adaylar[s.name] = (s.path, p.name)
        for sid in list(self._oturumlar):
            if sid not in adaylar:
                del self._oturumlar[sid]
        yeniler = set()
        for sid, (yol, slug) in adaylar.items():
            if sid not in self._oturumlar:
                self._ekle(sid, yol, slug)
                yeniler.add(sid)
        return yeniler

    @staticmethod
    def _etkinlik(sub):
        en = _mtime(sub) or 0.0
        try:
            with os.scandir(sub) as it:
                for e in it:
                    if e.name.endswith(".jsonl"):
                        try:
                            en = max(en, e.stat().st_mtime)
                        except OSError:
                            pass
        except OSError:
            pass
        return en

    def _baslik_guncelle(self, o):
        yol = o.dizin / "custom-title.json"
        try:
            st = os.stat(yol)
            imza = (st.st_mtime_ns, st.st_size)
        except OSError:
            imza = None
        if imza == o.baslik_imza:
            return
        o.baslik_imza = imza
        baslik = None
        if imza is not None:
            try:
                with open(yol, "rb") as f:
                    d = json.loads(f.read().decode("utf-8", "replace"))
                t = d.get("customTitle") if isinstance(d, dict) else None
                if isinstance(t, str) and t.strip():
                    baslik = t.strip()
            except (OSError, ValueError):
                baslik = None
        o.baslik = baslik

    def _oturum_tara(self, o, simdi, bastir):
        olaylar = []
        self._baslik_guncelle(o)
        sub = o.dizin / "subagents"
        o.dizin_mtime = _mtime(sub)
        try:
            adlar = os.listdir(sub)
        except OSError:
            adlar = []
        idler = set()
        for ad in adlar:
            if ad.startswith("agent-") and (ad.endswith(".jsonl") or ad.endswith(".meta.json")):
                idler.add(ad[len("agent-"):].split(".", 1)[0])
        en = o.dizin_mtime or 0.0
        for aid in sorted(idler):
            meta = sub / f"agent-{aid}.meta.json"
            jsonl = sub / f"agent-{aid}.jsonl"
            imza = []
            mt = 0.0
            for yol in (meta, jsonl):
                try:
                    st = os.stat(yol)
                    imza += [st.st_mtime_ns, st.st_size]
                    mt = max(mt, st.st_mtime)
                    if yol is jsonl:
                        en = max(en, st.st_mtime)
                except OSError:
                    imza += [None, None]
            imza = tuple(imza)
            k = o.ajanlar.get(aid)
            yeni = k is None
            if yeni:
                k = o.ajanlar[aid] = _Kayit(meta, jsonl)
            degisti = yeni
            if imza != k.imza:
                yuklu_degildi = k.okuyucu is None
                self._yukle(k)
                k.imza = imza
                k.mtime = mt
                degisti = True
                if yuklu_degildi:
                    k.okuyucu.yeni_adimlar()  # eski adımlar yeniden yayınlanmasın
            calisiyordu = k.son is not None and k.son["durum"] == "calisiyor"
            if k.okuyucu is not None and (degisti or calisiyordu):
                d = k.okuyucu.ajan_dict(simdi)
                if k.son is None or _sirasiz(d) != _sirasiz(k.son):
                    if not bastir:
                        olaylar.append(("ajan", d))
                k.son = d
                k.son_etk = k.okuyucu.son_etkinlik()
            adimlar = k.okuyucu.yeni_adimlar() if k.okuyucu is not None else []
            if not bastir:
                for a in adimlar:
                    olaylar.append(("adim", {"oturum": o.sid, "ajan": aid, "adim": a}))
        en = max(en, self._sef_tara(o, simdi, bastir, olaylar))
        o.son_mtime = max(en, o.son_mtime) if idler else (en or o.son_mtime)
        return olaylar

    def _sef_tara(self, o, simdi, bastir, olaylar):
        """Ana jsonl'i (şef) artımlı okur; ajan/adim olaylarını `olaylar`a ekler. Dosya mtime'ını döndürür."""
        k = o.sef
        try:
            st = os.stat(k.jsonl)
        except OSError:
            return 0.0
        imza = (st.st_mtime_ns, st.st_size)
        if k.okuyucu is None:
            if simdi - st.st_mtime >= SICAK_SN:
                return st.st_mtime
            self._sef_yukle(o, simdi)
        degisti = imza != k.imza
        if degisti:
            k.okuyucu.guncelle()
            k.imza = imza
            k.mtime = st.st_mtime
        calisiyordu = k.son is not None and k.son["durum"] == "calisiyor"
        if degisti or calisiyordu or k.son is None:
            d = k.okuyucu.ajan_dict(simdi)
            if k.son is None or _sirasiz(d) != _sirasiz(k.son):
                if not bastir:
                    olaylar.append(("ajan", d))
            k.son = d
            k.son_etk = k.okuyucu.son_etkinlik()
        for a in k.okuyucu.yeni_adimlar():
            if not bastir:
                olaylar.append(("adim", {"oturum": o.sid, "ajan": SEF_ID, "adim": a}))
        return st.st_mtime

    def _sef_yukle(self, o, simdi):
        """Şef okuyucusunu kurar ve okur. İlk kurulumda eski adımlar yayınlanmaz; boşaltılmış okuyucu
        yeniden kurulursa, boşaltma anındaki adım sayısından sonrakiler `adim` olarak ve şefin güncel
        `ajan` olayı bir sonraki taramada yayınlanır."""
        k = o.sef
        if k.okuyucu is None:
            try:  # imza OKUMADAN ÖNCE alınır: okuma sırasında eklenenler sonraki taramada yakalanır
                st = os.stat(k.jsonl)
                k.imza, k.mtime = (st.st_mtime_ns, st.st_size), st.st_mtime
            except OSError:
                k.imza, k.mtime = None, 0.0
            k.okuyucu = k.kur()
            k.okuyucu.guncelle()
            yeni = k.okuyucu.yeni_adimlar()
            if k.bilinen is None:
                k.son = k.okuyucu.ajan_dict(simdi)
                k.son_etk = k.okuyucu.son_etkinlik()
            else:
                k.okuyucu._yeni = yeni[k.bilinen:] if k.bilinen <= len(yeni) else []
                k.son = None  # güncel `ajan` olayı yayınlansın
                k.son_etk = k.okuyucu.son_etkinlik()
                k.bilinen = None
        return k.okuyucu

    # ---- bellek ----
    def _yukle(self, k):
        """Okuyucuyu (gerekirse sıfırdan) kur ve dosyayı oku."""
        if k.okuyucu is None:
            imza = self._imza(k)  # okumadan önce: araya giren yazımlar sonraki taramada yakalanır
            k.okuyucu = k.kur()
            k.okuyucu.guncelle()
            k.okuyucu.yeni_adimlar()  # eski adımlar SSE ile yeniden yayınlanmasın
            k.imza = imza
            return k.okuyucu
        k.okuyucu.guncelle()
        return k.okuyucu

    @staticmethod
    def _imza(k):
        imza = []
        for yol in (k.meta, k.jsonl):
            try:
                st = os.stat(yol)
                imza += [st.st_mtime_ns, st.st_size]
            except (OSError, TypeError):
                imza += [None, None]
        return tuple(imza)

    def _bosalt(self, simdi):
        for o in self._oturumlar.values():
            for k in o.ajanlar.values():
                if (k.okuyucu is not None and k.son is not None and k.son["durum"] != "calisiyor"
                        and k.mtime and simdi - k.mtime > BOSALT_SN):
                    k.okuyucu = None
            k = o.sef
            if (k.okuyucu is not None and k.son is not None and k.son["durum"] != "calisiyor"
                    and k.mtime and simdi - k.mtime > BOSALT_SN):
                k.bilinen = k.okuyucu._adim_toplam
                k.okuyucu = None

    # ---- sözlükler ----
    def _oturum_dict(self, o, simdi):
        dictler = [k.son for k in o.ajanlar.values() if k.son is not None]
        ajanlar = [(k.son["baslangic"], k.son_etk or k.son["baslangic"])
                   for k in o.ajanlar.values() if k.son is not None]
        toplam = {"girdi": 0, "cikti": 0, "onbellekOkuma": 0, "onbellekYazma": 0, "toplam": 0}
        for d in dictler:
            for ad in toplam:
                toplam[ad] += d["token"][ad]
        calisan = sum(1 for d in dictler if d["durum"] == "calisiyor")
        if ajanlar:
            baslangicler = [(zaman_coz(b), b) for b, _ in ajanlar]
            baslangicler = [b for b in baslangicler if b[0]]
            bas = min(baslangicler)[1] if baslangicler else epoch_iso(o.son_mtime or simdi)
            sonlar = [(zaman_coz(e), e) for _, e in ajanlar]
            sonlar = [s for s in sonlar if s[0]]
            son = max(sonlar)[1] if sonlar else bas
        else:
            kayit = self._isaret.get(o.sid) or {}
            bas = kayit.get("zaman") if zaman_coz(kayit.get("zaman")) else epoch_iso(o.dizin_mtime or o.son_mtime or simdi)
            son = bas
        return {
            "id": o.sid,
            "baslik": o.baslik or f"{o.proje} {o.sid[:8]}",
            "proje": o.proje,
            "orkestrasyon": o.sid in self._isaret,
            "aktif": calisan > 0,
            "calisanAjan": calisan,
            "toplamAjan": len(dictler),
            "token": toplam,
            "baslangic": bas,
            "sonEtkinlik": son,
        }

    def _liste_olustur(self, simdi):
        liste = [self._oturum_dict(o, simdi) for o in self._oturumlar.values()]
        liste.sort(key=lambda d: zaman_coz(d["sonEtkinlik"]).timestamp() if zaman_coz(d["sonEtkinlik"]) else 0,
                   reverse=True)
        return liste

    # ---- API ----
    def oturumlar(self):
        with self._kilit:
            if self._ilk:
                self.tara()
            return list(self._liste)

    def _sef(self, o):
        return self._sef_yukle(o, self._simdi())

    def _okuyucular(self, o):
        """[(ajan_id, okuyucu)]: önce şef, sonra ajanlar başlangıç sırasına göre."""
        ajanlar = [(aid, self._yukle_gerekirse(k)) for aid, k in o.ajanlar.items()]

        def sira(p):
            t = zaman_coz(p[1].baslangic())
            return (t.timestamp() if t else 0, p[0])
        ajanlar.sort(key=sira)
        return [(SEF_ID, self._sef(o))] + ajanlar

    def oturum(self, sid):
        with self._kilit:
            o = self._oturumlar.get(sid)
            if o is None:
                return None
            simdi = self._simdi()
            d = self._oturum_dict(o, simdi)
            okuyucular = self._okuyucular(o)
            ajanlar = [r.ajan_dict(simdi) for aid, r in okuyucular if aid != SEF_ID]
            ajanlar.sort(key=lambda a: (zaman_coz(a["baslangic"]).timestamp()
                                        if zaman_coz(a["baslangic"]) else 0, a["id"]))
            d["ajanlar"] = ajanlar
            d["sef"] = okuyucular[0][1].ajan_dict(simdi)
            yazmalar = {aid: r.yazma_zamanlari() for aid, r in okuyucular if aid != SEF_ID}
            d["baglantilar"] = baglantilari_bul(ajanlar, yazmalar)
            return d

    def ajan(self, sid, aid, son=None):
        with self._kilit:
            o = self._oturumlar.get(sid)
            if o is None:
                return None
            if aid == SEF_ID:
                return self._sef(o).detay_dict(self._simdi(), son)
            k = o.ajanlar.get(aid)
            if k is None:
                return None
            return self._yukle_gerekirse(k).detay_dict(self._simdi(), son)

    def adim(self, sid, aid, adim_id):
        """Tek adımın tam ayrıntısı (kaynak satırlar diskten okunur); yoksa None."""
        with self._kilit:
            o = self._oturumlar.get(sid)
            if o is None:
                return None
            if aid == SEF_ID:
                okuyucu = self._sef(o)
            else:
                k = o.ajanlar.get(aid)
                if k is None:
                    return None
                okuyucu = self._yukle_gerekirse(k)
            return okuyucu.adim_detay(adim_id)

    def dosyalar(self, sid):
        """Oturumda okunan/yazılan dosyalar (yazılanlar önce, sonra yola göre)."""
        with self._kilit:
            o = self._oturumlar.get(sid)
            if o is None:
                return None
            toplam = {}
            for aid, r in self._okuyucular(o):
                for yol, (okundu, yazildi) in r.dosya_islemleri().items():
                    temiz = yol.replace("\\", "/")
                    e = toplam.setdefault(temiz.lower(), {"yol": temiz, "okuyanlar": [], "yazanlar": []})
                    if okundu and aid not in e["okuyanlar"]:
                        e["okuyanlar"].append(aid)
                    if yazildi and aid not in e["yazanlar"]:
                        e["yazanlar"].append(aid)
            liste = []
            for e in toplam.values():
                e["cakisma"] = len(e["yazanlar"]) >= 2
                liste.append(e)
            liste.sort(key=lambda e: (not e["yazanlar"], e["yol"].lower()))
            return liste

    def kayit(self, sid):
        """Tekrar oynatma verisi: ajanlar + zamana göre sıralı olaylar (en çok 5000, eşit aralıkla seyreltilir)."""
        with self._kilit:
            o = self._oturumlar.get(sid)
            if o is None:
                return None
            simdi = self._simdi()
            ajanlar, olaylar, baslar, sonlar = [], [], [], []
            for aid, r in self._okuyucular(o):
                d = r.ajan_dict(simdi)
                ajanlar.append({"id": aid, "model": d["model"], "aciklama": d["aciklama"],
                                "baslangic": d["baslangic"], "bitis": d["bitis"], "durum": d["durum"]})
                baslar.append(zaman_coz(d["baslangic"]))
                sonlar.append(zaman_coz(d["bitis"] or r.son_etkinlik()))
                olaylar += r.kayit_olaylari()
            olaylar = [(zaman_coz(e["zaman"]), i, e) for i, e in enumerate(olaylar)]
            olaylar.sort(key=lambda p: (p[0].timestamp() if p[0] else 0, p[1]))
            olaylar = [p[2] for p in olaylar]
            n = len(olaylar)
            if n > KAYIT_OLAY_TAVAN:
                olaylar = [olaylar[i * (n - 1) // (KAYIT_OLAY_TAVAN - 1)] for i in range(KAYIT_OLAY_TAVAN)]
            baslar = [b for b in baslar if b]
            sonlar = [x for x in sonlar if x]
            return {"baslangic": epoch_iso(min(baslar).timestamp()) if baslar else None,
                    "bitis": epoch_iso(max(sonlar).timestamp()) if sonlar else None,
                    "ajanlar": ajanlar, "olaylar": olaylar}

    def _yukle_gerekirse(self, k):
        if k.okuyucu is None:
            self._yukle(k)
        return k.okuyucu
