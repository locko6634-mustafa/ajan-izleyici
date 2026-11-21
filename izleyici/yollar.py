"""Ortak yol yardımcıları."""
import os
from pathlib import Path


def veri_klasoru() -> Path:
    """Hook ve sunucunun ortak veri klasörü (test için AJAN_IZLEYICI_VERI ile değiştirilebilir)."""
    ozel = os.environ.get("AJAN_IZLEYICI_VERI")
    if ozel:
        return Path(ozel)
    taban = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(taban) / "ajan-izleyici"


def varsayilan_projeler() -> Path:
    return Path.home() / ".claude" / "projects"
