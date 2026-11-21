"""Claude Code PreToolUse hook'u (matcher: Skill).

Orkestrasyon şefi skill'i çağrılınca oturumu işaretler ve paneli açar.
stdout/stderr'e ASLA yazmaz, her durumda exit 0 (aksi Claude'un bağlamına girer).
"""
import sys


def _veri_klasoru():
    import os
    from pathlib import Path
    ozel = os.environ.get("AJAN_IZLEYICI_VERI")
    if ozel:
        return Path(ozel)
    taban = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(taban) / "ajan-izleyici"


def _isaretle(veri, skill_adi, tool_input):
    import json
    from datetime import datetime, timezone

    klasor = _veri_klasoru()
    klasor.mkdir(parents=True, exist_ok=True)
    sid = veri.get("session_id")
    zaman = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")

    # ilk doğrulama günlüğü: yalnız anahtar adları ve skill değeri, en çok 50 satır
    try:
        gunluk = klasor / "hook-anahtarlar.log"
        n = 0
        if gunluk.exists():
            with open(gunluk, "rb") as f:
                n = sum(1 for _ in f)
        if n < 50:
            anahtarlar = sorted(tool_input.keys()) if isinstance(tool_input, dict) else []
            deger = skill_adi if isinstance(tool_input, dict) and (
                tool_input.get("skill") or tool_input.get("name")) else "?"
            with open(gunluk, "a", encoding="utf-8") as f:
                f.write(f"{zaman} anahtarlar={anahtarlar} skill={str(deger)[:100]}\n")
    except Exception:
        pass

    if not isinstance(sid, str) or not sid:
        return
    dosya = klasor / "oturumlar.jsonl"
    if dosya.exists():
        with open(dosya, "rb") as f:
            for satir in f:
                try:
                    if json.loads(satir).get("session_id") == sid:
                        return
                except ValueError:
                    continue
    kayit = {"session_id": sid, "zaman": zaman, "cwd": veri.get("cwd"),
             "transcript_path": veri.get("transcript_path"), "skill": str(skill_adi)[:200]}
    with open(dosya, "a", encoding="utf-8") as f:
        f.write(json.dumps(kayit, ensure_ascii=False) + "\n")


def _sunucuyu_ac_ya_da_baslat():
    import http.client
    import os

    if os.environ.get("AJAN_IZLEYICI_BASLATMA") == "0":
        return
    port = int(os.environ.get("AJAN_IZLEYICI_PORT") or 47321)
    saglikli = False
    try:
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=0.5)
        c.request("GET", "/api/saglik")
        saglikli = c.getresponse().status == 200
        c.close()
    except Exception:
        saglikli = False
    if not saglikli:
        _baslat()
        return
    # sunucu yaşıyor: /api/ac sonucu ne olursa olsun ikinci bir sunucu başlatma
    try:
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=0.5)
        c.request("GET", "/api/ac")
        c.getresponse().read()
        c.close()
    except Exception:
        pass


def _baslat():
    import os
    import shutil
    import subprocess
    from pathlib import Path

    kok = Path(__file__).resolve().parent
    pw = Path(sys.executable).with_name("pythonw.exe")
    yorumlayici = str(pw) if pw.exists() else (shutil.which("pythonw") or sys.executable)
    komut = [yorumlayici, str(kok / "sunucu.py")]
    ortak = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                 close_fds=True, cwd=str(kok))
    if os.name != "nt":
        subprocess.Popen(komut, start_new_session=True, **ortak)
        return
    bayrak = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    try:
        subprocess.Popen(komut, creationflags=bayrak | subprocess.CREATE_BREAKAWAY_FROM_JOB, **ortak)
    except OSError:
        subprocess.Popen(komut, creationflags=bayrak, **ortak)


def main():
    import json

    ham = sys.stdin.buffer.read().decode("utf-8", "replace")
    veri = json.loads(ham)
    if not isinstance(veri, dict):
        return
    tool_input = veri.get("tool_input")
    ad = None
    if isinstance(tool_input, dict):
        ad = tool_input.get("skill") or tool_input.get("name")
    if not ad:
        ad = json.dumps(tool_input, ensure_ascii=False)
    if "orkestrasyon-sefi" not in str(ad).lower():
        return
    try:
        _isaretle(veri, ad, tool_input)
    except Exception:
        pass
    _sunucuyu_ac_ya_da_baslat()


if __name__ == "__main__":
    try:
        main()
    except BaseException:
        pass
    sys.exit(0)
