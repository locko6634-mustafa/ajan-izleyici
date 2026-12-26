# Brief: veri katmanı, sunucu ve hook (Sonnet)

Repo: `ajan-izleyici`. Önce `CLAUDE.md` ve `docs/sozlesme.md` dosyalarını baştan sona oku; sözleşme bağlayıcıdır. Yalnız Python 3.12 stdlib. Windows, `py -3`. `web/` klasörüne DOKUNMA (arayüzü başka ajan yazacak). Git commit yapma.

## Yazılacak dosyalar
1. `izleyici/__init__.py`, `izleyici/okuyucu.py`: tek ajan için meta + jsonl okuyucu.
   - Sınıf `AjanOkuyucu(meta_yolu, jsonl_yolu)`: `guncelle()` dosyayı **kaldığı byte'tan artımlı** okur (yarım son satırı tamponda tutar, bir sonraki turda tamamlar), değiştiyse True döner. Yeni adımları `yeni_adimlar()` ile verir.
   - Satır başına `json.loads`; hatalı satırı atla. `api-request*` ve `attachment` satırlarını ayrıştırmadan önce hızlıca ele (ör. satır başında `"type":"api-request` / `"type":"attachment"` alt dizesi aranabilir ama alan sırası garanti değil; güvenli yol: `json.loads` sonra tipe bak; performans için 2 MB'tan büyük satırları ayrıştırmadan atla).
   - Token: `message.id` başına bir kez say (sözleşmedeki uyarı).
   - Model eşleme: `message.model` içinde `opus`/`sonnet`/`haiku`/`fable` geçiyorsa o; yoksa `meta.model` aynı kuralla; yoksa `diger`.
   - Brief, sonuç, adım özeti, durum kuralları: sözleşmedeki gibi. `sureMs` çalışıyorsa `now - baslangic`.
   - `ajan_dict()` sözleşmedeki `Ajan`, `detay_dict()` `brief/sonuc/adimlar` ekli hali.
2. `izleyici/depo.py`: tüm oturumların durumu.
   - `Depo(projeler_koku, isaret_dosyasi)`. `tara(tam=False)`: projeler kökü altındaki `*/<sid>/subagents/` klasörlerini bulur. Tam taramayı 30 sn'de bir yap; aradaki 1 sn'lik turlarda yalnız son 15 dakikada `mtime`'ı değişmiş oturum klasörlerine ve işaretli oturumlara bak. Değişmeyen dosyayı (mtime+boyut aynı) yeniden okuma.
   - Oturum listesine giren: işaret dosyasındaki tüm oturumlar (geçmiş) + son 24 saatte etkinliği olan, alt ajanı bulunan oturumlar (`orkestrasyon: false`). İşaretli ama klasörü silinmiş oturumu atla.
   - Değişiklikleri olay olarak döndür: `[("oturumlar", liste), ("ajan", ajan_dict), ("adim", {...})]`.
   - Başlık `custom-title.json`'dan; proje adı slug'dan (ör. `C--Users-Mustafa-Desktop-Vault` → `Vault`; son `-Desktop-` sonrası kısım, yoksa son parça).
3. `izleyici/demo.py`: `--demo` için sahte ama gerçekçi canlı oturum üreteci. Geçici bir klasörde (ör. `tempfile.mkdtemp`) sözleşme biçiminde meta/jsonl dosyaları **yazar** ve zamanla büyütür: 1 şef oturumu, 5 ajan (2 opus, 2 sonnet, 1 haiku; biri hata ile biter, biri çalışırken kalır), her 0,5-3 sn'de bir araç adımı; ayrıca 1 bitmiş geçmiş oturum. Depo bu klasörü kök olarak okur, böylece demo gerçek kod yolunu test eder. Türkçe gerçekçi açıklamalar ("Veri katmanı testleri", "Arayüz denetimi" vb.).
4. `sunucu.py` (kök): `ThreadingHTTPServer`, yalnız `127.0.0.1`. Argümanlar: `--port 47321`, `--projeler` (varsayılan `~/.claude/projects`), `--pencere-yok`, `--demo`.
   - Uç noktalar sözleşmedeki gibi. Statik dosyalar `web/` altından, doğru `Content-Type` (html, css, js=`text/javascript`, woff2, svg, json), `Cache-Control: no-store`. Yol kaçışı (`..`, mutlak yol) 404.
   - Tek arka plan iş parçacığı 1 sn'de bir `depo.tara()`; olayları tüm SSE istemcilerine yayınlar (istemci başına `queue.Queue`, kopan istemci temizlenir). SSE yanıtı `text/event-stream`, `Cache-Control: no-cache`, 15 sn ping.
   - Port doluysa: `/api/saglik` yanıt veriyorsa zaten çalışan örneğe `/api/ac` gönderip çık (exit 0); değilse hata mesajıyla çık.
   - Pencere açma (`izleyici/pencere.py`): sırasıyla Brave, Chrome, Edge'i Windows kayıt defterindeki `App Paths` (`HKLM` ve `HKCU`, `winreg`) ve bilinen kurulum yollarından bul; `--app=http://127.0.0.1:<port>/ --window-size=1360,860` ile başlat. Hiçbiri yoksa `webbrowser.open`. Sunucu açılışında ve `/api/ac` çağrısında (SSE istemcisi 0 ise) aç.
   - Log yalnız `%LOCALAPPDATA%/ajan-izleyici/sunucu.log` (dönen, en çok 1 MB); konsola sessiz (pythonw ile çalışacak).
5. `hook_skill.py` (kök): Claude Code `PreToolUse` hook'u.
   - stdin JSON oku. `tool_input` içinde skill adını bul: `tool_input.get("skill")`, yoksa `tool_input.get("name")`, yoksa `json.dumps(tool_input)`. Ad `crew-chief` (eski adıyla `orkestrasyon-sefi`) içermiyorsa hiçbir şey yapmadan çık.
   - İçeriyorsa `%LOCALAPPDATA%/ajan-izleyici/oturumlar.jsonl`'e `{"session_id","zaman","cwd","transcript_path","skill"}` ekle (aynı session_id zaten varsa ekleme).
   - İlk doğrulama için `%LOCALAPPDATA%/ajan-izleyici/hook-anahtarlar.log`'a yalnız `tool_input` **anahtar adlarını** ve skill değerini yaz (içerik değil), dosya 50 satırı geçince yazmayı bırak.
   - Sunucu `127.0.0.1:47321/api/saglik`'te (0,5 sn timeout) yanıt veriyorsa `/api/ac` çağır; vermiyorsa `pythonw.exe` (yoksa `sys.executable`) ile `sunucu.py`'ı ayrık başlat: `creationflags = DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_BREAKAWAY_FROM_JOB`, `OSError` olursa breakaway olmadan tekrar dene; `stdin/stdout/stderr=DEVNULL`, `close_fds=True`, `cwd` repo kökü.
   - **Tüm gövde `try/except BaseException: pass`; stdout/stderr'e hiçbir şey yazma; her durumda `sys.exit(0)`.** Toplam süre < 1 sn.
6. `tests/`: `unittest`. Sentetik fixture'ları test içinde geçici klasöre üret (gerçek transcript kopyalama yok). En az şunlar:
   - artımlı okuma: yarım satır bir sonraki `guncelle()`'de tamamlanır; değişmeyen dosya yeniden okunmaz;
   - aynı `message.id` iki satırda → token bir kez;
   - durum kuralları (calisiyor/bitti/hata/durduruldu, 30 dk bayatlık);
   - adım özetleri (Read yol son parçası, Bash description/komut, Grep pattern, SubagentHandback → sonuç);
   - model eşleme; proje adı slug çözümü; başlık dosyası yok/var;
   - depo: işaretli + son 24 saat kuralı, olay üretimi;
   - sunucu: rastgele portta başlat, `/api/saglik`, `/api/oturumlar`, statik dosya, `..` kaçışı 404, SSE ilk olay `oturumlar`;
   - hook: orkestrasyon dışı skill → dosya yazılmaz; orkestrasyon → işaret eklenir, tekrar eklenmez; bozuk stdin → exit 0 ve boş stdout/stderr (subprocess ile çalıştırıp doğrula; sunucu başlatmayı test ortam değişkeniyle, ör. `AJAN_IZLEYICI_BASLATMA=0`, kapat; `%LOCALAPPDATA%` yerine test için `AJAN_IZLEYICI_VERI` ortam değişkeni ile veri klasörü geçilebilsin).

## Bitti tanımı
- `py -3 -m unittest discover -s tests -v` tamamen geçer (skip yok).
- `py -3 sunucu.py --pencere-yok --demo` başlar; `curl http://127.0.0.1:47321/api/oturumlar` demo oturumlarını döner; `/olaylar` canlı `ajan`/`adim` olayları akıtır. Sunucuyu test sonrası durdur.
- `py -3 sunucu.py --pencere-yok` gerçek `~/.claude/projects` üzerinde çalışıp `/api/oturumlar` döner (yalnız okur). Boşta CPU'yu kabaca ölç (ör. 20 sn `psutil` yoksa `wmic`/`typeperf` ya da `Get-Process` CPU süresi farkı) ve raporla.
- Rapor: yazılan dosyalar, test çıktısının son satırları, ölçümler, sözleşmeden sapma veya belirsizlik (sapma yapmadan önce dur ve raporla).
