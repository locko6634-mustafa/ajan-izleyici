# Brief: sunucu sürüm 2 (Sonnet)

Repo `C:/Users/Mustafa/Desktop/ajan-izleyici`. Önce `CLAUDE.md`, sonra `docs/sozlesme.md` dosyasının tamamını (özellikle sondaki "Sürüm 2 ekleri") oku; sözleşme bağlayıcı. Yalnız Python 3.12 stdlib. Dokunabileceğin dosyalar: `sunucu.py`, `izleyici/*.py`, `tests/*.py`. `web/` başka bir ajanda, DOKUNMA. Git commit yok. `~/.claude` altına asla yazma. Süreçleri yalnız kendi başlattığın PID ile durdur, isimle süreç öldürme.

## Yapılacaklar (sırayla)
1. **Adım kimliği ve dosya:** `Adim`'e `id` ve `dosya` alanlarını ekle (sözleşme). Okuyucu her adım için kaynağını hatırlasın: `tool_use` satırının ve eşleşen `tool_result` satırının **byte ofsetleri** (`_adim_konum[id] = (tool_use_ofset, tool_result_ofset|None)`). Bellekte çıktı metni tutma.
2. **`GET /api/adim/<sid>/<ajanId>/<adimId>`:** ofsetlerden iki satırı `seek` ile okuyup `girdi`, `cikti` (200 000 karakter sınırı, `ciktiKesildi`), `hata`, `fark` döndür. Ajan okuyucusu bellekten boşaltılmışsa (bitmiş oturum) yeniden kur. Bulunamazsa 404.
3. **Şef okuyucusu:** ana `<sid>.jsonl` için `AjanOkuyucu` benzeri bir okuyucu (ortak kodu yeniden kullan, kopyalama): `isSidechain` true olmayan satırlar; id `"__sef__"`, `aciklama` "Şef", `tur` "sef", model ana konuşmanın son `message.model`'inden. Brief yok. Durum: jsonl son 2 dk içinde değiştiyse `calisiyor`, değilse `bitti`. Büyük dosya: ilk okuma tek seferde ama 2 MB'tan büyük satırlar `json.loads` yapılmadan atlanır (satır uzunluğuna bak). `ADIM_TAVAN` aynı. Depo şef okuyucusunu yalnız listede görünen oturumlar için tutsun; bitmiş/sıcak olmayan oturumlarda boşaltma kuralı aynen uygulansın.
   - `/api/oturum/<sid>` cevabına `sef` ve `baglantilar` ekle. SSE `ajan`/`adim` olayları şef için de yayınlansın.
4. **Bağlantı sezgisi:** sözleşmedeki kuralı `izleyici/baglanti.py` içinde saf fonksiyon olarak yaz (`baglantilari_bul(ajanlar, brief_basi, yazma_var) -> list`), birim testleriyle (QA → birden çok yazar; düzeltme → son QA; eşleşme yok; Türkçe büyük/küçük harf: "Bağımsız QA denetimi", "QA düzeltmeleri").
5. **`GET /api/oturum/<sid>/dosyalar`** ve **`GET /api/oturum/<sid>/kayit`**: sözleşmedeki gibi. Kayıt, ajan okuyucularındaki adım özetlerinden kurulur (gerekirse boşaltılmış okuyucuyu yeniden kur); 5000 üstü olay eşit aralıklı seyreltilir.
6. **Demo (`izleyici/demo.py`):** demo artık şunları da üretsin ki arayüz test edilebilsin: ana `<sid>.jsonl` ile şef adımları (Read, Bash, Agent çağrıları); alt ajanlarda gerçekçi `tool_result` çıktıları (çok satırlı komut çıktısı, bir hata çıktısı, uzun bir çıktı ~3000 satır); `Edit` ve `Write` adımları (`old_string/new_string` ile birkaç satırlık gerçekçi kod farkı); iki ajanın aynı dosyaya yazdığı bir çakışma; açıklaması "Bağımsız QA denetimi" olan bir QA ajanı ve "QA düzeltmeleri" olan bir düzeltme ajanı (bağlantı oluşsun).
7. **Statik dosya:** `web/vendor/three/three.module.js` ve `three.core.js` doğru `text/javascript` ile sunuluyor mu, test ekle (dosyalar repoda var).
8. **Testler:** her yeni davranış için test; mevcut 52 test geçmeye devam etsin. Hiç skip yok.

## Bitti tanımı
- `py -3 -m unittest discover -s tests -v` tamamen geçer.
- `py -3 sunucu.py --demo --pencere-yok --port 47350` ile: `/api/oturum/<sid>` içinde `sef` ve `baglantilar` dolu; bir Bash adımı için `/api/adim/...` tam çıktı döner; Edit adımı için `fark` dolu; `/dosyalar` içinde `cakisma: true` bir kayıt var; `/kayit` olayları sıralı. curl çıktılarının kısa özetini raporla. Sunucuyu durdur.
- Gerçek veri (`--port 47351`, yalnız okuma): bu oturumun (`81467e0d-a29c-4d65-994a-ffba7b9ae9e0`) şef adımları ve bağlantıları geliyor mu, ana jsonl'in ilk okunma süresi ve sunucunun bellek kullanımı (MB) — raporla.
- Rapor kısa ve Türkçe: değişen dosyalar, test sayısı, ölçümler, sözleşmeden sapma ihtiyacı (sapmadan önce dur ve raporla).
