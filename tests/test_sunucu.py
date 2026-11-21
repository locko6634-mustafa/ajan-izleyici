import http.client
import logging.handlers
import json
import socket
import threading
import time
import unittest

import yardimci as y
import sunucu
from izleyici.depo import Depo


class SunucuTest(y.GeciciTest):
    def setUp(self):
        super().setUp()
        self.kok = self.tmp / "projects"
        mp, jp = self.ajan_dosyalari(sid="sid1", kok=self.kok)
        y.yaz(jp, [y.user_brief("Brief"), y.asistan([y.arac("Read", {"file_path": "/a/b.py"})])])
        self.web = self.tmp / "web"
        (self.web / "alt").mkdir(parents=True)
        (self.web / "index.html").write_text("<h1>Merhaba</h1>", encoding="utf-8")
        (self.web / "alt" / "uygulama.js").write_text("export const a = 1;", encoding="utf-8")
        (self.web / "stil.css").write_text("body{}", encoding="utf-8")
        (self.tmp / "gizli.txt").write_text("gizli", encoding="utf-8")
        depo = Depo(self.kok, self.tmp / "oturumlar.jsonl")
        depo.tara()
        self.httpd, self.uyg = sunucu.sunucu_olustur(0, depo, self.web, pencere_yok=True)
        self.port = self.httpd.server_address[1]
        self.t = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.t.start()
        self.addCleanup(self.kapat)

    def kapat(self):
        self.uyg.durdur()
        self.httpd.shutdown()
        self.httpd.server_close()

    def al(self, yol):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        c.request("GET", yol)
        r = c.getresponse()
        veri = r.read()
        basliklar = dict(r.getheaders())
        c.close()
        return r.status, basliklar, veri

    def test_saglik(self):
        kod, _, g = self.al("/api/saglik")
        d = json.loads(g)
        self.assertEqual(kod, 200)
        self.assertTrue(d["ok"])
        self.assertEqual(d["istemci"], 0)
        self.assertIn("surum", d)

    def test_yalniz_loopback(self):
        self.assertEqual(self.httpd.server_address[0], "127.0.0.1")

    def test_api_oturumlar_oturum_ajan(self):
        kod, _, g = self.al("/api/oturumlar")
        liste = json.loads(g)
        self.assertEqual(kod, 200)
        self.assertEqual([o["id"] for o in liste], ["sid1"])
        kod, _, g = self.al("/api/oturum/sid1")
        self.assertEqual([a["id"] for a in json.loads(g)["ajanlar"]], ["a1"])
        kod, _, g = self.al("/api/ajan/sid1/a1")
        d = json.loads(g)
        self.assertEqual(d["brief"], "Brief")
        self.assertEqual(d["adimlar"][0]["ozet"], "Read · b.py")
        self.assertEqual(self.al("/api/oturum/yok")[0], 404)
        self.assertEqual(self.al("/api/ajan/sid1/yok")[0], 404)

    def test_ac_pencere_yok(self):
        kod, _, g = self.al("/api/ac")
        self.assertEqual(json.loads(g), {"acildi": False})

    def test_statik(self):
        kod, b, g = self.al("/")
        self.assertEqual(kod, 200)
        self.assertEqual(g, "<h1>Merhaba</h1>".encode())
        self.assertTrue(b["Content-Type"].startswith("text/html"))
        self.assertEqual(b["Cache-Control"], "no-store")
        kod, b, _ = self.al("/alt/uygulama.js")
        self.assertTrue(b["Content-Type"].startswith("text/javascript"))
        kod, b, _ = self.al("/stil.css")
        self.assertTrue(b["Content-Type"].startswith("text/css"))
        self.assertEqual(self.al("/yok.html")[0], 404)

    def test_yol_kacisi_404(self):
        for yol in ("/../gizli.txt", "/%2e%2e/gizli.txt", "/alt/../../gizli.txt",
                    "/..%5Cgizli.txt", "/C:/Windows/win.ini", "//C:/Windows/win.ini"):
            self.assertEqual(self.al(yol)[0], 404, yol)
        # ham istek (istemci kütüphanesi `..` yolunu normalize etmesin)
        s = socket.create_connection(("127.0.0.1", self.port), timeout=5)
        s.sendall(f"GET /../gizli.txt HTTP/1.0\r\nHost: 127.0.0.1:{self.port}\r\n\r\n".encode())
        ham = b""
        while True:
            p = s.recv(4096)
            if not p:
                break
            ham += p
        s.close()
        self.assertTrue(ham.startswith(b"HTTP/1.0 404"))
        self.assertNotIn(b"gizli", ham.split(b"\r\n\r\n", 1)[1].replace(b"bulunamad", b""))

    def test_sse_ilk_olay_oturumlar(self):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        c.request("GET", "/olaylar")
        r = c.getresponse()
        self.assertEqual(r.status, 200)
        self.assertTrue(r.getheader("Content-Type").startswith("text/event-stream"))
        self.assertEqual(r.getheader("Cache-Control"), "no-cache")
        ilk = r.readline().decode()
        veri = r.readline().decode()
        self.assertEqual(ilk.strip(), "event: oturumlar")
        self.assertEqual(json.loads(veri[len("data: "):])[0]["id"], "sid1")
        # saglik bağlı istemciyi göstermeli
        self.assertEqual(json.loads(self.al("/api/saglik")[2])["istemci"], 1)
        # yayın istemciye ulaşır
        self.uyg.yayinla("adim", {"oturum": "sid1", "ajan": "a1", "adim": {"ozet": "x"}})
        r.readline()  # boş satır
        self.assertEqual(r.readline().decode().strip(), "event: adim")
        c.close()

    def test_kopan_istemci_temizlenir(self):
        q = self.uyg.istemci_ekle()
        self.assertEqual(self.uyg.istemci_sayisi(), 1)
        self.uyg.istemci_sil(q)
        self.assertEqual(self.uyg.istemci_sayisi(), 0)

    def test_port_dolu_olunca_saglik_algilanir(self):
        self.assertTrue(sunucu.calisan_ornek_var_mi(self.port))
        with self.assertRaises(OSError):
            sunucu.sunucu_olustur(self.port, self.uyg.depo, self.web, True)

    # ---- Host / Origin / Sec-Fetch-Site ----
    def al_baslikli(self, yol, **basliklar):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        c.putrequest("GET", yol, skip_host=True)
        for k, v in basliklar.items():
            c.putheader(k.replace("_", "-"), v)
        c.endheaders()
        r = c.getresponse()
        r.read()
        c.close()
        return r.status

    def test_host_basligi_dns_rebinding(self):
        self.assertEqual(self.al_baslikli("/api/saglik", Host="evil.example.com"), 403)
        self.assertEqual(self.al_baslikli("/api/saglik", Host=f"evil.example.com:{self.port}"), 403)
        self.assertEqual(self.al_baslikli("/api/saglik", Host="127.0.0.1"), 403)  # port yok
        self.assertEqual(self.al_baslikli("/api/saglik"), 403)  # Host yok
        self.assertEqual(self.al_baslikli("/api/saglik", Host=f"127.0.0.1:{self.port}"), 200)
        self.assertEqual(self.al_baslikli("/api/saglik", Host=f"localhost:{self.port}"), 200)
        self.assertEqual(self.al_baslikli("/", Host="evil.example.com"), 403)  # statikte de
        self.assertEqual(self.al_baslikli("/olaylar", Host="evil.example.com"), 403)

    def test_origin_ve_cross_site(self):
        h = f"127.0.0.1:{self.port}"
        self.assertEqual(self.al_baslikli("/api/ac", Host=h, Origin="https://evil.example.com"), 403)
        self.assertEqual(self.al_baslikli("/api/ac", Host=h, Origin="null"), 403)
        self.assertEqual(self.al_baslikli("/api/ac", Host=h, Origin=f"http://127.0.0.1:{self.port}"), 200)
        self.assertEqual(self.al_baslikli("/api/ac", Host=h, Origin=f"http://localhost:{self.port}"), 200)
        self.assertEqual(self.al_baslikli("/api/ac", Host=h, Sec_Fetch_Site="cross-site"), 403)
        self.assertEqual(self.al_baslikli("/api/ac", Host=h, Sec_Fetch_Site="same-origin"), 200)

    # ---- /api/ac koruma süresi ----
    def test_ac_koruma_suresi(self):
        cagrilar = []
        uyg = sunucu.Uygulama(self.uyg.depo, self.web, pencere_yok=False, port=self.port)
        eski = sunucu.pencere.ac
        sunucu.pencere.ac = lambda port: (cagrilar.append(port), True)[1]
        self.addCleanup(setattr, sunucu.pencere, "ac", eski)
        self.assertTrue(uyg.ac_istegi())
        self.assertFalse(uyg.ac_istegi())  # 10 sn içinde yok sayılır
        self.assertEqual(len(cagrilar), 1)
        uyg._son_ac -= sunucu.AC_KORUMA_SN + 1
        self.assertTrue(uyg.ac_istegi())
        self.assertEqual(len(cagrilar), 2)

    def test_ac_yalniz_uygulama_penceresini_sayar(self):
        """Tarayıcı sekmesi (önizleme vb.) bağlıyken kısayol yine pencere açabilmeli."""
        cagrilar = []
        uyg = sunucu.Uygulama(self.uyg.depo, self.web, pencere_yok=False, port=self.port)
        eski = sunucu.pencere.ac
        sunucu.pencere.ac = lambda port: (cagrilar.append(port), True)[1]
        self.addCleanup(setattr, sunucu.pencere, "ac", eski)
        sekme = uyg.istemci_ekle()  # sıradan tarayıcı sekmesi
        self.assertTrue(uyg.ac_istegi())
        self.assertEqual(len(cagrilar), 1)
        uyg._son_ac -= sunucu.AC_KORUMA_SN + 1
        pencere_istemcisi = uyg.istemci_ekle(uygulama=True)  # uygulama penceresi
        self.assertFalse(uyg.ac_istegi())
        self.assertEqual(len(cagrilar), 1)
        uyg.istemci_sil(pencere_istemcisi)
        uyg.istemci_sil(sekme)

    def test_sse_pencere_parametresi_uygulama_istemcisi_sayilir(self):
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        c.request("GET", "/olaylar?pencere=1", headers={"Host": f"127.0.0.1:{self.port}"})
        r = c.getresponse()
        r.read1(64)
        for _ in range(50):
            if self.uyg.istemci_sayisi(yalniz_uygulama=True) == 1:
                break
            time.sleep(0.05)
        self.assertEqual(self.uyg.istemci_sayisi(yalniz_uygulama=True), 1)
        c.close()

    def test_acilis_ilk_acilis_sayilir(self):
        cagrilar = []
        uyg = sunucu.Uygulama(self.uyg.depo, self.web, pencere_yok=False, port=self.port)
        eski = sunucu.pencere.ac
        sunucu.pencere.ac = lambda port: (cagrilar.append(port), True)[1]
        self.addCleanup(setattr, sunucu.pencere, "ac", eski)
        uyg.pencere_ac()  # açılıştaki pencere
        self.assertFalse(uyg.ac_istegi())
        self.assertEqual(len(cagrilar), 1)

    # ---- yavaş istemci ----
    def test_dolu_kuyruk_istemciyi_kapatir(self):
        c = self.uyg.istemci_ekle(maks=2)
        for i in range(3):
            self.uyg.yayinla("adim", {"i": i})
        self.assertTrue(c.kapat.is_set())
        self.assertEqual(self.uyg.istemci_sayisi(), 0)

    def test_kapat_bayragi_baglantiyi_keser(self):
        con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        con.request("GET", "/olaylar")
        r = con.getresponse()
        r.readline()
        r.readline()
        with self.uyg._kilit:
            istemci = list(self.uyg._istemciler)[0]
        istemci.kapat.set()
        r.readline()  # olayın boş satırı
        self.assertEqual(r.read(), b"")  # sunucu bağlantıyı kapattı (sonsuz ping yok)
        con.close()


class AcilisTemizlikTest(y.GeciciTest):
    def test_port_dolu_demo_klasoru_birakmaz(self):
        import logging
        import os
        import tempfile
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        sock.listen(1)
        self.addCleanup(sock.close)
        port = sock.getsockname()[1]
        eski_tmp, eski_env = tempfile.tempdir, os.environ.get("AJAN_IZLEYICI_VERI")
        tempfile.tempdir = str(self.tmp)
        os.environ["AJAN_IZLEYICI_VERI"] = str(self.tmp / "veri")

        def geri():
            tempfile.tempdir = eski_tmp
            if eski_env is None:
                os.environ.pop("AJAN_IZLEYICI_VERI", None)
            else:
                os.environ["AJAN_IZLEYICI_VERI"] = eski_env
            for h in list(sunucu.log.handlers):
                if isinstance(h, logging.handlers.RotatingFileHandler):
                    h.close()
                    sunucu.log.removeHandler(h)
        self.addCleanup(geri)
        kod = sunucu.main(["--port", str(port), "--demo", "--pencere-yok"])
        self.assertEqual(kod, 1)  # dolu ve Ajan İzleyici değil
        self.assertEqual(list(self.tmp.glob("ajan-izleyici-demo-*")), [])


class SunucuV2Test(y.GeciciTest):
    """Sürüm 2 uç noktaları: adım ayrıntısı, dosyalar, kayıt, şef, bağlantılar."""

    def setUp(self):
        super().setUp()
        self.kok = self.tmp / "projects"
        slug = "C--Users-Mustafa-Desktop-Vault"
        ana = self.kok / slug / "sid1.jsonl"
        ana.parent.mkdir(parents=True)
        y.yaz(ana, [
            y.asistan([y.arac("Bash", {"command": "git status", "description": "Durum"}, "s1")],
                      isSidechain=False, model="claude-opus-5-5"),
            y.sonuc_satiri("s1", icerik="satır1\nsatır2"),
        ])
        # yazar
        mp, jp = self.ajan_dosyalari(aid="w1", sid="sid1", kok=self.kok, meta={
            "agentType": "general-purpose", "description": "Yazar", "model": "sonnet", "finished": True})
        y.yaz(jp, [y.user_brief("Kodu yaz"),
                   y.asistan([y.arac("Edit", {"file_path": "/p/a.py", "old_string": "x = 1\n", "new_string": "x = 2\n"}, "e1")]),
                   y.sonuc_satiri("e1", icerik="tamam"),
                   y.asistan([y.arac("Bash", {"command": "pytest"}, "b1")], mid="m2"),
                   y.sonuc_satiri("b1", hata=True, icerik="FAILED")])
        time.sleep(0.02)
        mp, jp = self.ajan_dosyalari(aid="q1", sid="sid1", kok=self.kok, meta={
            "agentType": "general-purpose", "description": "Bağımsız QA denetimi", "model": "opus", "finished": True})
        y.yaz(jp, [y.user_brief("QA yap"),
                   y.asistan([y.arac("Read", {"file_path": "/p/a.py"}, "r1")]),
                   y.sonuc_satiri("r1", icerik="x = 2")])
        self.web = self.tmp / "web"
        self.web.mkdir()
        depo = Depo(self.kok, self.tmp / "oturumlar.jsonl")
        depo.tara(tam=True)
        self.httpd, self.uyg = sunucu.sunucu_olustur(0, depo, self.web, pencere_yok=True)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.kapat)

    def kapat(self):
        self.uyg.durdur()
        self.httpd.shutdown()
        self.httpd.server_close()

    def al(self, yol):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        c.request("GET", yol)
        r = c.getresponse()
        veri = r.read()
        c.close()
        return r.status, veri

    def json(self, yol):
        kod, g = self.al(yol)
        self.assertEqual(kod, 200, yol)
        return json.loads(g)

    def test_oturum_sef_ve_baglantilar(self):
        d = self.json("/api/oturum/sid1")
        self.assertEqual(d["sef"]["id"], "__sef__")
        self.assertEqual(d["sef"]["aciklama"], "Şef")
        self.assertEqual(d["sef"]["modelTam"], "claude-opus-5-5")
        self.assertEqual(d["baglantilar"], [{"kaynak": "q1", "hedef": "w1", "tur": "denetim"}])
        self.assertEqual({a["id"] for a in d["ajanlar"]}, {"w1", "q1"})

    def test_adim_ayrintisi_bash_hata_ve_fark(self):
        d = self.json("/api/adim/sid1/w1/e1")
        self.assertEqual(d["id"], "e1")
        self.assertEqual(d["arac"], "Edit")
        self.assertEqual(d["cikti"], "tamam")
        self.assertEqual(d["fark"], [{"dosya": "/p/a.py", "eski": "x = 1\n", "yeni": "x = 2\n"}])
        self.assertFalse(d["ciktiKesildi"])
        h = self.json("/api/adim/sid1/w1/b1")
        self.assertTrue(h["hata"])
        self.assertEqual(h["girdi"], {"command": "pytest"})
        self.assertEqual(h["fark"], [])
        s = self.json("/api/adim/sid1/__sef__/s1")
        self.assertEqual(s["cikti"], "satır1\nsatır2")

    def test_adim_404(self):
        for yol in ("/api/adim/sid1/w1/yok", "/api/adim/sid1/yok/e1", "/api/adim/yok/w1/e1",
                    "/api/adim/sid1/w1", "/api/adim/sid1/w1/e1/fazla"):
            self.assertEqual(self.al(yol)[0], 404, yol)

    def test_ajan_son_parametresi(self):
        self.assertEqual(len(self.json("/api/ajan/sid1/w1")["adimlar"]), 2)
        d = self.json("/api/ajan/sid1/w1?son=1")
        self.assertEqual([a["id"] for a in d["adimlar"]], ["b1"])
        self.assertEqual(self.json("/api/ajan/sid1/w1?son=0")["adimlar"], [])
        self.assertEqual(len(self.json("/api/ajan/sid1/w1?son=abc")["adimlar"]), 2)  # geçersiz: yok sayılır
        self.assertEqual(len(self.json("/api/ajan/sid1/__sef__?son=5")["adimlar"]), 1)
        self.assertEqual(self.al("/api/ajan/sid1/yok?son=1")[0], 404)

    def test_sef_ajan_ucu(self):
        d = self.json("/api/ajan/sid1/__sef__")
        self.assertEqual(d["brief"], "")
        self.assertEqual(d["adimlar"][0]["id"], "s1")

    def test_dosyalar(self):
        liste = self.json("/api/oturum/sid1/dosyalar")
        self.assertEqual([f["yol"] for f in liste], ["/p/a.py"])
        self.assertEqual(liste[0]["yazanlar"], ["w1"])
        self.assertEqual(liste[0]["okuyanlar"], ["q1"])
        self.assertFalse(liste[0]["cakisma"])
        self.assertEqual(self.al("/api/oturum/yok/dosyalar")[0], 404)

    def test_kayit(self):
        k = self.json("/api/oturum/sid1/kayit")
        self.assertEqual({a["id"] for a in k["ajanlar"]}, {"__sef__", "w1", "q1"})
        zamanlar = [e["zaman"] for e in k["olaylar"]]
        self.assertEqual(zamanlar, sorted(zamanlar))
        self.assertEqual(len(k["olaylar"]), 4)
        self.assertEqual(self.al("/api/oturum/yok/kayit")[0], 404)
        self.assertEqual(self.al("/api/oturum/sid1/baska")[0], 404)

    def test_three_modulleri_dogru_mime_ile_sunulur(self):
        gercek_web = y.KOK / "web"
        self.uyg.web_koku = gercek_web.resolve()
        for ad in ("three.module.js", "three.core.js"):
            self.assertTrue((gercek_web / "vendor" / "three" / ad).is_file(), ad)
            c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
            c.request("GET", f"/vendor/three/{ad}")
            r = c.getresponse()
            govde = r.read()
            self.assertEqual(r.status, 200, ad)
            self.assertEqual(r.getheader("Content-Type"), "text/javascript; charset=utf-8", ad)
            self.assertGreater(len(govde), 1000, ad)
            c.close()


if __name__ == "__main__":
    unittest.main()
