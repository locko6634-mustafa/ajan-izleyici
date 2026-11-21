import os
import shutil
import time
import unittest

import yardimci as y
from izleyici.demo import AJANLAR, Demo, eskileri_temizle
from izleyici.depo import Depo
from izleyici.okuyucu import SEF_ID


class DemoTemizlikTest(y.GeciciTest):
    def test_eski_klasorler_silinir_yeniler_kalir(self):
        eski = self.tmp / "ajan-izleyici-demo-eski"
        yeni = self.tmp / "ajan-izleyici-demo-yeni"
        baska = self.tmp / "baska-klasor"
        for d in (eski, yeni, baska):
            d.mkdir()
        t = time.time() - 2 * 3600
        os.utime(eski, (t, t))
        os.utime(baska, (t, t))
        silinen = eskileri_temizle(self.tmp)
        self.assertEqual(silinen, ["ajan-izleyici-demo-eski"])
        self.assertFalse(eski.exists())
        self.assertTrue(yeni.exists())
        self.assertTrue(baska.exists())

    def test_demo_kendi_temel_klasorunu_olusturur(self):
        import tempfile
        import shutil
        d = Demo()
        try:
            self.assertTrue(d.kok.is_dir())
            self.assertTrue(d.isaret_dosyasi.exists())
            self.assertTrue(str(d.temel).startswith(tempfile.gettempdir()))
        finally:
            shutil.rmtree(d.temel, ignore_errors=True)


class DemoSenaryoTest(y.GeciciTest):
    """Demo, arayüzün test edebileceği v2 verisini üretir (şef, ayrıntı, çakışma, bağlantı)."""

    @classmethod
    def setUpClass(cls):
        cls.demo = Demo()
        cls.demo.tamamla()
        cls.depo = Depo(cls.demo.kok, cls.demo.isaret_dosyasi)
        cls.depo.tara(tam=True)
        cls.oturum = cls.depo.oturum(cls.demo.sid)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.demo.temel, ignore_errors=True)

    def ajan(self, aciklama):
        return next(a for a in self.oturum["ajanlar"] if a["aciklama"] == aciklama)

    def test_sef_adimlari(self):
        sef = self.depo.ajan(self.demo.sid, SEF_ID)
        araclar = {a["arac"] for a in sef["adimlar"]}
        self.assertTrue({"Read", "Bash", "Agent"} <= araclar)
        agent_adimlari = [a for a in sef["adimlar"] if a["arac"] == "Agent"]
        self.assertEqual(len(agent_adimlari), len(AJANLAR))
        self.assertEqual(self.oturum["sef"]["modelTam"], "claude-opus-5-5")
        # ana dosyaya sızan isSidechain=true satırı şef adımı olmamalı
        self.assertNotIn("index.html", " ".join(a["ozet"] for a in sef["adimlar"]))

    def test_baglantilar_qa_ve_duzeltme(self):
        qa, fix = self.ajan("Bağımsız QA denetimi")["id"], self.ajan("QA düzeltmeleri")["id"]
        yazarlar = {self.ajan("Mimari ve sözleşme analizi")["id"], self.ajan("Veri katmanı testleri")["id"]}
        b = self.oturum["baglantilar"]
        self.assertEqual({x["hedef"] for x in b if x["tur"] == "denetim" and x["kaynak"] == qa}, yazarlar)
        self.assertIn({"kaynak": fix, "hedef": qa, "tur": "duzeltme"}, b)

    def test_cakisma_ve_dosyalar(self):
        liste = self.depo.dosyalar(self.demo.sid)
        depo_py = next(f for f in liste if f["yol"].endswith("izleyici/depo.py"))
        self.assertTrue(depo_py["cakisma"])
        self.assertGreaterEqual(len(depo_py["yazanlar"]), 2)
        self.assertTrue(liste[0]["yazanlar"])  # yazılanlar önce

    def test_ayrintilar(self):
        veri = self.ajan("Veri katmanı testleri")
        adimlar = self.depo.ajan(self.demo.sid, veri["id"])["adimlar"]
        edit = next(a for a in adimlar if a["arac"] == "Edit")
        d = self.depo.adim(self.demo.sid, veri["id"], edit["id"])
        self.assertIn("\n", d["fark"][0]["eski"])
        self.assertNotEqual(d["fark"][0]["eski"], d["fark"][0]["yeni"])
        yaz = next(a for a in adimlar if a["arac"] == "Write")
        self.assertIsNone(self.depo.adim(self.demo.sid, veri["id"], yaz["id"])["fark"][0]["eski"])
        hatali = [a for a in adimlar if a["hata"]]
        self.assertTrue(hatali)
        self.assertIn("Traceback", self.depo.adim(self.demo.sid, veri["id"], hatali[0]["id"])["cikti"])
        uzun = self.ajan("Log dosyalarını tarama")
        ilk = self.depo.ajan(self.demo.sid, uzun["id"])["adimlar"][0]
        cikti = self.depo.adim(self.demo.sid, uzun["id"], ilk["id"])["cikti"]
        self.assertGreaterEqual(cikti.count("\n"), 2900)

    def test_kayit_sirali(self):
        k = self.depo.kayit(self.demo.sid)
        zamanlar = [e["zaman"] for e in k["olaylar"]]
        self.assertEqual(zamanlar, sorted(zamanlar))
        self.assertIn(SEF_ID, {e["ajan"] for e in k["olaylar"]})


if __name__ == "__main__":
    unittest.main()
