import json
import os
import time
import unittest

import yardimci as y
from izleyici.okuyucu import AjanOkuyucu, BAYATLIK_SN, adim_ozeti, model_ailesi

U = {"input_tokens": 10, "output_tokens": 20, "cache_read_input_tokens": 300,
     "cache_creation_input_tokens": 4}


class OkuyucuTest(y.GeciciTest):
    def kur(self, meta=None):
        mp, jp = self.ajan_dosyalari(meta=meta)
        return AjanOkuyucu(mp, jp), mp, jp

    def test_artimli_okuma_yarim_satir(self):
        o, mp, jp = self.kur()
        s1 = y.user_brief("Merhaba brief")
        s2 = y.asistan([y.arac("Read", {"file_path": "C:\\a\\b\\index.html"})], usage=U)
        jp.write_text(s1 + "\n" + s2[:40], encoding="utf-8")
        self.assertTrue(o.guncelle())
        self.assertEqual(o.ajan_dict()["aracSayisi"], 0)
        with open(jp, "a", encoding="utf-8") as f:
            f.write(s2[40:] + "\n")
        self.assertTrue(o.guncelle())
        d = o.ajan_dict()
        self.assertEqual(d["aracSayisi"], 1)
        self.assertEqual(d["sonAdimlar"][-1]["ozet"], "Read · index.html")
        self.assertEqual(o.detay_dict()["brief"], "Merhaba brief")

    def test_degismeyen_dosya_yeniden_okunmaz(self):
        o, mp, jp = self.kur()
        y.yaz(jp, [y.user_brief()])
        self.assertTrue(o.guncelle())
        self.assertFalse(o.guncelle())
        self.assertEqual(o._ofset, jp.stat().st_size)
        self.assertEqual(len(o.yeni_adimlar()), 0)
        y.yaz(jp, [y.asistan([{"type": "text", "text": "Selam"}])])
        self.assertTrue(o.guncelle())
        self.assertEqual(len(o.yeni_adimlar()), 1)
        self.assertEqual(o.yeni_adimlar(), [])

    def test_ayni_message_id_token_bir_kez(self):
        o, mp, jp = self.kur()
        y.yaz(jp, [
            y.user_brief(),
            y.asistan([{"type": "text", "text": "a"}], mid="m1", usage=U),
            y.asistan([y.arac("Grep", {"pattern": "foo"})], mid="m1", usage=U),
            y.asistan([{"type": "text", "text": "b"}], mid="m2", usage=U),
        ])
        o.guncelle()
        t = o.ajan_dict()["token"]
        self.assertEqual(t["girdi"], 20)
        self.assertEqual(t["cikti"], 40)
        self.assertEqual(t["onbellekOkuma"], 600)
        self.assertEqual(t["onbellekYazma"], 8)
        self.assertEqual(t["toplam"], 20 + 40 + 600 + 8)

    def test_bozuk_ve_buyuk_satirlar_atlanir(self):
        o, mp, jp = self.kur()
        buyuk = y.satir("api-request-blob", {"x": "a" * (2 * 1024 * 1024 + 10)})
        with open(jp, "w", encoding="utf-8") as f:
            f.write(y.user_brief("B") + "\n{bozuk json\n" + buyuk + "\n")
            f.write(y.satir("attachment", {"x": "a" * 20000}) + "\n")
            f.write(y.asistan([{"type": "text", "text": "Tamam"}], usage=U) + "\n")
        o.guncelle()
        d = o.ajan_dict()
        self.assertEqual(d["sonAdimlar"][-1]["ozet"], "Tamam")
        self.assertEqual(len(d["sonAdimlar"]), 1)

    def test_durum_kurallari(self):
        o, mp, jp = self.kur()
        y.yaz(jp, [y.user_brief(), y.asistan([{"type": "text", "text": "x"}], usage=U)])
        o.guncelle()
        self.assertEqual(o.durum(), "calisiyor")
        self.assertIsNone(o.ajan_dict()["bitis"])
        # bayat: finished yok, 30 dk değişmemiş
        self.assertEqual(o.durum(time.time() + BAYATLIK_SN + 60), "durduruldu")
        # bitti
        mp.write_text(json.dumps({"agentType": "Explore", "finished": True}), encoding="utf-8")
        o.guncelle()
        self.assertEqual(o.durum(), "bitti")
        self.assertIsNotNone(o.ajan_dict()["bitis"])
        # durduruldu
        mp.write_text(json.dumps({"stoppedByUser": True, "finished": True, "x": 1}), encoding="utf-8")
        os.utime(mp, (time.time() + 5, time.time() + 5))
        o.guncelle()
        self.assertEqual(o.durum(), "durduruldu")

    def test_hata_durumu(self):
        o, mp, jp = self.kur()
        y.yaz(jp, [y.user_brief(),
                   y.asistan([{"type": "text", "text": "API Error"}], mid="e", model="<synthetic>",
                             isApiErrorMessage=True)])
        o.guncelle()
        self.assertEqual(o.durum(), "hata")
        d = o.ajan_dict()
        self.assertIsNotNone(d["bitis"])
        self.assertEqual(d["model"], "sonnet")  # <synthetic> yok sayılır, meta.model'e düşer

    def test_adim_ozetleri_ve_sonuc(self):
        o, mp, jp = self.kur()
        y.yaz(jp, [
            y.user_brief(),
            y.asistan([y.arac("Bash", {"command": "git status", "description": "Durumu göster"}, "t1")], mid="1"),
            y.sonuc_satiri("t1", hata=True),
            y.asistan([y.arac("Bash", {"command": "x" * 200}, "t2")], mid="2"),
            y.asistan([y.arac("Grep", {"pattern": "def tara"}, "t3")], mid="3"),
            y.asistan([y.arac("Agent", {"description": "Alt iş"}, "t4")], mid="4"),
            y.asistan([y.arac("WebSearch", {"query": "q"}, "t5")], mid="5"),
            y.asistan([y.arac("SubagentHandback", {"message": "Rapor\nikinci satır"}, "t6")], mid="6"),
        ])
        o.guncelle()
        adimlar = o.detay_dict()["adimlar"]
        self.assertEqual(adimlar[0]["ozet"], "Bash · Durumu göster")
        self.assertTrue(adimlar[0]["hata"])
        self.assertEqual(adimlar[1]["ozet"], "Bash · " + "x" * 80)
        self.assertEqual(adimlar[2]["ozet"], "Grep · def tara")
        self.assertEqual(adimlar[3]["ozet"], "Agent · Alt iş")
        self.assertEqual(adimlar[4]["ozet"], "WebSearch")
        self.assertEqual(adimlar[5]["tur"], "sonuc")
        self.assertEqual(o.detay_dict()["sonuc"], "Rapor\nikinci satır")
        self.assertEqual(o.ajan_dict()["aracSayisi"], 5)

    def test_sonuc_handback_yoksa_son_metin(self):
        o, mp, jp = self.kur({"finished": True})
        y.yaz(jp, [y.user_brief(), y.asistan([{"type": "text", "text": "Son rapor"}], mid="1")])
        o.guncelle()
        self.assertEqual(o.detay_dict()["sonuc"], "Son rapor")

    def test_calisirken_sonuc_null(self):
        o, mp, jp = self.kur()
        y.yaz(jp, [y.user_brief(), y.asistan([{"type": "text", "text": "ara not"}], mid="1")])
        o.guncelle()
        self.assertIsNone(o.detay_dict()["sonuc"])

    def test_metin_adimi_ilk_satir_120(self):
        o, mp, jp = self.kur()
        y.yaz(jp, [y.user_brief(), y.asistan([{"type": "text", "text": "A" * 300 + "\nikinci"}])])
        o.guncelle()
        adim = o.ajan_dict()["sonAdimlar"][0]
        self.assertEqual(adim["ozet"], "A" * 120)
        self.assertEqual(adim["tur"], "metin")

    def test_son_adimlar_en_cok_10(self):
        o, mp, jp = self.kur()
        y.yaz(jp, [y.user_brief()] + [
            y.asistan([y.arac("Read", {"file_path": f"/a/d{i}.py"}, f"t{i}")], mid=f"m{i}")
            for i in range(15)])
        o.guncelle()
        self.assertEqual(len(o.ajan_dict()["sonAdimlar"]), 10)
        self.assertEqual(len(o.detay_dict()["adimlar"]), 15)

    def test_model_esleme(self):
        self.assertEqual(model_ailesi("claude-opus-5-5"), "opus")
        self.assertEqual(model_ailesi("claude-haiku-5-5"), "haiku")
        self.assertEqual(model_ailesi("claude-fable-5-2"), "fable")
        self.assertIsNone(model_ailesi("gpt-x"))
        o, mp, jp = self.kur({"model": "haiku"})
        o.guncelle()
        self.assertEqual(o.ajan_dict()["model"], "haiku")  # henüz mesaj yok -> meta
        y.yaz(jp, [y.user_brief(), y.asistan([{"type": "text", "text": "x"}], model="claude-opus-5-5")])
        o.guncelle()
        d = o.ajan_dict()
        self.assertEqual((d["model"], d["modelTam"]), ("opus", "claude-opus-5-5"))
        mp2, jp2 = self.ajan_dosyalari(aid="a2", meta={"model": "bilinmez"})
        o2 = AjanOkuyucu(mp2, jp2)
        o2.guncelle()
        self.assertEqual(o2.ajan_dict()["model"], "diger")
        self.assertIsNone(o2.ajan_dict()["modelTam"])

    def test_adim_ozeti_fonksiyonu(self):
        self.assertEqual(adim_ozeti("Edit", {"file_path": "C:/x/y/z.py"}), "Edit · z.py")
        self.assertEqual(adim_ozeti("Write", {}), "Write")

    def test_adim_tavani_arac_adim_haritasini_da_kirpar(self):
        import izleyici.okuyucu as ok
        eski = ok.ADIM_TAVAN
        ok.ADIM_TAVAN = 20
        self.addCleanup(setattr, ok, "ADIM_TAVAN", eski)
        o, mp, jp = self.kur()
        y.yaz(jp, [y.user_brief()] + [
            y.asistan([y.arac("Read", {"file_path": f"/a/d{i}.py"}, f"t{i}")], mid=f"m{i}")
            for i in range(200)])
        o.guncelle()
        self.assertLessEqual(len(o._adimlar), 20)
        self.assertLessEqual(len(o._arac_adim), len(o._adimlar))
        # kırpılmış adıma ait geç gelen sonuç hata vermez; kalan adım hâlâ işaretlenir
        y.yaz(jp, [y.sonuc_satiri("t0", hata=True), y.sonuc_satiri("t199", hata=True)])
        o.guncelle()
        self.assertTrue(o._adimlar[-1]["hata"])

    def test_meta_alanlari(self):
        o, mp, jp = self.kur({"agentType": "Explore", "description": "D", "toolUseId": "tu",
                              "worktreeBranch": "dal-1"})
        y.yaz(jp, [y.user_brief()])
        o.guncelle()
        d = o.ajan_dict()
        self.assertEqual((d["tur"], d["aciklama"], d["toolUseId"], d["worktreeDali"]),
                         ("Explore", "D", "tu", "dal-1"))
        self.assertEqual(d["id"], "a1")
        self.assertEqual(d["oturum"], "sid1")


if __name__ == "__main__":
    unittest.main()
