"""--demo: sözleşme biçiminde sahte ama gerçekçi canlı oturum üreteci (gerçek dosyalar yazar)."""
import json
import os
import random
import shutil
import tempfile
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

SLUG = "C--Users-Mustafa-Desktop-Ajan-Izleyici"
GECMIS_SLUG = "C--Users-Mustafa-Desktop-Randevu-Paneli"

# (tür, açıklama, model, bitiş: "bitti" | "hata" | "surer", başlangıç gecikmesi sn, adım sayısı)
AJANLAR = [
    ("general-purpose", "Mimari ve sözleşme incelemesi", "claude-opus-5-5", "bitti", 0, 14),
    ("general-purpose", "Güvenlik taraması", "claude-opus-5-5", "surer", 4, 0),
    ("general-purpose", "Veri katmanı testleri", "claude-sonnet-5-5", "bitti", 8, 12),
    ("general-purpose", "Arayüz denetimi", "claude-sonnet-5-5", "hata", 12, 9),
    ("Explore", "Log dosyalarını tarama", "claude-haiku-5-5", "bitti", 16, 8),
]

DOSYALAR = [
    "C:/Users/Mustafa/Desktop/ajan-izleyici/izleyici/depo.py",
    "C:/Users/Mustafa/Desktop/ajan-izleyici/docs/sozlesme.md",
    "C:/Users/Mustafa/Desktop/ajan-izleyici/web/index.html",
    "C:/Users/Mustafa/Desktop/ajan-izleyici/sunucu.py",
]
ARACLAR = [
    ("Read", lambda r: {"file_path": r.choice(DOSYALAR)}),
    ("Grep", lambda r: {"pattern": r.choice(["def tara", "message.id", "isApiErrorMessage", "SSE", "durum"])}),
    ("Glob", lambda r: {"pattern": r.choice(["**/*.py", "web/**/*.js", "tests/test_*.py"])}),
    ("Bash", lambda r: {"command": r.choice(["git status --short", "py -3 -m unittest discover -s tests"]),
                        "description": r.choice(["Çalışma ağacı durumunu göster", "Testleri çalıştır", ""])}),
    ("Edit", lambda r: {"file_path": r.choice(DOSYALAR)}),
]
METINLER = [
    "Önce ilgili dosyaları okuyup yapıyı çıkarıyorum.",
    "Sözleşmeyle uyumsuz bir alan buldum, doğruluyorum.",
    "Test sonuçlarını değerlendiriyorum.",
    "Bu noktada riskli bir durum görünmüyor, devam ediyorum.",
]


def eskileri_temizle(taban=None, sn=3600):
    """Önceki çalışmalardan kalan, `sn` saniyeden eski `ajan-izleyici-demo-*` klasörlerini siler."""
    taban = Path(taban or tempfile.gettempdir())
    sinir = time.time() - sn
    silinen = []
    try:
        adaylar = list(taban.glob("ajan-izleyici-demo-*"))
    except OSError:
        return silinen
    for d in adaylar:
        try:
            if d.is_dir() and d.stat().st_mtime < sinir:
                shutil.rmtree(d, ignore_errors=True)
                silinen.append(d.name)
        except OSError:
            pass
    return silinen


def _iso(t=None):
    d = datetime.now(timezone.utc) if t is None else datetime.fromtimestamp(t, timezone.utc)
    return d.isoformat(timespec="milliseconds").replace("+00:00", "Z")


class _Ajan:
    def __init__(self, demo, oturum_dizin, sid, ozellik, rng):
        self.demo = demo
        self.tur, self.aciklama, self.model, self.son, self.gecikme, self.adim_sayisi = ozellik
        self.sid = sid
        self.rng = rng
        self.id = "a" + uuid.uuid4().hex[:16]
        sub = Path(oturum_dizin) / "subagents"
        sub.mkdir(parents=True, exist_ok=True)
        self.meta_yolu = sub / f"agent-{self.id}.meta.json"
        self.jsonl_yolu = sub / f"agent-{self.id}.jsonl"
        self.baslamadi = True
        self.bitti = False
        self.yapilan = 0
        self.sonraki = 0.0
        self.parent = None

    def _satir(self, tip, mesaj, ek=None):
        d = {"parentUuid": self.parent, "isSidechain": True, "agentId": self.id, "type": tip,
             "message": mesaj, "uuid": str(uuid.uuid4()), "timestamp": _iso(),
             "sessionId": self.sid}
        if ek:
            d.update(ek)
        self.parent = d["uuid"]
        return json.dumps(d, ensure_ascii=False)

    def _yaz(self, satirlar, yarim=False):
        veri = "".join(s + "\n" for s in satirlar).encode("utf-8")
        with open(self.jsonl_yolu, "ab") as f:
            if yarim and len(veri) > 40:
                k = len(veri) // 2
                f.write(veri[:k])
                f.flush()
                time.sleep(0.05)
                f.write(veri[k:])
            else:
                f.write(veri)

    def baslat(self):
        self.baslamadi = False
        meta = {"agentType": self.tur, "isBuiltIn": True, "description": self.aciklama,
                "toolUseId": "toolu_" + uuid.uuid4().hex[:24], "spawnDepth": 1,
                "requestShape": "background", "model": self.model.split("-")[1],
                "effort": "medium"}
        self.meta_yolu.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        brief = (f"Proje: ajan-izleyici. Görev: {self.aciklama}. "
                 "Yalnız okuma yap, bulguları kısa ve kanıtlı raporla.")
        self._yaz([self._satir("user", {"role": "user", "content": brief})])
        self.sonraki = time.time() + 0.5

    def _kullanim(self):
        r = self.rng
        return {"input_tokens": r.randint(20, 400), "output_tokens": r.randint(40, 900),
                "cache_read_input_tokens": r.randint(2000, 30000),
                "cache_creation_input_tokens": r.randint(0, 3000)}

    def adim(self):
        r = self.rng
        mid = "msg_" + uuid.uuid4().hex[:20]
        ad, uret = r.choice(ARACLAR)
        girdi = uret(r)
        tid = "toolu_" + uuid.uuid4().hex[:24]
        taban = {"id": mid, "role": "assistant", "model": self.model, "usage": self._kullanim()}
        satirlar = []
        if r.random() < 0.4:  # aynı message.id iki satırda: önce metin, sonra araç
            satirlar.append(self._satir("assistant", dict(
                taban, content=[{"type": "text", "text": r.choice(METINLER)}])))
        satirlar.append(self._satir("assistant", dict(
            taban, content=[{"type": "tool_use", "id": tid, "name": ad, "input": girdi}])))
        hata = r.random() < 0.08
        satirlar.append(self._satir("user", {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": tid,
             "content": "hata: erişilemedi" if hata else "ok", "is_error": hata}]}))
        self._yaz(satirlar, yarim=r.random() < 0.15)
        self.yapilan += 1

    def bitir(self):
        self.bitti = True
        if self.son == "hata":
            self._yaz([self._satir("assistant", {
                "id": "msg_" + uuid.uuid4().hex[:20], "role": "assistant", "model": self.model,
                "usage": self._kullanim(),
                "content": [{"type": "text", "text": "API Error: 529 overloaded_error"}]},
                ek={"isApiErrorMessage": True, "error": "overloaded"})])
            return
        rapor = f"{self.aciklama}: tamamlandı. Kritik bulgu yok, 2 düşük öncelikli not var."
        self._yaz([self._satir("assistant", {
            "id": "msg_" + uuid.uuid4().hex[:20], "role": "assistant", "model": self.model,
            "usage": self._kullanim(),
            "content": [{"type": "tool_use", "id": "toolu_" + uuid.uuid4().hex[:24],
                         "name": "SubagentHandback", "input": {"message": rapor}}]})])
        meta = json.loads(self.meta_yolu.read_text(encoding="utf-8"))
        meta["finished"] = True
        self.meta_yolu.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")

    def tik(self, simdi):
        if self.bitti:
            return
        if self.baslamadi:
            if simdi >= self.demo.t0 + self.gecikme:
                self.baslat()
            return
        if simdi < self.sonraki:
            return
        if self.son != "surer" and self.yapilan >= self.adim_sayisi:
            self.bitir()
            return
        self.adim()
        self.sonraki = simdi + self.rng.uniform(0.5, 3.0)


class Demo:
    """Geçici klasörde canlı büyüyen sahte oturumlar. `kok` Depo'ya proje kökü olarak verilir."""

    def __init__(self):
        self.temel = Path(tempfile.mkdtemp(prefix="ajan-izleyici-demo-"))
        self.kok = self.temel / "projects"
        self.isaret_dosyasi = self.temel / "oturumlar.jsonl"
        self.rng = random.Random(7)
        self._dur = threading.Event()
        self._is = None
        self.t0 = time.time()
        self.sid = str(uuid.uuid4())
        self.gecmis_sid = str(uuid.uuid4())
        self._ajanlar = []
        self._gecmis_olustur()
        oturum_dizin = self.kok / SLUG / self.sid
        oturum_dizin.mkdir(parents=True)
        (oturum_dizin / "custom-title.json").write_text(
            json.dumps({"customTitle": "Ajan izleyici veri katmanı"}, ensure_ascii=False), encoding="utf-8")
        for oz in AJANLAR:
            self._ajanlar.append(_Ajan(self, oturum_dizin, self.sid, oz, self.rng))
        self._isaretle(self.sid, self.kok / SLUG / f"{self.sid}.jsonl", time.time())

    def _isaretle(self, sid, transcript, t):
        kayit = {"session_id": sid, "zaman": _iso(t), "cwd": "C:/Users/Mustafa/Desktop",
                 "transcript_path": str(transcript), "skill": "orkestrasyon-sefi"}
        with open(self.isaret_dosyasi, "a", encoding="utf-8") as f:
            f.write(json.dumps(kayit, ensure_ascii=False) + "\n")

    def _gecmis_olustur(self):
        """3 gün önce bitmiş oturum (işaretli, bu yüzden listelenir)."""
        t = time.time() - 3 * 86400
        dizin = self.kok / GECMIS_SLUG / self.gecmis_sid
        (dizin / "subagents").mkdir(parents=True)
        (dizin / "custom-title.json").write_text(
            json.dumps({"customTitle": "Randevu paneli güvenlik denetimi"}, ensure_ascii=False),
            encoding="utf-8")
        rng = random.Random(3)
        for i, (aciklama, model) in enumerate([
                ("Rotalar ve yetki denetimi", "claude-opus-5-5"),
                ("Girdi doğrulama taraması", "claude-sonnet-5-5"),
                ("Bağımlılık incelemesi", "claude-haiku-5-5")]):
            a = _Ajan(self, dizin, self.gecmis_sid,
                      ("general-purpose", aciklama, model, "bitti", 0, 5), rng)
            a.baslat()
            for _ in range(5):
                a.adim()
            a.bitir()
            yol = a.jsonl_yolu
            satirlar = yol.read_text(encoding="utf-8").splitlines()
            yeni = []
            for k, s in enumerate(satirlar):
                d = json.loads(s)
                d["timestamp"] = _iso(t + i * 60 + k * 20)
                yeni.append(json.dumps(d, ensure_ascii=False))
            yol.write_text("\n".join(yeni) + "\n", encoding="utf-8")
            son = t + i * 60 + len(satirlar) * 20
            for y in (a.meta_yolu, yol):
                os.utime(y, (son, son))
        self._isaretle(self.gecmis_sid, self.kok / GECMIS_SLUG / f"{self.gecmis_sid}.jsonl", t)

    def baslat(self):
        self.t0 = time.time()
        self._is = threading.Thread(target=self._dongu, name="demo", daemon=True)
        self._is.start()

    def _dongu(self):
        while not self._dur.wait(0.25):
            simdi = time.time()
            for a in self._ajanlar:
                try:
                    a.tik(simdi)
                except OSError:
                    pass

    def durdur(self):
        self._dur.set()
