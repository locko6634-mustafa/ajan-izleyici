import json
import os
import time
import unittest

import yardimci as y
from izleyici import depo as depo_modulu
from izleyici.depo import Depo
from izleyici.okuyucu import (CIKTI_MAKS, MAKS_SATIR, SEF_ID, AjanOkuyucu, SefOkuyucu,
                              adim_dosyasi, adim_farki, sonuc_metni)


class AdimOfsetTest(y.GeciciTest):
    def okuyucu(self, satirlar):
        mp, jp = self.ajan_dosyalari()
        y.yaz(jp, satirlar)
        o = AjanOkuyucu(mp, jp)
        o.guncelle()
        return o, jp

    def test_adim_id_ve_dosya_alani(self):
        o, _ = self.okuyucu([
            y.user_brief(),
            y.asistan([{"type": "text", "text": "Başlıyorum"},
                       y.arac("Read", {"file_path": "C:\\a\\b.py"}, "r1"),
                       y.arac("Edit", {"file_path": "/a/c.py", "old_string": "x", "new_string": "y"}, "e1"),
                       y.arac("Bash", {"command": "ls"}, "b1")]),
        ])
        d = o.detay_dict()["adimlar"]
        self.assertEqual([a["id"] for a in d][1:], ["r1", "e1", "b1"])
        self.assertTrue(d[0]["id"].endswith(":0"))
        self.assertIsNone(d[0]["dosya"])
        self.assertEqual(d[1]["dosya"], {"yol": "C:\\a\\b.py", "islem": "okuma"})
        self.assertEqual(d[2]["dosya"], {"yol": "/a/c.py", "islem": "yazma"})
        self.assertIsNone(d[3]["dosya"])
        self.assertTrue(o.yazma_var())

    def test_ofsetler_tool_use_ve_tool_result_satirini_gosterir(self):
        o, jp = self.okuyucu([
            y.user_brief("Türkçe brief ğüşiöç"),
            y.asistan([y.arac("Bash", {"command": "echo çıktı"}, "b1")]),
            y.sonuc_satiri("b1", icerik="çok\nsatırlı\nçıktı"),
        ])
        tu, tr = o._adim_konum["b1"]
        ham = jp.read_bytes()
        self.assertIn(b'"tool_use"', ham[tu:].split(b"\n", 1)[0])
        self.assertIn(b'"tool_result"', ham[tr:].split(b"\n", 1)[0])
        d = o.adim_detay("b1")
        self.assertEqual(d["girdi"], {"command": "echo çıktı"})
        self.assertEqual(d["cikti"], "çok\nsatırlı\nçıktı")
        self.assertFalse(d["ciktiKesildi"])
        self.assertFalse(d["hata"])
        self.assertEqual(d["arac"], "Bash")
        self.assertEqual(d["fark"], [])

    def test_ofsetler_artimli_ve_yarim_satirda_dogru(self):
        mp, jp = self.ajan_dosyalari()
        y.yaz(jp, [y.user_brief(), y.asistan([y.arac("Read", {"file_path": "/a.py"}, "r1")])])
        o = AjanOkuyucu(mp, jp)
        o.guncelle()
        satir = y.sonuc_satiri("r1", icerik="içerik")
        yarim = satir[:30]
        with open(jp, "a", encoding="utf-8", newline="\n") as f:
            f.write(yarim)
        o.guncelle()
        self.assertIsNone(o.adim_detay("r1")["cikti"])  # sonuç satırı henüz tamamlanmadı
        with open(jp, "a", encoding="utf-8", newline="\n") as f:
            f.write(satir[30:] + "\n")
            f.write(y.asistan([y.arac("Bash", {"command": "ls"}, "b2")], mid="m2") + "\n")
        o.guncelle()
        self.assertEqual(o.adim_detay("r1")["cikti"], "içerik")
        self.assertEqual(o.adim_detay("b2")["girdi"], {"command": "ls"})

    def test_buyuk_satir_atlaninca_sonraki_ofsetler_kaymaz(self):
        dev = y.satir("user", {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "zz", "content": "q" * (MAKS_SATIR + 10)}]})
        o, _ = self.okuyucu([y.user_brief(), dev,
                             y.asistan([y.arac("Grep", {"pattern": "p"}, "g1")], mid="m3"),
                             y.sonuc_satiri("g1", icerik="bulundu")])
        self.assertEqual(o.adim_detay("g1")["cikti"], "bulundu")

    def test_hata_ve_liste_icerik(self):
        o, _ = self.okuyucu([
            y.user_brief(), y.asistan([y.arac("Bash", {"command": "x"}, "b1")]),
            y.satir("user", {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": "b1", "is_error": True,
                 "content": [{"type": "text", "text": "ilk"}, {"type": "image", "source": {}},
                             {"type": "text", "text": "son"}]}]}),
        ])
        d = o.adim_detay("b1")
        self.assertTrue(d["hata"])
        self.assertEqual(d["cikti"], "ilk\n[görsel]\nson")

    def test_cikti_200000_karakterde_kesilir(self):
        o, _ = self.okuyucu([y.user_brief(), y.asistan([y.arac("Bash", {"command": "x"}, "b1")]),
                             y.sonuc_satiri("b1", icerik="a" * (CIKTI_MAKS + 500))])
        d = o.adim_detay("b1")
        self.assertEqual(len(d["cikti"]), CIKTI_MAKS)
        self.assertTrue(d["ciktiKesildi"])

    def test_fark_edit_multiedit_write(self):
        o, _ = self.okuyucu([
            y.user_brief(),
            y.asistan([y.arac("Edit", {"file_path": "/a.py", "old_string": "x = 1", "new_string": "x = 2"}, "e1")]),
            y.asistan([y.arac("MultiEdit", {"file_path": "/b.py", "edits": [
                {"old_string": "a", "new_string": "b"}, {"old_string": "c", "new_string": "d"}]}, "m1")], mid="m2"),
            y.asistan([y.arac("Write", {"file_path": "/c.py", "content": "print(1)\n"}, "w1")], mid="m3"),
            y.asistan([y.arac("Glob", {"pattern": "*.py"}, "g1")], mid="m4"),
        ])
        self.assertEqual(o.adim_detay("e1")["fark"], [{"dosya": "/a.py", "eski": "x = 1", "yeni": "x = 2"}])
        self.assertEqual(o.adim_detay("m1")["fark"], [{"dosya": "/b.py", "eski": "a", "yeni": "b"},
                                                      {"dosya": "/b.py", "eski": "c", "yeni": "d"}])
        self.assertEqual(o.adim_detay("w1")["fark"], [{"dosya": "/c.py", "eski": None, "yeni": "print(1)\n"}])
        self.assertEqual(o.adim_detay("g1")["fark"], [])
        self.assertIsNone(o.adim_detay("yok"))

    def test_metin_adimi_ayrintisi(self):
        o, _ = self.okuyucu([y.user_brief(), y.asistan([{"type": "text", "text": "ilk\nikinci satır"}])])
        adim = o.detay_dict()["adimlar"][0]
        d = o.adim_detay(adim["id"])
        self.assertEqual(d["cikti"], "ilk\nikinci satır")
        self.assertIsNone(d["girdi"])

    def test_w4_kimlik_ve_yazma_yapilari_sinirli_toplam_korunur(self):
        import izleyici.okuyucu as ok
        eski = ok.ADIM_TAVAN
        ok.ADIM_TAVAN = 10
        try:
            usage = {"input_tokens": 1, "output_tokens": 2, "cache_read_input_tokens": 0,
                     "cache_creation_input_tokens": 0}
            satirlar = [y.user_brief()]
            for i in range(100):
                satirlar.append(y.asistan([y.arac("Write", {"file_path": f"/f{i}", "content": "x"}, f"t{i}")],
                                          mid=f"m{i}", usage=usage))
            o, _ = self.okuyucu(satirlar)
        finally:
            ok.ADIM_TAVAN = eski
        self.assertLessEqual(len(o._tool_idleri), 20)
        self.assertLessEqual(len(o._usage), 20)
        self.assertLessEqual(len(o._yazma_zamanlari), 10)
        self.assertEqual(o.token()["girdi"], 100)  # kırpılan kimliklerin toplamı kaybolmaz
        self.assertEqual(o.token()["cikti"], 200)
        self.assertEqual(o.ajan_dict()["aracSayisi"], 100)

    def test_detay_son_n(self):
        o, _ = self.okuyucu([y.user_brief()] + [
            y.asistan([y.arac("Read", {"file_path": f"/f{i}"}, f"t{i}")], mid=f"m{i}") for i in range(5)])
        self.assertEqual(len(o.detay_dict()["adimlar"]), 5)
        self.assertEqual([a["id"] for a in o.detay_dict(son=2)["adimlar"]], ["t3", "t4"])
        self.assertEqual(o.detay_dict(son=0)["adimlar"], [])
        self.assertEqual(len(o.detay_dict(son=99)["adimlar"]), 5)

    def test_dosya_yardimcilari(self):
        self.assertIsNone(adim_dosyasi("Grep", {"path": "/x"}))
        self.assertIsNone(adim_dosyasi("Read", {}))
        self.assertEqual(adim_dosyasi("NotebookEdit", {"notebook_path": "/n.ipynb"}),
                         {"yol": "/n.ipynb", "islem": "yazma"})
        self.assertEqual(adim_farki("NotebookEdit", {"notebook_path": "/n.ipynb"}), [])
        self.assertEqual(sonuc_metni(None), None)

    def test_adim_tavani_konumlari_da_kirpar(self):
        import izleyici.okuyucu as ok
        eski = ok.ADIM_TAVAN
        ok.ADIM_TAVAN = 20
        try:
            satirlar = [y.user_brief()]
            for i in range(60):
                satirlar.append(y.asistan([y.arac("Read", {"file_path": f"/f{i}"}, f"t{i}")], mid=f"m{i}"))
            o, _ = self.okuyucu(satirlar)
        finally:
            ok.ADIM_TAVAN = eski
        self.assertLessEqual(len(o._adim_konum), len(o._adimlar))
        self.assertIsNone(o.adim_detay("t0"))
        self.assertIsNotNone(o.adim_detay("t59"))


class SefOkuyucuTest(y.GeciciTest):
    def ana(self, satirlar, sid="sid1"):
        yol = self.tmp / f"{sid}.jsonl"
        y.yaz(yol, satirlar)
        return yol

    def test_yalniz_sidechain_olmayan_satirlar(self):
        yol = self.ana([
            y.satir("user", {"role": "user", "content": "Merhaba şef"}, isSidechain=False),
            y.asistan([y.arac("Read", {"file_path": "/a.py"}, "r1")], isSidechain=False, model="claude-opus-5-5"),
            y.asistan([y.arac("Bash", {"command": "yan"}, "yan1")], mid="m2", isSidechain=True),
            y.asistan([y.arac("Agent", {"description": "Alt iş", "prompt": "p"}, "ag1")], mid="m3",
                      isSidechain=False, model="claude-opus-5-5"),
        ])
        o = SefOkuyucu(yol)
        o.guncelle()
        d = o.detay_dict()
        self.assertEqual(d["id"], SEF_ID)
        self.assertEqual(d["oturum"], "sid1")
        self.assertEqual(d["aciklama"], "Şef")
        self.assertEqual(d["tur"], "sef")
        self.assertEqual(d["model"], "opus")
        self.assertEqual(d["modelTam"], "claude-opus-5-5")
        self.assertEqual(d["brief"], "")
        self.assertEqual([a["ozet"] for a in d["adimlar"]], ["Read · a.py", "Agent · Alt iş"])
        self.assertEqual(o.adim_detay("r1")["girdi"], {"file_path": "/a.py"})
        self.assertIsNone(o.adim_detay("yan1"))

    def test_buyuk_satir_json_ayristirilmadan_atlanir(self):
        dev = y.satir("user", {"role": "user", "content": "x" * (MAKS_SATIR + 1)}, isSidechain=False)
        yol = self.ana([y.asistan([y.arac("Read", {"file_path": "/a"}, "r1")], isSidechain=False),
                        dev,
                        y.asistan([y.arac("Read", {"file_path": "/b"}, "r2")], mid="m2", isSidechain=False)])
        o = SefOkuyucu(yol)
        cagri = []
        orijinal = json.loads
        import izleyici.okuyucu as ok
        ok.json.loads = lambda s, *a, **k: (cagri.append(len(s)), orijinal(s, *a, **k))[1]
        try:
            o.guncelle()
        finally:
            ok.json.loads = orijinal
        self.assertEqual([a["id"] for a in o.detay_dict()["adimlar"]], ["r1", "r2"])
        self.assertTrue(all(n <= MAKS_SATIR for n in cagri))

    def test_durum_2_dakika_kurali(self):
        yol = self.ana([y.asistan([y.arac("Read", {"file_path": "/a"}, "r1")], isSidechain=False)])
        o = SefOkuyucu(yol)
        o.guncelle()
        simdi = os.stat(yol).st_mtime
        self.assertEqual(o.durum(simdi + 100), "calisiyor")
        self.assertEqual(o.durum(simdi + 121), "bitti")
        self.assertEqual(o.ajan_dict(simdi + 500)["durum"], "bitti")

    def test_eksik_dosya_bos_sef(self):
        o = SefOkuyucu(self.tmp / "yok.jsonl")
        o.guncelle()
        d = o.detay_dict()
        self.assertEqual(d["adimlar"], [])
        self.assertEqual(d["durum"], "bitti")


class DepoV2Test(y.GeciciTest):
    def kur(self, sid="s1"):
        self.kok = self.tmp / "projects"
        self.slug = "C--Users-Mustafa-Desktop-Vault"
        self.ana_yol = self.kok / self.slug / f"{sid}.jsonl"
        self.ana_yol.parent.mkdir(parents=True, exist_ok=True)
        return sid

    def ajan(self, sid, aid, aciklama, satirlar, meta_ek=None, brief="Brief", brief_ts=None):
        meta = {"agentType": "general-purpose", "description": aciklama, "model": "sonnet",
                "toolUseId": "toolu_" + aid}
        meta.update(meta_ek or {})
        mp, jp = self.ajan_dosyalari(aid=aid, sid=sid, meta=meta, kok=self.kok)
        y.yaz(jp, [y.user_brief(brief, ts=brief_ts)] + satirlar)
        return mp, jp

    def test_oturum_sef_ve_baglantilar(self):
        sid = self.kur()
        y.yaz(self.ana_yol, [
            y.asistan([y.arac("Agent", {"description": "Yazar"}, "ag1")], isSidechain=False, model="claude-opus-5-5"),
        ])
        self.ajan(sid, "w1", "Yazar", [
            y.asistan([y.arac("Edit", {"file_path": "/x.py", "old_string": "a", "new_string": "b"}, "e1")]),
        ], meta_ek={"finished": True})
        time.sleep(0.02)
        self.ajan(sid, "q1", "Bağımsız QA denetimi", [
            y.asistan([y.arac("Read", {"file_path": "/x.py"}, "r1")]),
        ], meta_ek={"finished": True}, brief="Bağımsız QA denetimi yap")
        d = Depo(self.kok, self.tmp / "oturumlar.jsonl")
        d.tara(tam=True)
        o = d.oturum(sid)
        self.assertEqual(o["sef"]["id"], SEF_ID)
        self.assertEqual(o["sef"]["modelTam"], "claude-opus-5-5")
        self.assertEqual(o["sef"]["aracSayisi"], 1)
        self.assertEqual(o["toplamAjan"], 2)  # şef ajan sayısına katılmaz
        self.assertEqual(o["baglantilar"], [{"kaynak": "q1", "hedef": "w1", "tur": "denetim"}])
        self.assertEqual(d.ajan(sid, SEF_ID)["adimlar"][0]["id"], "ag1")
        self.assertEqual(d.adim(sid, SEF_ID, "ag1")["girdi"], {"description": "Yazar"})

    def test_devam_ettirilen_yazar_qadan_sonra_yazsa_da_baglanir(self):
        sid = self.kur()
        t = 1_700_000_000
        self.ajan(sid, "w1", "Sunucuyu yaz", [
            y.asistan([y.arac("Edit", {"file_path": "/x.py", "old_string": "a", "new_string": "b"}, "e1")],
                      ts=y.iso(t + 10)),
            # QA başladıktan sonra aynı kimlikle devam ettirildi
            y.asistan([y.arac("Edit", {"file_path": "/x.py", "old_string": "b", "new_string": "c"}, "e2")],
                      mid="m2", ts=y.iso(t + 100)),
        ], brief_ts=y.iso(t), meta_ek={"finished": True})
        self.ajan(sid, "q1", "Bağımsız QA denetimi", [
            y.asistan([y.arac("Read", {"file_path": "/x.py"}, "r1")], ts=y.iso(t + 60)),
        ], brief_ts=y.iso(t + 50), meta_ek={"finished": True}, brief="Bağımsız QA denetimi")
        d = Depo(self.kok, self.tmp / "oturumlar.jsonl")
        d.tara(tam=True)
        self.assertEqual(d.oturum(sid)["baglantilar"], [{"kaynak": "q1", "hedef": "w1", "tur": "denetim"}])

    def test_e1_bosaltilan_ajan_istekle_yeniden_kurulunca_eski_adimlar_yayinlanmaz(self):
        sid = self.kur()
        mp, jp = self.ajan(sid, "a1", "Ajan", [
            y.asistan([y.arac("Read", {"file_path": "/f"}, "t1")]),
            y.asistan([y.arac("Bash", {"command": "ls"}, "t2")], mid="m2")], meta_ek={"finished": True})
        eski = time.time() - 2 * 3600
        for yol in (mp, jp):
            os.utime(yol, (eski, eski))
        d = Depo(self.kok, self.tmp / "oturumlar.jsonl")
        d.tara(tam=True)
        d.tara(tam=True)
        k = d._oturumlar[sid].ajanlar["a1"]
        self.assertIsNone(k.okuyucu)
        self.assertEqual(d.oturum(sid)["ajanlar"][0]["aracSayisi"], 2)  # istekle yeniden kuruldu
        olaylar = d.tara(tam=True)
        self.assertEqual([o for o, v in olaylar if o == "adim"], [])

    def sef_hazirla(self, sid):
        self.ajan(sid, "a1", "Ajan", [y.asistan([y.arac("Read", {"file_path": "/f"}, "t1")])])
        y.yaz(self.ana_yol, [y.asistan([y.arac("Read", {"file_path": "/s0"}, "s0")], isSidechain=False)])
        d = Depo(self.kok, self.tmp / "oturumlar.jsonl")
        d.tara(tam=True)
        k = d._oturumlar[sid].sef
        self.assertIsNotNone(k.okuyucu)
        k.son = dict(k.son, durum="bitti")  # boşaltma koşulu: bitmiş ve uzun süredir değişmemiş
        k.mtime = 1.0
        d._bosalt(time.time())
        self.assertIsNone(k.okuyucu)
        return d, k

    def test_w2_bosaltilan_sef_yeniden_kurulunca_yeni_adim_ve_ajan_olayi_yayinlanir(self):
        sid = self.kur()
        d, k = self.sef_hazirla(sid)
        y.yaz(self.ana_yol, [y.asistan([y.arac("Bash", {"command": "ls"}, "s1")], mid="m9", isSidechain=False)])
        olaylar = d.tara()  # tarama dosyayı sıcak görüp yeniden kurar
        adimlar = [v["adim"]["id"] for o, v in olaylar if o == "adim" and v["ajan"] == SEF_ID]
        self.assertEqual(adimlar, ["s1"])  # s0 zaten bilinen adımdı
        self.assertEqual(len([1 for o, v in olaylar if o == "ajan" and v["id"] == SEF_ID]), 1)
        self.assertEqual(d.tara(), [])

    def test_w2_bosaltilan_sef_istekle_kurulup_sonra_yazilirsa_adim_kaybolmaz(self):
        sid = self.kur()
        d, k = self.sef_hazirla(sid)
        y.yaz(self.ana_yol, [y.asistan([y.arac("Bash", {"command": "ls"}, "s1")], mid="m9", isSidechain=False)])
        self.assertEqual(d.oturum(sid)["sef"]["aracSayisi"], 2)  # API yeniden kurdu (s1 dahil okundu)
        y.yaz(self.ana_yol, [y.asistan([y.arac("Bash", {"command": "pwd"}, "s2")], mid="m10", isSidechain=False)])
        olaylar = d.tara()
        adimlar = [v["adim"]["id"] for o, v in olaylar if o == "adim" and v["ajan"] == SEF_ID]
        self.assertEqual(adimlar, ["s1", "s2"])
        self.assertTrue([1 for o, v in olaylar if o == "ajan" and v["id"] == SEF_ID])

    def test_dosyalar_cakisma_ve_siralama(self):
        sid = self.kur()
        y.yaz(self.ana_yol, [y.asistan([y.arac("Read", {"file_path": "C:\\p\\a.py"}, "r1")], isSidechain=False)])
        self.ajan(sid, "w1", "Bir", [
            y.asistan([y.arac("Edit", {"file_path": "C:/p/a.py", "old_string": "a", "new_string": "b"}, "e1")]),
            y.asistan([y.arac("Read", {"file_path": "/p/z.py"}, "r2")], mid="m2")])
        self.ajan(sid, "w2", "İki", [
            y.asistan([y.arac("Write", {"file_path": "c:/p/A.py", "content": "x"}, "w1")]),
            y.asistan([y.arac("Write", {"file_path": "/p/b.py", "content": "y"}, "w2")], mid="m2")])
        d = Depo(self.kok, self.tmp / "oturumlar.jsonl")
        d.tara(tam=True)
        liste = d.dosyalar(sid)
        self.assertEqual([f["yol"] for f in liste], ["/p/b.py", "C:/p/a.py", "/p/z.py"])
        b, a, z = liste
        self.assertTrue(a["cakisma"])
        self.assertEqual(sorted(a["yazanlar"]), ["w1", "w2"])
        self.assertEqual(sorted(a["okuyanlar"]), [SEF_ID])
        self.assertFalse(b["cakisma"])
        self.assertEqual(z["yazanlar"], [])
        self.assertEqual(z["okuyanlar"], ["w1"])
        self.assertIsNone(d.dosyalar("yok"))

    def test_kayit_siralama_ve_seyreltme(self):
        sid = self.kur()
        satirlar = [y.asistan([y.arac("Read", {"file_path": f"/f{i}"}, f"t{i}")], mid=f"m{i}",
                              ts=y.iso(1_700_000_000 + i)) for i in range(40)]
        y.yaz(self.ana_yol, [y.asistan([y.arac("Bash", {"command": "ls"}, "s1")], isSidechain=False,
                                       ts=y.iso(1_700_000_020 + 0.5), mid="ms")])
        self.ajan(sid, "a1", "Ajan", satirlar, brief_ts=y.iso(1_699_999_999))
        d = Depo(self.kok, self.tmp / "oturumlar.jsonl")
        d.tara(tam=True)
        k = d.kayit(sid)
        tam = k["olaylar"]
        zamanlar = [e["zaman"] for e in k["olaylar"]]
        self.assertEqual(zamanlar, sorted(zamanlar))
        self.assertEqual(len(k["olaylar"]), 41)
        self.assertEqual({a["id"] for a in k["ajanlar"]}, {SEF_ID, "a1"})
        self.assertEqual(set(k["olaylar"][0]), {"id", "zaman", "ajan", "tur", "arac", "ozet", "hata"})
        ilk = k["olaylar"][0]
        self.assertIsNotNone(d.adim(sid, ilk["ajan"], ilk["id"]))  # kayıttaki id /api/adim ile açılır
        self.assertIn(SEF_ID, {e["ajan"] for e in k["olaylar"]})
        self.assertLessEqual(k["baslangic"], zamanlar[0])
        self.assertIsNone(d.kayit("yok"))
        eski = depo_modulu.KAYIT_OLAY_TAVAN
        depo_modulu.KAYIT_OLAY_TAVAN = 10
        try:
            k = d.kayit(sid)
        finally:
            depo_modulu.KAYIT_OLAY_TAVAN = eski
        self.assertEqual(len(k["olaylar"]), 10)
        zamanlar = [e["zaman"] for e in k["olaylar"]]
        self.assertEqual(zamanlar, sorted(zamanlar))
        self.assertEqual(k["olaylar"][0], tam[0])    # ilk olay korunur
        self.assertEqual(k["olaylar"][-1], tam[-1])  # son olay da korunur

    def test_sef_olaylari_canli_yayinlanir(self):
        sid = self.kur()
        self.ajan(sid, "a1", "Ajan", [y.asistan([y.arac("Read", {"file_path": "/f"}, "t1")])])
        y.yaz(self.ana_yol, [y.asistan([y.arac("Read", {"file_path": "/s0"}, "s0")], isSidechain=False)])
        d = Depo(self.kok, self.tmp / "oturumlar.jsonl")
        d.tara(tam=True)
        self.assertEqual(d.tara(), [])
        y.yaz(self.ana_yol, [y.asistan([y.arac("Bash", {"command": "ls"}, "s1")], mid="m9", isSidechain=False)])
        olaylar = d.tara()
        adimlar = [v for o, v in olaylar if o == "adim" and v["ajan"] == SEF_ID]
        self.assertEqual([a["adim"]["id"] for a in adimlar], ["s1"])
        ajanlar = [v for o, v in olaylar if o == "ajan" and v["id"] == SEF_ID]
        self.assertEqual(len(ajanlar), 1)
        self.assertEqual(ajanlar[0]["aracSayisi"], 2)

    def test_soguk_oturumda_ana_jsonl_okunmaz_istekte_kurulur_ve_bosaltilir(self):
        sid = self.kur()
        self.ajan(sid, "a1", "Ajan", [y.asistan([y.arac("Read", {"file_path": "/f"}, "t1")])],
                  meta_ek={"finished": True})
        y.yaz(self.ana_yol, [y.asistan([y.arac("Read", {"file_path": "/s0"}, "s0")], isSidechain=False)])
        eski = time.time() - 2 * 3600
        for yol in [self.ana_yol, *(self.kok / self.slug / sid / "subagents").iterdir()]:
            os.utime(yol, (eski, eski))
        d = Depo(self.kok, self.tmp / "oturumlar.jsonl")
        d.tara(tam=True)
        k = d._oturumlar[sid].sef
        self.assertIsNone(k.okuyucu)          # soğuk: tarama okumadı
        self.assertEqual(d.oturum(sid)["sef"]["aracSayisi"], 1)  # istekte kuruldu
        self.assertEqual(d.oturum(sid)["sef"]["durum"], "bitti")
        self.assertIsNotNone(k.okuyucu)
        d.tara(tam=True)
        self.assertIsNone(k.okuyucu)          # bitmiş + 1 saattir değişmemiş: boşaltıldı
        self.assertEqual(d.adim(sid, SEF_ID, "s0")["girdi"], {"file_path": "/s0"})  # yeniden kurulur

    def test_ana_jsonl_yoksa_bos_sef(self):
        sid = self.kur()
        self.ajan(sid, "a1", "Ajan", [y.asistan([y.arac("Read", {"file_path": "/f"}, "t1")])])
        d = Depo(self.kok, self.tmp / "oturumlar.jsonl")
        d.tara(tam=True)
        o = d.oturum(sid)
        self.assertEqual(o["sef"]["id"], SEF_ID)
        self.assertEqual(o["sef"]["aracSayisi"], 0)
        self.assertIsNone(d.adim(sid, "yok", "t1"))
        self.assertIsNone(d.adim(sid, "a1", "yok"))
        self.assertEqual(d.adim(sid, "a1", "t1")["arac"], "Read")


if __name__ == "__main__":
    unittest.main()
