# Ajan İzleyici

Orkestrasyon şefi skill'i kullanılırken Claude Code alt ajanlarını canlı gösteren yerel panel. Claude'a token maliyeti yok: veri diskteki Claude Code dosyalarından okunur, tek hook yalnız uygulamayı açar.

- **Dil:** Kod tanımlayıcıları, arayüz metinleri ve dokümanlar Türkçe.
- **Bağımlılık yok:** Sunucu yalnız Python 3.12 stdlib. Arayüz Vanilla HTML/CSS/ES modules; npm, framework, CDN yok. 3B sahne three.js 0.187.0 (`web/vendor/three`, MIT, importmap), WebGL yoksa Canvas 2D sahneye düşer. Görsel kalite referansı Vault Galaksi (`docs/galaksi-gorsel-sartname.md`). Yazı tipi `web/vendor/inter` (OFL).
- **Sözleşme:** `docs/sozlesme.md` sunucu ↔ arayüz tek kaynağıdır; değişiklik iki tarafı ve testleri aynı işte günceller.
- **Gizlilik:** Sunucu yalnız `127.0.0.1`'e bağlanır. Claude Code dosyalarına yalnız okur, asla yazmaz. Testlerde gerçek transcript kullanılmaz; sentetik fixture üretilir.
- **Performans:** Boşta CPU ~%0. Sahne çalışan ajan ya da süren animasyon varken her ekran yenilemesinde (vsync) çizer; son 8 sn'de kullanıcı girdisi de yoksa döngü durur, pencere gizliyken (`document.hidden`) çizim yok, odak dışındayken çizim sürer (panel başka pencereyle yan yana izlenir); `prefers-reduced-motion` statik. Sabit aralıklı fps kısma (eski 30/2 fps) takılmaya yol açtı, geri getirme.
- **Hook:** `hook_skill.py` stdout'a ve stderr'e hiçbir şey yazmaz, her durumda exit 0. Aksi Claude'un bağlamına girer.

## Komutlar (Windows)
- Test: `py -3 -m unittest discover -s tests -v`
- Sunucu: `py -3 sunucu.py` (pencere açmadan: `--pencere-yok`; örnek canlı veri: `--demo`)
- Hook kaydı: `~/.claude/settings.json` → `PreToolUse`, matcher `Skill`, `async: true`, komut `pythonw <repo>/hook_skill.py`.
