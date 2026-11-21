"""Masaüstüne "Ajan İzleyici" kısayolu oluşturur (Windows).

Kullanım: py -3 araclar/kisayol.py
- araclar/ajan-izleyici.ico simgesini (yoksa) üretir: koyu zeminde parlayan güneş.
- Masaüstüne pythonw ile sunucu.py'ı başlatan .lnk yazar. Sunucu zaten çalışıyorsa
  sunucu.py çalışan örneğe pencere açma isteği gönderip çıkar.
Yalnız stdlib; kısayol için Windows'un WScript.Shell COM nesnesi PowerShell üzerinden kullanılır.
"""
import math
import struct
import subprocess
import sys
import zlib
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
SIMGE = KOK / "araclar" / "ajan-izleyici.ico"


def _png(boyut: int) -> bytes:
    """Koyu uzay zemininde krem-sıcak beyaz güneş ve yumuşak korona (RGBA PNG)."""
    satirlar = bytearray()
    m = (boyut - 1) / 2
    for y in range(boyut):
        satirlar.append(0)  # filtre yok
        for x in range(boyut):
            d = math.hypot(x - m, y - m) / (boyut / 2)  # 0 merkez, 1 kenar
            # yuvarlatılmış kare zemin
            kx, ky = abs(x - m) / (boyut / 2), abs(y - m) / (boyut / 2)
            kose = (max(kx - 0.72, 0) ** 2 + max(ky - 0.72, 0) ** 2) ** 0.5 / 0.28
            if kose > 1:
                satirlar += b"\x00\x00\x00\x00"
                continue
            r, g, b = 8, 8, 12
            # korona (Gauss düşümü) ve çekirdek
            korona = math.exp(-(d * d) * 9.0)
            cekirdek = 1.0 if d < 0.30 else math.exp(-((d - 0.30) ** 2) * 160)
            r += 228 * korona * 0.55 + 240 * cekirdek
            g += 227 * korona * 0.50 + 236 * cekirdek
            b += 198 * korona * 0.38 + 214 * cekirdek
            # ince yörünge halkası
            halka = math.exp(-((d - 0.66) ** 2) * 2200) * 0.35
            r, g, b = r + 255 * halka, g + 255 * halka, b + 255 * halka
            satirlar += bytes((min(255, int(r)), min(255, int(g)), min(255, int(b)), 255))

    def parca(tur: bytes, veri: bytes) -> bytes:
        return struct.pack(">I", len(veri)) + tur + veri + struct.pack(">I", zlib.crc32(tur + veri) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", boyut, boyut, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + parca(b"IHDR", ihdr) + parca(b"IDAT", zlib.compress(bytes(satirlar), 9)) + parca(b"IEND", b"")


def simge_olustur(yol: Path = SIMGE) -> Path:
    boyutlar = [256, 64, 48, 32, 16]
    pngler = [_png(b) for b in boyutlar]
    baslik = struct.pack("<HHH", 0, 1, len(boyutlar))
    ofset = 6 + 16 * len(boyutlar)
    girdiler = b""
    for b, p in zip(boyutlar, pngler):
        girdiler += struct.pack("<BBBBHHII", b % 256, b % 256, 0, 0, 1, 32, len(p), ofset)
        ofset += len(p)
    yol.write_bytes(baslik + girdiler + b"".join(pngler))
    return yol


def masaustu_yolu() -> Path:
    """Masaüstü klasörü (OneDrive yönlendirmesi ve Türkçe adlar dahil), Windows API ile."""
    import ctypes
    from ctypes import wintypes

    class GUID(ctypes.Structure):
        _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]

    # FOLDERID_Desktop {B4BFCC3A-DB2C-424C-B029-7FE99A87C641}
    kimlik = GUID(0xB4BFCC3A, 0xDB2C, 0x424C, (ctypes.c_ubyte * 8)(0xB0, 0x29, 0x7F, 0xE9, 0x9A, 0x87, 0xC6, 0x41))
    yol = ctypes.c_wchar_p()
    if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(kimlik), 0, None, ctypes.byref(yol)) != 0:
        raise OSError("Masaüstü klasörü bulunamadı")
    try:
        return Path(yol.value)
    finally:
        ctypes.windll.ole32.CoTaskMemFree(yol)


# Değerler PowerShell'e ortam değişkeniyle geçer; betik metnine yol gömülmez (tırnak kaçışı gerekmez).
_PS_BETIK = (
    "$k=(New-Object -ComObject WScript.Shell).CreateShortcut($env:AI_HEDEF);"
    "$k.TargetPath=$env:AI_PYTHONW;"
    "$k.Arguments=$env:AI_ARGUMAN;"
    "$k.WorkingDirectory=$env:AI_KOK;"
    "$k.IconLocation=$env:AI_SIMGE;"
    "$k.Description=$env:AI_ACIKLAMA;"
    "$k.Save()"
)


def kisayol_olustur() -> Path:
    import os

    if not SIMGE.exists():
        simge_olustur()
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    if not pythonw.exists():
        pythonw = Path(sys.executable)
    hedef = masaustu_yolu() / "Ajan İzleyici.lnk"
    ortam = dict(os.environ)
    ortam.update({
        "AI_HEDEF": str(hedef),
        "AI_PYTHONW": str(pythonw),
        "AI_ARGUMAN": '"' + str(KOK / "sunucu.py") + '"',
        "AI_KOK": str(KOK),
        "AI_SIMGE": str(SIMGE) + ",0",
        "AI_ACIKLAMA": "Orkestrasyon ajanlarını canlı izle",
    })
    subprocess.run(["powershell", "-NoProfile", "-Command", _PS_BETIK], env=ortam, check=True)
    return hedef


if __name__ == "__main__":
    print(kisayol_olustur())
