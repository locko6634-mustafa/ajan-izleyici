"""Test yardımcıları: sentetik fixture üretimi (gerçek transcript kullanılmaz)."""
import json
import sys
import tempfile
import unittest
import uuid
from datetime import datetime, timezone
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
if str(KOK) not in sys.path:
    sys.path.insert(0, str(KOK))


def iso(t=None):
    d = datetime.now(timezone.utc) if t is None else datetime.fromtimestamp(t, timezone.utc)
    return d.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def satir(tip, mesaj, ts=None, **ek):
    d = {"type": tip, "message": mesaj, "uuid": str(uuid.uuid4()),
         "timestamp": ts or iso(), "agentId": "x", "sessionId": "s"}
    d.update(ek)
    return json.dumps(d, ensure_ascii=False)


def user_brief(metin="Brief metni", ts=None):
    return satir("user", {"role": "user", "content": metin}, ts)


def asistan(bloklar, mid="msg_1", model="claude-sonnet-5-5", usage=None, ts=None, **ek):
    mesaj = {"id": mid, "role": "assistant", "model": model, "content": bloklar}
    if usage is not None:
        mesaj["usage"] = usage
    return satir("assistant", mesaj, ts, **ek)


def arac(ad, girdi, bid="t1"):
    return {"type": "tool_use", "id": bid, "name": ad, "input": girdi}


def sonuc_satiri(bid, hata=False, ts=None, icerik="x"):
    return satir("user", {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": bid, "content": icerik, "is_error": hata}]}, ts)


def yaz(yol, satirlar, mod="a"):
    with open(yol, mod, encoding="utf-8", newline="\n") as f:
        for s in satirlar:
            f.write(s + "\n")


class GeciciTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def ajan_dosyalari(self, aid="a1", sid="sid1", slug="C--Users-Mustafa-Desktop-Vault",
                       meta=None, kok=None):
        sub = (kok or self.tmp / "projects") / slug / sid / "subagents"
        sub.mkdir(parents=True, exist_ok=True)
        mp = sub / f"agent-{aid}.meta.json"
        mp.write_text(json.dumps(meta if meta is not None else {
            "agentType": "general-purpose", "description": "Deneme", "model": "sonnet",
            "toolUseId": "toolu_1"}), encoding="utf-8")
        return mp, sub / f"agent-{aid}.jsonl"
