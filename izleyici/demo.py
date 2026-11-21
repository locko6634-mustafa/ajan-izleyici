"""--demo: sözleşme biçiminde sahte ama gerçekçi canlı oturum üreteci (gerçek dosyalar yazar)."""
import json
import os
import random
import shutil
import tempfile
import threading
import time
import uuid
from collections import namedtuple
from datetime import datetime, timezone
from pathlib import Path

SLUG = "C--Users-Mustafa-Desktop-Ajan-Izleyici"
GECMIS_SLUG = "C--Users-Mustafa-Desktop-Randevu-Paneli"
DEPO_KOKU = Path(__file__).resolve().parent.parent  # gerçekçi Read çıktısı için bu deponun dosyaları
PROJE = "C:/Users/Mustafa/Desktop/ajan-izleyici"
SEF_MODEL = "claude-opus-5-5"

Ozellik = namedtuple("Ozellik", "tur aciklama model son gecikme adim_sayisi bekle brief", defaults=((), None))

# (tür, açıklama, model, bitiş: "bitti" | "hata" | "surer", başlangıç gecikmesi sn, adım sayısı, bekle, brief)
# Açıklamalar bağlantı sezgisine kasıtlı olarak uygun seçilmiştir: yalnız QA ve düzeltme ajanları
# `denetim/incele/QA/düzelt` sözcüklerini taşır.
AJANLAR = [
    Ozellik("general-purpose", "Mimari ve sözleşme analizi", "claude-opus-5-5", "bitti", 0, 14,
            brief="Proje: ajan-izleyici. Görev: sözleşmeye şef/adım alanlarını ekle ve depo.py sabitlerini düzenle."),
    Ozellik("general-purpose", "Güvenlik taraması", "claude-opus-5-5", "surer", 4, 0),
    Ozellik("general-purpose", "Veri katmanı testleri", "claude-sonnet-5-5", "bitti", 8, 12,
            brief="Proje: ajan-izleyici. Görev: veri katmanı için adım ayrıntısı testleri yaz ve depo.py'yi uyarla."),
    Ozellik("general-purpose", "Arayüz bileşen analizi", "claude-sonnet-5-5", "hata", 12, 9),
    Ozellik("Explore", "Log dosyalarını tarama", "claude-haiku-5-5", "bitti", 16, 8),
    Ozellik("general-purpose", "Bağımsız QA denetimi", "claude-opus-5-5", "bitti", 0, 7,
            bekle=("Mimari ve sözleşme analizi", "Veri katmanı testleri"),
            brief="Bağımsız QA denetimi: önceki ajanların yazdığı değişiklikleri incele, testleri çalıştır, "
                  "bulguları raporla. Dosya değiştirme."),
    Ozellik("general-purpose", "QA düzeltmeleri", "claude-sonnet-5-5", "bitti", 0, 5,
            bekle=("Bağımsız QA denetimi",),
            brief="QA bulgularını düzelt: depo.py içindeki bellek boşaltma koşulunu onar ve testleri yeniden çalıştır."),
]

DOSYALAR = [
    f"{PROJE}/izleyici/depo.py",
    f"{PROJE}/docs/sozlesme.md",
    f"{PROJE}/web/index.html",
    f"{PROJE}/sunucu.py",
]
# Rastgele adımlar yalnız okuma/arama/komut yapar; yazma adımları senaryoda (PLANLAR) sabittir.
ARACLAR = [
    ("Read", lambda r: {"file_path": r.choice(DOSYALAR)}),
    ("Grep", lambda r: {"pattern": r.choice(["def tara", "message.id", "isApiErrorMessage", "SSE", "durum"])}),
    ("Glob", lambda r: {"pattern": r.choice(["**/*.py", "web/**/*.js", "tests/test_*.py"])}),
    ("Bash", lambda r: {"command": r.choice(["git status --short", "py -3 -m unittest discover -s tests"]),
                        "description": r.choice(["Çalışma ağacı durumunu göster", "Testleri çalıştır", ""])}),
]
METINLER = [
    "Önce ilgili dosyaları okuyup yapıyı çıkarıyorum.",
    "Sözleşmeyle uyumsuz bir alan buldum, doğruluyorum.",
    "Test sonuçlarını değerlendiriyorum.",
    "Bu noktada riskli bir durum görünmüyor, devam ediyorum.",
]

# ---- gerçekçi araç çıktıları ----
_SENTETIK_KOD = [
    "import json", "import os", "", "", "def oku(yol):", '    with open(yol, "rb") as f:',
    "        return json.loads(f.read())", "", "", "class Depo:", "    def __init__(self):",
    "        self._oturumlar = {}", "",
]

ESKI_A = "TAM_TARAMA_SN = 30\nSICAK_SN = 15 * 60\n"
YENI_A = ("TAM_TARAMA_SN = 30\nSICAK_SN = 15 * 60  # bu süre içinde değişen oturum \"sıcak\" sayılır\n"
          "KAYIT_OLAY_TAVAN = 5000\n")
ESKI_B = ('    def _yukle(self, k):\n        """Okuyucuyu (gerekirse sıfırdan) kur ve dosyayı oku."""\n'
          "        if k.okuyucu is None:\n            k.okuyucu = AjanOkuyucu(k.meta, k.jsonl)\n")
YENI_B = ('    def _yukle(self, k):\n        """Okuyucuyu (gerekirse sıfırdan) kur ve dosyayı oku."""\n'
          "        if k.okuyucu is None:\n            log.info(\"okuyucu yeniden kuruluyor: %s\", k.jsonl)\n"
          "            k.okuyucu = k.kur()\n")
ESKI_C = ("                if (k.okuyucu is not None and k.son is not None and k.son[\"durum\"] != \"calisiyor\"\n"
          "                        and k.mtime and simdi - k.mtime > BOSALT_SN):\n")
YENI_C = ("                bosaltilabilir = k.son is not None and k.son[\"durum\"] != \"calisiyor\"\n"
          "                if k.okuyucu is not None and bosaltilabilir and k.mtime and simdi - k.mtime > BOSALT_SN:\n")
ESKI_S = "### Yeni uç noktalar\n"
YENI_S = ("### Yeni uç noktalar\n"
          "Adım ayrıntısı, dosya haritası ve kayıt uçları istek anında diskten kurulur; bellekte çıktı tutulmaz.\n")
TEST_ICERIGI = '''import unittest

import yardimci as y
from izleyici.okuyucu import AjanOkuyucu


class AdimDetayTest(y.GeciciTest):
    def test_cikti_ve_fark(self):
        mp, jp = self.ajan_dosyalari()
        y.yaz(jp, [y.user_brief(), y.asistan([y.arac("Edit", {"file_path": "a.py",
              "old_string": "x = 1", "new_string": "x = 2"})]), y.sonuc_satiri("t1")])
        o = AjanOkuyucu(mp, jp)
        o.guncelle()
        d = o.adim_detay("t1")
        self.assertEqual(d["fark"][0]["yeni"], "x = 2")


if __name__ == "__main__":
    unittest.main()
'''


def _iso(t=None):
    d = datetime.now(timezone.utc) if t is None else datetime.fromtimestamp(t, timezone.utc)
    return d.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _kod(goreli, en_cok=400):
    """Bu deponun gerçek dosyasından `Read` biçiminde numaralı çıktı (yoksa sentetik)."""
    try:
        satirlar = (DEPO_KOKU / goreli).read_text(encoding="utf-8").splitlines()[:en_cok]
    except OSError:
        satirlar = _SENTETIK_KOD
    return "\n".join(f"{i:>6}\t{s}" for i, s in enumerate(satirlar, 1))


def _uzun_log(adet=3000):
    r = random.Random(11)
    satirlar = []
    for i in range(adet):
        sn = i % 60
        dk = (i // 60) % 60
        satirlar.append(f"2026-11-21 10:{dk:02d}:{sn:02d} INFO  tarama ajan={i % 7:03d} "
                        f"sure={r.randint(1, 90)}ms")
    return "\n".join(satirlar)


_UNITTEST_CIKTISI = "\n".join(
    [f"test_{ad} (test_depo.DepoTest.test_{ad}) ... ok" for ad in (
        "tarama_ilk", "bosaltma", "adim_detay", "dosya_haritasi", "kayit_seyreltme", "sef_okuyucu",
        "baglanti_denetim", "baglanti_duzeltme", "yeniden_yukle", "bozuk_satir")]
    + ["", "-" * 70, "Ran 10 tests in 0.482s", "", "OK"])

_HATA_CIKTISI = "\n".join([
    "test_bosaltma_sonrasi_adim (test_depo.DepoTest.test_bosaltma_sonrasi_adim) ... FAIL",
    "",
    "======================================================================",
    "FAIL: test_bosaltma_sonrasi_adim (test_depo.DepoTest.test_bosaltma_sonrasi_adim)",
    "----------------------------------------------------------------------",
    "Traceback (most recent call last):",
    f'  File "{PROJE}/tests/test_depo.py", line 131, in test_bosaltma_sonrasi_adim',
    "    self.assertIsNotNone(k.okuyucu)",
    "AssertionError: unexpectedly None",
    "",
    "----------------------------------------------------------------------",
    "Ran 10 tests in 0.511s",
    "",
    "FAILED (failures=1)",
    "Exit code 1",
])

_GIT_FARKI = "\n".join([
    " docs/sozlesme.md   | 12 ++++++++++++",
    " izleyici/depo.py   | 31 +++++++++++++++++++++++++------",
    " izleyici/okuyucu.py | 48 ++++++++++++++++++++++++++++++++++++++++++++++",
    " 3 files changed, 85 insertions(+), 6 deletions(-)",
])

_GIT_DURUMU = "\n".join([" M docs/sozlesme.md", " M izleyici/depo.py", "?? docs/brief-sunucu-v2.md",
                         "?? tests/test_sef.py"])


def _arama_ciktisi(desen):
    return "\n".join([
        f"izleyici/depo.py:127:    def tara(self, tam=False):  # {desen}",
        f"izleyici/depo.py:156:    def _taranmali(self, o, simdi):  # {desen}",
        f"sunucu.py:104:                for olay, veri in self.depo.tara():  # {desen}",
        f"tests/test_depo.py:41:        olaylar = d.tara()  # {desen}",
    ])


def _plan(aciklama):
    """Senaryo adımları: (araç, girdi, çıktı, hata). Kalan adımlar rastgele doldurulur."""
    depo, soz = f"{PROJE}/izleyici/depo.py", f"{PROJE}/docs/sozlesme.md"
    yeni_test = f"{PROJE}/tests/test_adim_detay.py"
    guncel = lambda yol: f"The file {yol} has been updated successfully."  # noqa: E731
    if aciklama == "Mimari ve sözleşme analizi":
        return [
            ("Read", {"file_path": soz}, _kod("docs/sozlesme.md"), False),
            ("Read", {"file_path": depo}, _kod("izleyici/depo.py"), False),
            ("Grep", {"pattern": "def tara"}, _arama_ciktisi("def tara"), False),
            ("Edit", {"file_path": depo, "old_string": ESKI_A, "new_string": YENI_A}, guncel(depo), False),
            ("Edit", {"file_path": soz, "old_string": ESKI_S, "new_string": YENI_S}, guncel(soz), False),
            ("Bash", {"command": "git diff --stat", "description": "Değişikliklerin özetini göster"},
             _GIT_FARKI, False),
        ]
    if aciklama == "Veri katmanı testleri":
        return [
            ("Read", {"file_path": depo}, _kod("izleyici/depo.py"), False),
            ("Edit", {"file_path": depo, "old_string": ESKI_B, "new_string": YENI_B}, guncel(depo), False),
            ("Write", {"file_path": yeni_test, "content": TEST_ICERIGI},
             f"File created successfully at: {yeni_test}", False),
            ("Bash", {"command": "py -3 -m unittest discover -s tests -v", "description": "Testleri çalıştır"},
             _UNITTEST_CIKTISI, False),
            ("Bash", {"command": "py -3 -m unittest tests.test_depo -v", "description": "Depo testlerini çalıştır"},
             _HATA_CIKTISI, True),
        ]
    if aciklama == "Log dosyalarını tarama":
        return [("Bash", {"command": "Get-Content $env:LOCALAPPDATA/ajan-izleyici/sunucu.log",
                          "description": "Sunucu günlüğünü oku"}, _uzun_log(), False)]
    if aciklama == "Bağımsız QA denetimi":
        return [
            ("Read", {"file_path": depo}, _kod("izleyici/depo.py"), False),
            ("Grep", {"pattern": "BOSALT_SN"}, _arama_ciktisi("BOSALT_SN"), False),
            ("Bash", {"command": "py -3 -m unittest discover -s tests -v", "description": "Testleri çalıştır"},
             _HATA_CIKTISI, True),
        ]
    if aciklama == "QA düzeltmeleri":
        return [
            ("Read", {"file_path": depo}, _kod("izleyici/depo.py"), False),
            ("Edit", {"file_path": depo, "old_string": ESKI_C, "new_string": YENI_C}, guncel(depo), False),
            ("Bash", {"command": "py -3 -m unittest discover -s tests -v", "description": "Testleri yeniden çalıştır"},
             _UNITTEST_CIKTISI, False),
        ]
    return []


def _rastgele_cikti(ad, girdi, r):
    if ad == "Read":
        goreli = str(girdi.get("file_path", "")).replace(PROJE + "/", "")
        return _kod(goreli, r.randint(25, 120))
    if ad == "Grep":
        return _arama_ciktisi(girdi.get("pattern", ""))
    if ad == "Glob":
        return "\n".join(f"{PROJE}/{p}" for p in ("izleyici/depo.py", "izleyici/okuyucu.py", "sunucu.py"))
    komut = str(girdi.get("command", ""))
    return _GIT_DURUMU if komut.startswith("git") else _UNITTEST_CIKTISI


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


class _Sef:
    """Ana konuşma `<sid>.jsonl`: şefin Read/Bash/Agent adımları (isSidechain=false)."""

    def __init__(self, yol, sid, rng):
        self.yol = Path(yol)
        self.sid = sid
        self.rng = rng
        self.parent = None
        self.agent_idleri = {}
        self.sonraki = 0.0
        self.plan = []
        self.ozet_yazildi = False
        self.yol.parent.mkdir(parents=True, exist_ok=True)

    def _yaz(self, tip, mesaj, yan=False, ek=None):
        d = {"parentUuid": self.parent, "isSidechain": yan, "type": tip, "message": mesaj,
             "uuid": str(uuid.uuid4()), "timestamp": _iso(), "sessionId": self.sid,
             "cwd": "C:/Users/Mustafa/Desktop", "userType": "external"}
        if ek:
            d.update(ek)
        if not yan:
            self.parent = d["uuid"]
        with open(self.yol, "ab") as f:
            f.write((json.dumps(d, ensure_ascii=False) + "\n").encode("utf-8"))

    def _kullanim(self):
        r = self.rng
        return {"input_tokens": r.randint(5, 60), "output_tokens": r.randint(80, 600),
                "cache_read_input_tokens": r.randint(20000, 90000),
                "cache_creation_input_tokens": r.randint(0, 4000)}

    def _asistan(self, bloklar, yan=False):
        self._yaz("assistant", {"id": "msg_" + uuid.uuid4().hex[:20], "role": "assistant",
                                "model": SEF_MODEL, "content": bloklar, "usage": self._kullanim()}, yan=yan)

    def kullanici(self, metin):
        self._yaz("user", {"role": "user", "content": metin})

    def metin(self, m):
        self._asistan([{"type": "text", "text": m}])

    def sonuc(self, tid, icerik, hata=False):
        self._yaz("user", {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": tid, "content": icerik, "is_error": hata}]})

    def arac(self, ad, girdi, icerik, hata=False, metin=None):
        tid = "toolu_" + uuid.uuid4().hex[:24]
        bloklar = [{"type": "text", "text": metin}] if metin else []
        bloklar.append({"type": "tool_use", "id": tid, "name": ad, "input": girdi})
        self._asistan(bloklar)
        self.sonuc(tid, icerik, hata)

    def yan_satir(self):
        """Alt ajan satırı ana dosyaya sızmışsa (isSidechain=true) şef adımı sayılmamalı."""
        self._asistan([{"type": "tool_use", "id": "toolu_" + uuid.uuid4().hex[:24], "name": "Read",
                        "input": {"file_path": f"{PROJE}/web/index.html"}}], yan=True)

    def hazirla(self):
        self.kullanici("Ajan izleyicinin veri katmanını denetleyip gerekli düzeltmeleri yap.")
        self.plan = [
            lambda: self.arac("Read", {"file_path": f"{PROJE}/CLAUDE.md"}, _kod("CLAUDE.md"),
                              metin="Önce proje yönergelerini okuyorum."),
            lambda: self.arac("Bash", {"command": "git status --short",
                                       "description": "Çalışma ağacı durumunu göster"}, _GIT_DURUMU),
            lambda: self.yan_satir(),
            lambda: self.arac("Read", {"file_path": f"{PROJE}/docs/sozlesme.md"}, _kod("docs/sozlesme.md")),
            lambda: self.arac("Bash", {"command": "py -3 -m unittest discover -s tests -v",
                                       "description": "Testleri çalıştır"}, _UNITTEST_CIKTISI,
                              metin="Başlangıç test durumunu doğruluyorum, sonra ajanları başlatıyorum."),
        ]

    def agent_basladi(self, ajan):
        tid = "toolu_" + uuid.uuid4().hex[:24]
        self.agent_idleri[ajan.id] = tid
        self._asistan([{"type": "tool_use", "id": tid, "name": "Agent", "input": {
            "description": ajan.aciklama, "subagent_type": ajan.tur,
            "model": ajan.model.split("-")[1], "prompt": ajan.brief()}}])

    def agent_bitti(self, ajan, rapor, hata=False):
        tid = self.agent_idleri.get(ajan.id)
        if tid:
            self.sonuc(tid, rapor, hata)

    def tik(self, simdi, hizli=False):
        while self.plan and (hizli or simdi >= self.sonraki):
            self.plan.pop(0)()
            self.sonraki = simdi + self.rng.uniform(1.0, 3.0)
            if not hizli:
                break


class _Ajan:
    def __init__(self, demo, oturum_dizin, sid, ozellik, rng, sef=None):
        self.demo = demo
        self.sef = sef
        self.tur, self.aciklama, self.model, self.son, self.gecikme, self.adim_sayisi = ozellik[:6]
        self.bekle = tuple(ozellik.bekle) if hasattr(ozellik, "bekle") else ()
        self._brief = ozellik.brief if hasattr(ozellik, "brief") else None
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
        self.plan = _plan(self.aciklama)

    def brief(self):
        return self._brief or (f"Proje: ajan-izleyici. Görev: {self.aciklama}. "
                               "Yalnız okuma yap, bulguları kısa ve kanıtlı raporla.")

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
        self._yaz([self._satir("user", {"role": "user", "content": self.brief()})])
        if self.sef is not None:
            self.sef.agent_basladi(self)
        self.sonraki = time.time() + 0.5

    def _kullanim(self):
        r = self.rng
        return {"input_tokens": r.randint(20, 400), "output_tokens": r.randint(40, 900),
                "cache_read_input_tokens": r.randint(2000, 30000),
                "cache_creation_input_tokens": r.randint(0, 3000)}

    def adim(self):
        r = self.rng
        mid = "msg_" + uuid.uuid4().hex[:20]
        if self.plan:
            ad, girdi, icerik, hata = self.plan.pop(0)
        else:
            ad, uret = r.choice(ARACLAR)
            girdi = uret(r)
            hata = r.random() < 0.08
            icerik = ("hata: erişilemedi\nPermissionError: [WinError 5] Erişim engellendi" if hata
                      else _rastgele_cikti(ad, girdi, r))
        tid = "toolu_" + uuid.uuid4().hex[:24]
        taban = {"id": mid, "role": "assistant", "model": self.model, "usage": self._kullanim()}
        satirlar = []
        if r.random() < 0.4:  # aynı message.id iki satırda: önce metin, sonra araç
            satirlar.append(self._satir("assistant", dict(
                taban, content=[{"type": "text", "text": r.choice(METINLER)}])))
        satirlar.append(self._satir("assistant", dict(
            taban, content=[{"type": "tool_use", "id": tid, "name": ad, "input": girdi}])))
        satirlar.append(self._satir("user", {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": tid, "content": icerik, "is_error": hata}]}))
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
            if self.sef is not None:
                self.sef.agent_bitti(self, "API Error: 529 overloaded_error", hata=True)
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
        if self.sef is not None:
            self.sef.agent_bitti(self, rapor)

    def tik(self, simdi):
        if self.bitti:
            return
        if self.baslamadi:
            if simdi < self.demo.t0 + self.gecikme:
                return
            if self.bekle and not self.demo.bitti_mi(self.bekle):
                return
            self.baslat()
            return
        if simdi < self.sonraki:
            return
        if self.son != "surer" and self.yapilan >= max(self.adim_sayisi, len(self.plan) + self.yapilan):
            self.bitir()
            return
        self.adim()
        self.sonraki = simdi + self.rng.uniform(0.5, 3.0)


def _zamanla(yol, t, aralik):
    """Dosyadaki her satırın zamanını `t`'den başlayarak `aralik` sn arayla yeniden yazar."""
    satirlar = yol.read_text(encoding="utf-8").splitlines()
    yeni = []
    for k, s in enumerate(satirlar):
        d = json.loads(s)
        d["timestamp"] = _iso(t + k * aralik)
        yeni.append(json.dumps(d, ensure_ascii=False))
    yol.write_text("\n".join(yeni) + "\n", encoding="utf-8")
    return t + len(satirlar) * aralik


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
        self.sef = _Sef(self.kok / SLUG / f"{self.sid}.jsonl", self.sid, self.rng)
        self.sef.hazirla()
        for oz in AJANLAR:
            self._ajanlar.append(_Ajan(self, oturum_dizin, self.sid, oz, self.rng, self.sef))
        self._isaretle(self.sid, self.kok / SLUG / f"{self.sid}.jsonl", time.time())

    def _isaretle(self, sid, transcript, t):
        kayit = {"session_id": sid, "zaman": _iso(t), "cwd": "C:/Users/Mustafa/Desktop",
                 "transcript_path": str(transcript), "skill": "orkestrasyon-sefi"}
        with open(self.isaret_dosyasi, "a", encoding="utf-8") as f:
            f.write(json.dumps(kayit, ensure_ascii=False) + "\n")

    def bitti_mi(self, aciklamalar):
        """Verilen açıklamalı ajanların hepsi bitti mi."""
        for a in self._ajanlar:
            if a.aciklama in aciklamalar and not a.bitti:
                return False
        return True

    def _gecmis_olustur(self):
        """3 gün önce bitmiş oturum (işaretli, bu yüzden listelenir)."""
        t = time.time() - 3 * 86400
        dizin = self.kok / GECMIS_SLUG / self.gecmis_sid
        (dizin / "subagents").mkdir(parents=True)
        (dizin / "custom-title.json").write_text(
            json.dumps({"customTitle": "Randevu paneli güvenlik denetimi"}, ensure_ascii=False),
            encoding="utf-8")
        rng = random.Random(3)
        ana = self.kok / GECMIS_SLUG / f"{self.gecmis_sid}.jsonl"
        sef = _Sef(ana, self.gecmis_sid, rng)
        sef.kullanici("Randevu panelinin güvenlik denetimini yap.")
        ajanlar = []
        for aciklama, model in [
                ("Rotalar ve yetki denetimi", "claude-opus-5-5"),
                ("Girdi doğrulama taraması", "claude-sonnet-5-5"),
                ("Bağımlılık incelemesi", "claude-haiku-5-5")]:
            a = _Ajan(self, dizin, self.gecmis_sid,
                      Ozellik("general-purpose", aciklama, model, "bitti", 0, 5), rng, sef)
            a.baslat()
            for _ in range(5):
                a.adim()
            a.bitir()
            ajanlar.append(a)
        sef.metin("Üç ajan da tamamlandı; kritik bulgu yok.")
        # zaman çizelgesi: ajan i, t + i*60 sn'de başlar; şef satırları ajanların arasına yayılır
        for i, a in enumerate(ajanlar):
            son = _zamanla(a.jsonl_yolu, t + 30 + i * 60, 20)
            for y in (a.meta_yolu, a.jsonl_yolu):
                os.utime(y, (son, son))
        son = _zamanla(ana, t, 25)
        os.utime(ana, (son, son))
        self._isaretle(self.gecmis_sid, ana, t)

    def baslat(self):
        self.t0 = time.time()
        self._is = threading.Thread(target=self._dongu, name="demo", daemon=True)
        self._is.start()

    def _tik(self, simdi, hizli=False):
        self.sef.tik(simdi, hizli)
        for a in self._ajanlar:
            a.tik(simdi)
        if (not self.sef.ozet_yazildi and not self.sef.plan
                and all(a.bitti or a.son == "surer" for a in self._ajanlar)):
            self.sef.ozet_yazildi = True
            self.sef.metin("Tüm ajanlar tamamlandı; QA bulguları düzeltildi ve testler geçiyor.")

    def _dongu(self):
        while not self._dur.wait(0.25):
            try:
                self._tik(time.time())
            except OSError:
                pass

    def tamamla(self, en_cok=600):
        """Gerçek zaman beklemeden bütün senaryoyu hemen yazar (testler için)."""
        simdi = time.time() + 10_000
        for _ in range(en_cok):
            self._tik(simdi, hizli=True)
            if self.sef.ozet_yazildi:
                return True
            simdi += 10
            time.sleep(0.002)  # satır zamanları sıralı kalsın
        return False

    def durdur(self):
        self._dur.set()
