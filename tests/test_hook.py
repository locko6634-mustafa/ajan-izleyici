import json
import os
import subprocess
import sys
import unittest

import yardimci as y

HOOK = str(y.KOK / "hook_skill.py")


class HookTest(y.GeciciTest):
    def calistir(self, girdi, ham=False):
        env = dict(os.environ, AJAN_IZLEYICI_VERI=str(self.tmp / "veri"), AJAN_IZLEYICI_BASLATMA="0")
        stdin = girdi if ham else json.dumps(girdi)
        p = subprocess.run([sys.executable, HOOK], input=stdin.encode("utf-8"),
                           capture_output=True, env=env, timeout=20)
        return p

    def isaret(self):
        yol = self.tmp / "veri" / "oturumlar.jsonl"
        if not yol.exists():
            return []
        return [json.loads(s) for s in yol.read_text(encoding="utf-8").splitlines() if s.strip()]

    def olay(self, skill, sid="s-1", anahtar="skill"):
        return {"session_id": sid, "cwd": "C:/x", "transcript_path": "C:/x/s-1.jsonl",
                "hook_event_name": "PreToolUse", "tool_name": "Skill",
                "tool_input": {anahtar: skill, "args": "gizli icerik"}}

    def test_baska_skill_dosya_yazmaz(self):
        p = self.calistir(self.olay("frontend-standartlari"))
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, b"", b""))
        self.assertFalse((self.tmp / "veri").exists())

    def test_orkestrasyon_isaretler_tekrar_eklemez(self):
        p = self.calistir(self.olay("crew-chief"))
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, b"", b""))
        kayitlar = self.isaret()
        self.assertEqual(len(kayitlar), 1)
        k = kayitlar[0]
        self.assertEqual(k["session_id"], "s-1")
        self.assertEqual(k["skill"], "crew-chief")
        self.assertEqual(k["cwd"], "C:/x")
        self.assertEqual(k["transcript_path"], "C:/x/s-1.jsonl")
        self.assertIn("zaman", k)
        self.calistir(self.olay("crew-chief"))
        self.assertEqual(len(self.isaret()), 1)
        self.calistir(self.olay("crew-chief", sid="s-2"))
        self.assertEqual(len(self.isaret()), 2)

    def test_name_anahtari_ve_ad_gecen_metin(self):
        self.calistir(self.olay("playbook:crew-chief", anahtar="name"))
        self.assertEqual(len(self.isaret()), 1)

    def test_eski_ad_da_isaretlenir(self):
        self.calistir(self.olay("orkestrasyon-sefi"))
        self.assertEqual(len(self.isaret()), 1)

    def test_anahtar_gunlugu_icerik_yazmaz(self):
        self.calistir(self.olay("crew-chief"))
        g = (self.tmp / "veri" / "hook-anahtarlar.log").read_text(encoding="utf-8")
        self.assertIn("skill", g)
        self.assertIn("args", g)
        self.assertIn("crew-chief", g)
        self.assertNotIn("gizli icerik", g)

    def test_gunluk_50_satirda_durur(self):
        for i in range(53):
            self.calistir(self.olay("crew-chief", sid=f"s-{i}"))
        g = (self.tmp / "veri" / "hook-anahtarlar.log").read_text(encoding="utf-8")
        self.assertEqual(len(g.splitlines()), 50)
        self.assertEqual(len(self.isaret()), 53)

    def test_bozuk_stdin_sessiz_cikar(self):
        for ham in ("", "{bozuk", "[1,2]", "null", '{"tool_input": 5}'):
            p = self.calistir(ham, ham=True)
            self.assertEqual((p.returncode, p.stdout, p.stderr), (0, b"", b""), ham)
        p = subprocess.run([sys.executable, HOOK], input=b"\xff\xfe\x00",
                           capture_output=True, timeout=20,
                           env=dict(os.environ, AJAN_IZLEYICI_VERI=str(self.tmp / "veri"),
                                    AJAN_IZLEYICI_BASLATMA="0"))
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, b"", b""))


if __name__ == "__main__":
    unittest.main()


class HookSunucuMantigiTest(y.GeciciTest):
    """`_sunucuyu_ac_ya_da_baslat` mantığı, sahte yerel sunucuyla (gerçek sunucu başlatılmaz)."""

    def sahte_sunucu(self, saglik=200, ac=500):
        import http.server
        import threading
        istekler = []

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                istekler.append(self.path)
                self.send_response(saglik if self.path == "/api/saglik" else ac)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"{}")

            def log_message(self, *a):
                pass

        httpd = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(lambda: (httpd.shutdown(), httpd.server_close()))
        return httpd.server_address[1], istekler

    def calistir(self, port):
        import importlib
        hook = importlib.import_module("hook_skill")
        baslatilan = []
        hook._baslat = lambda: baslatilan.append(1)
        eski = {k: os.environ.get(k) for k in ("AJAN_IZLEYICI_PORT", "AJAN_IZLEYICI_BASLATMA")}
        os.environ["AJAN_IZLEYICI_PORT"] = str(port)
        os.environ.pop("AJAN_IZLEYICI_BASLATMA", None)

        def geri():
            for k, v in eski.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        self.addCleanup(geri)
        hook._sunucuyu_ac_ya_da_baslat()
        return baslatilan

    def test_saglik_200_ac_basarisiz_olsa_da_baslatma_yok(self):
        port, istekler = self.sahte_sunucu(saglik=200, ac=500)
        self.assertEqual(self.calistir(port), [])
        self.assertEqual(istekler, ["/api/saglik", "/api/ac"])

    def test_sunucu_yoksa_baslatilir(self):
        import socket
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()  # kimse dinlemiyor
        self.assertEqual(self.calistir(port), [1])

    def test_saglik_200_degilse_baslatilir(self):
        port, istekler = self.sahte_sunucu(saglik=503)
        self.assertEqual(self.calistir(port), [1])
