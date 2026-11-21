import http.client
import logging.handlers
import json
import socket
import threading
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


if __name__ == "__main__":
    unittest.main()
