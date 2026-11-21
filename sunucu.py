"""Ajan İzleyici sunucusu: yalnız 127.0.0.1, yalnız Python stdlib."""
import argparse
import http.client
import json
import logging
import logging.handlers
import mimetypes
import queue
import shutil
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

KOK = Path(__file__).resolve().parent
if str(KOK) not in sys.path:
    sys.path.insert(0, str(KOK))

from izleyici import SURUM, VARSAYILAN_PORT  # noqa: E402
from izleyici import pencere  # noqa: E402
from izleyici.depo import Depo  # noqa: E402
from izleyici.yollar import varsayilan_projeler, veri_klasoru  # noqa: E402

log = logging.getLogger("izleyici")
log.addHandler(logging.NullHandler())

TURLER = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".woff2": "font/woff2",
    ".woff": "font/woff",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".txt": "text/plain; charset=utf-8",
}
SSE_PING_SN = 15
AC_KORUMA_SN = 10  # /api/ac son pencere açılışından sonra bu süre yok sayılır


class Istemci:
    """Bir SSE bağlantısı: olay kuyruğu + kapat bayrağı."""

    def __init__(self, maks=1000, uygulama=False):
        self.q = queue.Queue(maxsize=maks)
        self.kapat = threading.Event()
        self.uygulama = uygulama  # sunucunun açtığı uygulama penceresi mi (sıradan sekme değil)


class Uygulama:
    """Depo + SSE yayını + arka plan tarama iş parçacığı."""

    def __init__(self, depo, web_koku, pencere_yok=False, port=VARSAYILAN_PORT):
        self.depo = depo
        self.web_koku = Path(web_koku).resolve()
        self.pencere_yok = pencere_yok
        self.port = port
        self._istemciler = set()
        self._son_ac = None
        self._kilit = threading.Lock()
        self._dur = threading.Event()
        self._is_parcasi = None

    # SSE istemcileri
    def istemci_ekle(self, maks=1000, uygulama=False):
        c = Istemci(maks, uygulama)
        with self._kilit:
            self._istemciler.add(c)
        return c

    def istemci_sil(self, c):
        with self._kilit:
            self._istemciler.discard(c)

    def istemci_sayisi(self, yalniz_uygulama=False):
        with self._kilit:
            if yalniz_uygulama:
                return sum(1 for c in self._istemciler if c.uygulama)
            return len(self._istemciler)

    def yayinla(self, olay, veri):
        paket = f"event: {olay}\ndata: {json.dumps(veri, ensure_ascii=False)}\n\n".encode("utf-8")
        with self._kilit:
            kopanlar = []
            for c in self._istemciler:
                try:
                    c.q.put_nowait(paket)
                except queue.Full:
                    kopanlar.append(c)
            for c in kopanlar:  # yavaş istemci: işleyici bayrağı görüp bağlantıyı kapatır
                self._istemciler.discard(c)
                c.kapat.set()

    # arka plan
    def baslat(self):
        self._is_parcasi = threading.Thread(target=self._dongu, name="tarama", daemon=True)
        self._is_parcasi.start()

    def _dongu(self):
        while not self._dur.wait(1.0):
            try:
                for olay, veri in self.depo.tara():
                    self.yayinla(olay, veri)
            except Exception:
                log.exception("tarama hatası")

    def durdur(self):
        self._dur.set()
        with self._kilit:
            for c in list(self._istemciler):
                c.kapat.set()

    def pencere_ac(self):
        if self.pencere_yok:
            return False
        self._son_ac = time.monotonic()
        try:
            return pencere.ac(self.port)
        except Exception:
            log.exception("pencere açılamadı")
            return False

    def ac_istegi(self):
        """Açık uygulama penceresi yoksa pencereyi aç (sıradan tarayıcı sekmeleri sayılmaz)."""
        if self.istemci_sayisi(yalniz_uygulama=True) > 0:
            return False
        if self._son_ac is not None and time.monotonic() - self._son_ac < AC_KORUMA_SN:
            return False
        return self.pencere_ac()


class Isleyici(BaseHTTPRequestHandler):
    server_version = "AjanIzleyici/" + SURUM

    def log_message(self, bicim, *args):  # konsola ve normal istek günlüğüne yazma
        pass

    @property
    def uyg(self):
        return self.server.uygulama

    def _yanit(self, kod, govde, tur, ek=None):
        self.send_response(kod)
        self.send_header("Content-Type", tur)
        self.send_header("Content-Length", str(len(govde)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(govde)
        except OSError:
            pass

    def _json(self, veri, kod=200):
        self._yanit(kod, json.dumps(veri, ensure_ascii=False).encode("utf-8"),
                    "application/json; charset=utf-8")

    def _yok(self):
        self._json({"hata": "bulunamadı"}, 404)

    def _izinli_mi(self):
        """DNS rebinding / CSRF koruması: Host ve (varsa) Origin yalnız yerel olmalı."""
        port = self.uyg.port
        hostlar = {f"127.0.0.1:{port}", f"localhost:{port}"}
        if (self.headers.get("Host") or "").lower() not in hostlar:
            return False
        origin = self.headers.get("Origin")
        if origin is not None and origin.lower() not in {f"http://{h}" for h in hostlar}:
            return False
        if (self.headers.get("Sec-Fetch-Site") or "").lower() == "cross-site":
            return False
        return True

    def do_GET(self):
        try:
            if not self._izinli_mi():
                return self._json({"hata": "yasak"}, 403)
            yol = unquote(urlsplit(self.path).path)
            if yol == "/olaylar":
                return self._sse()
            if yol == "/api/saglik":
                return self._json({"ok": True, "surum": SURUM, "istemci": self.uyg.istemci_sayisi(), "pencere": self.uyg.istemci_sayisi(yalniz_uygulama=True)})
            if yol == "/api/ac":
                return self._json({"acildi": bool(self.uyg.ac_istegi())})
            if yol == "/api/oturumlar":
                return self._json(self.uyg.depo.oturumlar())
            if yol.startswith("/api/oturum/"):
                parcalar = yol[len("/api/oturum/"):].split("/")
                depo = self.uyg.depo
                if len(parcalar) == 1:
                    d = depo.oturum(parcalar[0])
                elif len(parcalar) == 2 and parcalar[1] == "dosyalar":
                    d = depo.dosyalar(parcalar[0])
                elif len(parcalar) == 2 and parcalar[1] == "kayit":
                    d = depo.kayit(parcalar[0])
                else:
                    d = None
                return self._json(d) if d is not None else self._yok()
            if yol.startswith("/api/ajan/"):
                parcalar = yol[len("/api/ajan/"):].split("/")
                son = None
                try:
                    son = int(parse_qs(urlsplit(self.path).query).get("son", [""])[0])
                except ValueError:
                    pass
                d = self.uyg.depo.ajan(parcalar[0], parcalar[1], son) if len(parcalar) == 2 else None
                return self._json(d) if d is not None else self._yok()
            if yol.startswith("/api/adim/"):
                parcalar = yol[len("/api/adim/"):].split("/")
                d = self.uyg.depo.adim(*parcalar) if len(parcalar) == 3 else None
                return self._json(d) if d is not None else self._yok()
            if yol.startswith("/api/"):
                return self._yok()
            return self._statik(yol)
        except (ConnectionError, OSError):
            pass
        except Exception:
            log.exception("istek hatası: %s", self.path)
            try:
                self._json({"hata": "sunucu hatası"}, 500)
            except Exception:
                pass

    def _statik(self, yol):
        if "\x00" in yol or ":" in yol:
            return self._yok()
        if yol in ("", "/"):
            yol = "/index.html"
        goreli = yol.lstrip("/")
        parcalar = goreli.replace("\\", "/").split("/")
        if ".." in parcalar or Path(goreli).is_absolute():
            return self._yok()
        kok = self.uyg.web_koku
        try:
            hedef = (kok / goreli).resolve()
            hedef.relative_to(kok)
        except (ValueError, OSError):
            return self._yok()
        if not hedef.is_file():
            return self._yok()
        try:
            veri = hedef.read_bytes()
        except OSError:
            return self._yok()
        tur = TURLER.get(hedef.suffix.lower()) or mimetypes.guess_type(hedef.name)[0] or "application/octet-stream"
        self._yanit(200, veri, tur)

    def _sse(self):
        uyg = self.uyg
        sorgu = parse_qs(urlsplit(self.path).query)
        c = uyg.istemci_ekle(uygulama=sorgu.get("pencere", [""])[0] == "1")
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "close")
            self.end_headers()
            ilk = json.dumps(uyg.depo.oturumlar(), ensure_ascii=False)
            self.wfile.write(f"event: oturumlar\ndata: {ilk}\n\n".encode("utf-8"))
            self.wfile.flush()
            son_yazim = time.monotonic()
            while not c.kapat.is_set():
                try:
                    paket = c.q.get(timeout=1.0)
                except queue.Empty:
                    if time.monotonic() - son_yazim < SSE_PING_SN:
                        continue
                    paket = b": ping\n\n"
                self.wfile.write(paket)
                self.wfile.flush()
                son_yazim = time.monotonic()
        except (ConnectionError, OSError):
            pass
        finally:
            uyg.istemci_sil(c)


class _Sunucu(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False  # Windows'ta SO_REUSEADDR ikinci bağlanmaya izin verir


def sunucu_olustur(port, depo, web_koku, pencere_yok=False):
    """(httpd, uygulama) döndürür. port=0 rastgele port seçer."""
    httpd = _Sunucu(("127.0.0.1", port), Isleyici)
    uyg = Uygulama(depo, web_koku, pencere_yok, httpd.server_address[1])
    httpd.uygulama = uyg
    return httpd, uyg


def _http(port, yol, sure=1.0):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=sure)
    try:
        c.request("GET", yol)
        r = c.getresponse()
        return r.status, r.read()
    finally:
        c.close()


def calisan_ornek_var_mi(port):
    try:
        kod, govde = _http(port, "/api/saglik")
        return kod == 200 and json.loads(govde).get("ok") is True
    except (OSError, ValueError, http.client.HTTPException):
        return False


def _log_kur():
    try:
        klasor = veri_klasoru()
        klasor.mkdir(parents=True, exist_ok=True)
        h = logging.handlers.RotatingFileHandler(
            klasor / "sunucu.log", maxBytes=1024 * 1024, backupCount=0, encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        log.addHandler(h)
        log.setLevel(logging.INFO)
    except OSError:
        pass


def _hata(mesaj):
    log.error(mesaj)
    if sys.stderr:
        try:
            print(mesaj, file=sys.stderr)
        except Exception:
            pass


def main(argv=None):
    ap = argparse.ArgumentParser(description="Ajan İzleyici sunucusu")
    ap.add_argument("--port", type=int, default=VARSAYILAN_PORT)
    ap.add_argument("--projeler", default=None, help="varsayılan: ~/.claude/projects")
    ap.add_argument("--pencere-yok", action="store_true")
    ap.add_argument("--demo", action="store_true", help="sahte canlı veriyle çalış")
    args = ap.parse_args(argv)
    _log_kur()

    demo = None
    try:
        httpd, uyg = sunucu_olustur(args.port, None, KOK / "web", args.pencere_yok)
    except OSError as e:
        if calisan_ornek_var_mi(args.port):
            log.info("port %s zaten çalışıyor; pencere isteniyor", args.port)
            try:
                _http(args.port, "/api/ac")
            except (OSError, http.client.HTTPException):
                pass
            return 0
        _hata(f"127.0.0.1:{args.port} kullanılamıyor ve Ajan İzleyici yanıt vermiyor: {e}")
        return 1

    try:
        projeler = Path(args.projeler) if args.projeler else varsayilan_projeler()
        isaret = veri_klasoru() / "oturumlar.jsonl"
        if args.demo:  # klasör yalnız bind başarılıysa oluşturulur
            from izleyici.demo import Demo, eskileri_temizle
            eskileri_temizle()
            demo = Demo()
            projeler, isaret = demo.kok, demo.isaret_dosyasi
        depo = Depo(projeler, isaret)
        uyg.depo = depo
        if demo:
            demo.baslat()
        depo.tara(tam=True)
        uyg.baslat()
        log.info("sunucu başladı: 127.0.0.1:%s projeler=%s", args.port, projeler)
        if not args.pencere_yok:
            uyg.pencere_ac()
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        uyg.durdur()
        httpd.server_close()
        if demo:
            demo.durdur()
            shutil.rmtree(demo.temel, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
