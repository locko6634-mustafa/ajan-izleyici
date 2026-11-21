import unittest

import yardimci as y  # noqa: F401  (sys.path ayarı)
from izleyici.baglanti import ajan_rolu, baglantilari_bul, katla


def z(m):
    return f"2026-11-21T10:{m:02d}:00.000Z"


def ajan(kimlik, aciklama, bas):
    """bas: dakika cinsinden başlangıç."""
    return {"id": kimlik, "aciklama": aciklama, "baslangic": z(bas)}


def yazma(**kimlikler):
    """yazma(y1=[1, 3]) -> {"y1": [zaman, zaman]} (dakika)."""
    return {k: [z(m) for m in v] for k, v in kimlikler.items()}


class BaglantiTest(unittest.TestCase):
    def test_qa_birden_cok_yazari_denetler(self):
        ajanlar = [ajan("y1", "Veri katmanı", 0), ajan("y2", "Arayüz", 1),
                   ajan("ok", "Log tarama", 2), ajan("qa", "Bağımsız QA denetimi", 10)]
        b = baglantilari_bul(ajanlar, yazma(y1=[3], y2=[5]))
        self.assertEqual(b, [{"kaynak": "qa", "hedef": "y1", "tur": "denetim"},
                             {"kaynak": "qa", "hedef": "y2", "tur": "denetim"}])

    def test_devam_ettirilen_yazar_qadan_sonra_da_yazsa_denetlenir(self):
        # yazar SendMessage ile devam ettirildi: bitisi QA'dan sonraya kaydı ama QA'dan önce yazması var
        ajanlar = [ajan("y1", "Sunucuyu yaz", 0), ajan("y2", "Arayüzü yaz", 1),
                   ajan("qa", "Bağımsız QA denetimi", 10)]
        b = baglantilari_bul(ajanlar, yazma(y1=[3, 14, 16], y2=[5]))
        self.assertEqual({x["hedef"] for x in b if x["tur"] == "denetim"}, {"y1", "y2"})

    def test_yalniz_qadan_sonra_yazan_denetlenmez(self):
        ajanlar = [ajan("y1", "Yazar", 0), ajan("qa", "QA denetimi", 10)]
        self.assertEqual(baglantilari_bul(ajanlar, yazma(y1=[12])), [])

    def test_duzeltme_son_qa_ya_baglanir(self):
        ajanlar = [ajan("y1", "Yazar", 0), ajan("qa1", "QA denetimi", 6),
                   ajan("qa2", "Bağımsız QA denetimi", 20), ajan("fix", "QA düzeltmeleri", 30)]
        b = baglantilari_bul(ajanlar, yazma(y1=[2, 25]))
        self.assertIn({"kaynak": "fix", "hedef": "qa2", "tur": "duzeltme"}, b)
        self.assertNotIn({"kaynak": "fix", "hedef": "qa1", "tur": "duzeltme"}, b)

    def test_duzeltme_qa_henuz_calisirken_de_baglanir(self):
        ajanlar = [ajan("qa", "QA denetimi", 6), ajan("fix", "Hataları düzelt", 9)]
        self.assertEqual(baglantilari_bul(ajanlar, {}),
                         [{"kaynak": "fix", "hedef": "qa", "tur": "duzeltme"}])

    def test_ikinci_qa_yalniz_ilk_qadan_sonra_yazanlari_denetler(self):
        ajanlar = [ajan("y1", "Yazar bir", 0), ajan("qa1", "QA denetimi", 6),
                   ajan("fix", "QA düzeltmeleri", 9), ajan("qa2", "Tekrar QA denetimi", 15)]
        b = baglantilari_bul(ajanlar, yazma(y1=[2], fix=[11]))
        self.assertIn({"kaynak": "qa1", "hedef": "y1", "tur": "denetim"}, b)
        self.assertIn({"kaynak": "qa2", "hedef": "fix", "tur": "denetim"}, b)
        self.assertNotIn({"kaynak": "qa2", "hedef": "y1", "tur": "denetim"}, b)

    def test_ikinci_qada_devam_eden_yazar_yeni_yazmayla_yeniden_denetlenir(self):
        ajanlar = [ajan("y1", "Yazar", 0), ajan("qa1", "QA denetimi", 6), ajan("qa2", "QA denetimi 2", 15)]
        b = baglantilari_bul(ajanlar, yazma(y1=[2, 10]))
        self.assertIn({"kaynak": "qa2", "hedef": "y1", "tur": "denetim"}, b)

    def test_eslesme_yok(self):
        ajanlar = [ajan("a", "Veri katmanı", 0), ajan("b", "Arayüz", 1)]
        self.assertEqual(baglantilari_bul(ajanlar, yazma(a=[2], b=[3])), [])

    def test_qa_yazan_yoksa_baglanti_yok(self):
        ajanlar = [ajan("a", "Tarama", 0), ajan("qa", "QA denetimi", 10)]
        self.assertEqual(baglantilari_bul(ajanlar, {}), [])

    def test_duzeltme_icin_qa_yoksa_baglanti_yok(self):
        ajanlar = [ajan("a", "Yazar", 0), ajan("fix", "Hataları düzelt", 6)]
        self.assertEqual(baglantilari_bul(ajanlar, yazma(a=[1])), [])

    def test_brief_dikkate_alinmaz(self):
        ajanlar = [ajan("a", "Yazar", 0), ajan("x", "Genel iş", 6)]
        self.assertEqual(baglantilari_bul(ajanlar, yazma(a=[1])), [])

    def test_turkce_buyuk_kucuk_harf(self):
        self.assertEqual(ajan_rolu("Bağımsız QA denetimi"), "qa")
        self.assertEqual(ajan_rolu("BAĞIMSIZ QA DENETİMİ"), "qa")
        self.assertEqual(ajan_rolu("QA düzeltmeleri"), "duzeltme")
        self.assertEqual(ajan_rolu("QA DÜZELTMELERİ"), "duzeltme")
        self.assertEqual(ajan_rolu("Hataları ONAR"), "duzeltme")
        self.assertEqual(ajan_rolu("Code review"), "qa")
        self.assertEqual(ajan_rolu("Veri katmanı"), None)
        self.assertEqual(katla("İĞNE Işık"), "igne isik")

    def test_qa_sozcugu_baska_kelimenin_icinde_eslesmez(self):
        self.assertIsNone(ajan_rolu("Aqua teması"))
        self.assertIsNone(ajan_rolu("Sonar entegrasyonu"))

    def test_baslangici_olmayan_ajan_yok_sayilir(self):
        ajanlar = [{"id": "a", "aciklama": "QA", "baslangic": None}]
        self.assertEqual(baglantilari_bul(ajanlar, set()), [])


if __name__ == "__main__":
    unittest.main()
