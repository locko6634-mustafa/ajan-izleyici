"""Uygulama penceresi: Brave, Chrome, Edge sırasıyla `--app` kipinde; yoksa varsayılan tarayıcı."""
import os
import subprocess
import webbrowser

TARAYICILAR = (
    ("brave.exe", (r"BraveSoftware\Brave-Browser\Application\brave.exe",)),
    ("chrome.exe", (r"Google\Chrome\Application\chrome.exe",)),
    ("msedge.exe", (r"Microsoft\Edge\Application\msedge.exe",)),
)


def _kayit_defteri(exe):
    try:
        import winreg
    except ImportError:
        return None
    anahtar = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths" + "\\" + exe
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            with winreg.OpenKey(hive, anahtar) as k:
                yol, _ = winreg.QueryValueEx(k, "")
            if yol and os.path.isfile(yol):
                return yol
        except OSError:
            continue
    return None


def _bilinen_yollar(goreli):
    for ortam in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        taban = os.environ.get(ortam)
        if taban:
            yol = os.path.join(taban, goreli)
            if os.path.isfile(yol):
                return yol
    return None


def tarayici_bul():
    for exe, yollar in TARAYICILAR:
        yol = _kayit_defteri(exe)
        if yol:
            return yol
        for g in yollar:
            yol = _bilinen_yollar(g)
            if yol:
                return yol
    return None


def ac(port):
    """Pencereyi açar; başarıyla başlatıldıysa True."""
    url = f"http://127.0.0.1:{port}/?pencere=1"  # uygulama penceresi olarak sayılsın
    exe = tarayici_bul()
    if exe:
        try:
            bayrak = 0
            if os.name == "nt":
                bayrak = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
            subprocess.Popen(
                [exe, f"--app={url}", "--window-size=1360,860"],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                close_fds=True, creationflags=bayrak)
            return True
        except OSError:
            pass
    try:
        return bool(webbrowser.open(url))
    except Exception:
        return False
