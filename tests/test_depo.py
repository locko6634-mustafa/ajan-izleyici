import json
import os
import time
import unittest

import yardimci as y
from izleyici.depo import Depo, proje_adi

U = {"input_tokens": 1, "output_tokens": 2, "cache_read_input_tokens": 3, "cache_creation_input_tokens": 4}


class ProjeAdiTest(unittest.TestCase):
    def test_slug(self):
        self.assertEqual(proje_adi("C--Users-Mustafa-Desktop-Vault"), "Vault")
        self.assertEqual(proje_adi("C--Users-Mustafa-Desktop-Mustafa-Ayverdi-Blog"), "Mustafa-Ayverdi-Blog")
        self.assertEqual(proje_adi("C--Users-Mustafa-Desktop-a-Desktop-Proje"), "Proje")
        self.assertEqual(proje_adi("C--Users-Mustafa-Belgeler"), "Belgeler")
        self.assertEqual(proje_adi(""), "")


class DepoTest(y.GeciciTest):
    def setUp(self):
        super().setUp()
        self.kok = self.tmp / "projects"
        self.isaret = self.tmp / "oturumlar.jsonl"

    def depo(self):
        return Depo(self.kok, self.isaret)

    def isaretle(self, sid, **ek):
        k = {"session_id": sid, "zaman": y.iso(), "cwd": "c", "transcript_path": "", "skill": "orkestrasyon-sefi"}
        k.update(ek)
        y.yaz(self.isaret, [json.dumps(k)])

    def eski_yap(self, sid, slug="C--Users-Mustafa-Desktop-Vault", gun=3):
        t = time.time() - gun * 86400
        for p in (self.kok / slug / sid / "subagents").iterdir():
            os.utime(p, (t, t))
        os.utime(self.kok / slug / sid / "subagents", (t, t))

    def test_son_24_saat_ve_isaret_kurali(self):
        # taze, işaretsiz -> listelenir (orkestrasyon False)
        mp, jp = self.ajan_dosyalari(sid="taze")
        y.yaz(jp, [y.user_brief()])
        # eski, işaretsiz -> listelenmez
        mp, jp = self.ajan_dosyalari(sid="eski")
        y.yaz(jp, [y.user_brief()])
        self.eski_yap("eski")
        # eski ama işaretli -> listelenir
        mp, jp = self.ajan_dosyalari(sid="gecmis")
        y.yaz(jp, [y.user_brief(ts=y.iso(time.time() - 3 * 86400))])
        self.eski_yap("gecmis")
        self.isaretle("gecmis")
        # işaretli ama klasörü yok -> atlanır
        self.isaretle("silinmis")
        d = self.depo()
        d.tara()
        liste = {o["id"]: o for o in d.oturumlar()}
        self.assertEqual(set(liste), {"taze", "gecmis"})
        self.assertFalse(liste["taze"]["orkestrasyon"])
        self.assertTrue(liste["gecmis"]["orkestrasyon"])
        self.assertEqual(liste["taze"]["proje"], "Vault")
        # en son etkinlik önce
        self.assertEqual([o["id"] for o in d.oturumlar()][0], "taze")

    def test_baslik_dosyasi(self):
        mp, jp = self.ajan_dosyalari(sid="abcdef123456")
        y.yaz(jp, [y.user_brief()])
        d = self.depo()
        d.tara()
        self.assertEqual(d.oturumlar()[0]["baslik"], "Vault abcdef12")
        (self.kok / "C--Users-Mustafa-Desktop-Vault" / "abcdef123456" / "custom-title.json").write_text(
            json.dumps({"customTitle": "Özel başlık"}, ensure_ascii=False), encoding="utf-8")
        d.tara()
        self.assertEqual(d.oturumlar()[0]["baslik"], "Özel başlık")

    def test_olay_uretimi(self):
        mp, jp = self.ajan_dosyalari(sid="s1")
        y.yaz(jp, [y.user_brief()])
        d = self.depo()
        ilk = d.tara()
        self.assertEqual([e[0] for e in ilk], ["oturumlar"])
        self.assertEqual(d.tara(), [])  # değişiklik yok -> olay yok
        y.yaz(jp, [y.asistan([y.arac("Read", {"file_path": "/x/a.py"})], usage=U)])
        olaylar = d.tara()
        adlar = [e[0] for e in olaylar]
        self.assertIn("ajan", adlar)
        self.assertIn("adim", adlar)
        self.assertIn("oturumlar", adlar)
        adim = [e[1] for e in olaylar if e[0] == "adim"][0]
        self.assertEqual(adim["oturum"], "s1")
        self.assertEqual(adim["ajan"], "a1")
        self.assertEqual(adim["adim"]["ozet"], "Read · a.py")
        ajan = [e[1] for e in olaylar if e[0] == "ajan"][0]
        self.assertEqual(ajan["token"]["toplam"], 10)
        self.assertEqual(ajan["aracSayisi"], 1)

    def test_yeni_ajan_ve_bitis_olayi(self):
        mp, jp = self.ajan_dosyalari(sid="s1")
        y.yaz(jp, [y.user_brief()])
        d = self.depo()
        d.tara()
        mp2, jp2 = self.ajan_dosyalari(aid="a2", sid="s1")
        y.yaz(jp2, [y.user_brief("ikinci")])
        olaylar = d.tara()
        self.assertTrue(any(e[0] == "ajan" and e[1]["id"] == "a2" for e in olaylar))
        o = d.oturum("s1")
        self.assertEqual(o["toplamAjan"], 2)
        self.assertEqual(o["calisanAjan"], 2)
        self.assertEqual([a["id"] for a in o["ajanlar"]], ["a1", "a2"] if o["ajanlar"][0]["baslangic"] <= o["ajanlar"][1]["baslangic"] else ["a2", "a1"])
        mp.write_text(json.dumps({"agentType": "x", "finished": True}), encoding="utf-8")
        olaylar = d.tara()
        bitenler = [e[1] for e in olaylar if e[0] == "ajan" and e[1]["id"] == "a1"]
        self.assertEqual(bitenler[0]["durum"], "bitti")
        self.assertEqual(d.oturum("s1")["calisanAjan"], 1)

    def test_degismeyen_dosya_yeniden_okunmaz(self):
        mp, jp = self.ajan_dosyalari(sid="s1")
        y.yaz(jp, [y.user_brief()])
        d = self.depo()
        d.tara()
        okuyucu = d._oturumlar["s1"].ajanlar["a1"].okuyucu
        sayac = []
        orijinal = okuyucu.guncelle
        okuyucu.guncelle = lambda: (sayac.append(1), orijinal())[1]
        d.tara(tam=True)
        d.tara(tam=True)
        self.assertEqual(sayac, [])
        y.yaz(jp, [y.asistan([{"type": "text", "text": "x"}])])
        d.tara()
        self.assertEqual(len(sayac), 1)

    def test_bitmis_eski_oturum_bellekten_bosalir_ve_yeniden_okunur(self):
        mp, jp = self.ajan_dosyalari(sid="s1", meta={"agentType": "x", "finished": True, "model": "opus"})
        y.yaz(jp, [y.user_brief("Brief Y"),
                   y.asistan([y.arac("Read", {"file_path": "/a/z.py"})], usage=U),
                   y.asistan([{"type": "text", "text": "bitti"}], mid="m2", usage=U)])
        t = time.time() - 2 * 3600
        for yol in (mp, jp):
            os.utime(yol, (t, t))
        d = self.depo()
        d.tara()
        k = d._oturumlar["s1"].ajanlar["a1"]  # ilk tarama tam tarama: okundu, hemen boşaltıldı
        d.tara(tam=True)
        self.assertIsNone(k.okuyucu)  # 1 saattir değişmemiş + bitmiş -> boşaltıldı
        # liste bilgisi (token, sayaçlar) boşaltmadan etkilenmez
        o = d.oturumlar()[0]
        self.assertEqual(o["toplamAjan"], 1)
        self.assertEqual(o["token"]["toplam"], 20)
        self.assertEqual(d.tara(), [])
        # oturum ve ajan detayı istenince yeniden okunur
        det = d.oturum("s1")
        self.assertEqual(det["ajanlar"][0]["aracSayisi"], 1)
        self.assertIsNotNone(k.okuyucu)
        d.tara(tam=True)
        self.assertIsNone(k.okuyucu)
        a = d.ajan("s1", "a1")
        self.assertEqual(a["brief"], "Brief Y")
        self.assertEqual(len(a["adimlar"]), 2)
        self.assertEqual(a["sonuc"], "bitti")

    def test_calisan_ajan_bosaltilmaz(self):
        mp, jp = self.ajan_dosyalari(sid="s1")
        y.yaz(jp, [y.user_brief()])
        d = self.depo()
        d.tara()
        k = d._oturumlar["s1"].ajanlar["a1"]
        k.mtime = time.time() - 5 * 3600
        d.tara(tam=True)
        self.assertIsNotNone(k.okuyucu)

    def test_detay_ve_bilinmeyen(self):
        mp, jp = self.ajan_dosyalari(sid="s1")
        y.yaz(jp, [y.user_brief("Brief X"), y.asistan([y.arac("Glob", {"pattern": "*.py"})])])
        d = self.depo()
        d.tara()
        det = d.ajan("s1", "a1")
        self.assertEqual(det["brief"], "Brief X")
        self.assertEqual(len(det["adimlar"]), 1)
        self.assertIsNone(d.ajan("s1", "yok"))
        self.assertIsNone(d.oturum("yok"))

    def test_isaret_ipucuyla_taze_oturum(self):
        # işaretli oturum işaretleme sonrası görünür (transcript_path ipucu), alt ajan olmasa bile
        sid = "yeni1"
        dizin = self.kok / "C--Users-Mustafa-Desktop-Vault" / sid
        dizin.mkdir(parents=True)
        d = self.depo()
        d.tara()
        self.assertEqual(d.oturumlar(), [])
        self.isaretle(sid, transcript_path=str(dizin.parent / f"{sid}.jsonl"))
        d.tara()
        liste = d.oturumlar()
        self.assertEqual([o["id"] for o in liste], [sid])
        self.assertEqual(liste[0]["toplamAjan"], 0)


if __name__ == "__main__":
    unittest.main()
