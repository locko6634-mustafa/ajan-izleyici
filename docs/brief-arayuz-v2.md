# Brief: arayüz sürüm 2 (Opus)

Repo `C:/Users/Mustafa/Desktop/ajan-izleyici`. Oku: `CLAUDE.md`, `docs/sozlesme.md` (tamamı, özellikle "Sürüm 2 ekleri"), `docs/galaksi-gorsel-sartname.md` (Vault Galaksi'nin görsel/teknik şartnamesi; bu işin kalite referansı), mevcut `web/`. Tasarım işi: başlamadan `frontend-standartlari` ve `frontend-design` skill'lerini Skill aracıyla yükle. Yalnız `web/` altında yaz. Sunucu tarafı (`sunucu.py`, `izleyici/`, `tests/`) şu an paralel olarak başka bir ajanda güncelleniyor; ona dokunma. Git commit yok. Süreçleri yalnız kendi PID'inle durdur.

## Mustafa'nın isteği (kendi sözleriyle özet)
"Tasarım Vault Galaksi'nin aynısı olsun, kalite olarak onu istiyorum; orada yıldızlar var, burada güneş sistemi yapalım." Ayrıca: ajanların çalıştırdığı komutların çıktıları açılır-kapanır olsun, tıklayınca çıktı ve kodun tamamı açılsın. Seçtiği ek özellikler: şefin kendi adımları, dosya etki haritası, tekrar oynatma, fark (diff) görünümü, QA bağlantı çizgileri. Önceki geri bildirimleri: animasyon takılmasın (sabit aralıklı fps kısma yasak, `CLAUDE.md`), şefe tıklayınca panel açılsın (var, koru).

## 1. 3B güneş sistemi (ana iş)
- three.js `web/vendor/three/` altında hazır (0.187.0, `three.module.js` + `three.core.js`, MIT). `index.html`'e importmap ile bağla (`"three": "./vendor/three/three.module.js"`). Addon yok; parlama Galaksi'deki gibi shader'larla (Gauss düşümü, toplamalı karıştırma), post-processing yok.
- Şartnamenin 10. bölümündeki uyarlamayı uygula ve Galaksi'nin görsel dilini (renk uzayı, tone mapping yok, yıldız tozu, duman, derinlik hissi, kamera FOV/otomatik dönüş/uçuş, HTML etiketler, cam HUD) birebir taşı: şef = güneş (canlı yüzey shader'ı, korona), ajanlar = model rengindeki gezegenler (çalışıyor: parlak, kendi ekseninde dönen, hafif atmosfer; bitti: sönük, dış yörünge; hata: kırmızı hale; durduruldu: gri), yörünge halkaları, şeften gezegene adım olayında ışık atımı, seçilen gezegene kamera uçuşu.
- **QA bağlantıları:** `baglantilar` için iki gezegen arasında kavisli, akan kesikli ışık çizgisi (denetim ve düzeltme ayrı tonda) ve küçük bir açıklama (lejant).
- Mevcut 2B `web/js/sahne.js` → `sahne2d.js` olarak kalsın; WebGL açılamazsa ona düş. İki sahne aynı dışa API'yi sunsun (`sahneKur, sahneAjanlar, sahneAjan, sahneAtim, sahneSecimi` + gerekirse `sahneBaglantilar`). Şef seçimi `SEF_ID` (`durum.js`).
- **Performans (zorunlu):** sabit aralıklı fps kısma yok. Çalışan ajan, süren geçiş/atım/kamera uçuşu ya da son 8 sn içinde kullanıcı girdisi varsa her ekran yenilemesinde çiz; hiçbiri yoksa döngüyü tamamen durdur (son kare ekranda kalır). Pencere odak dışındayken DURMA (Mustafa paneli başka pencerede çalışırken izliyor); yalnız `document.hidden` iken dur. İlk kare koşulsuz çizilsin. DPR sınırı 2 ve Galaksi'deki uyarlamalı DPR düşürme. `prefers-reduced-motion`: tek statik kare, kamera uçuşu anında.
- Ölç: tarayıcı panelinde çizim süresi/kare (ms) ve boşta durunca 3 sn'de çizilen kare sayısı (0 olmalı).

## 2. Açılır adımlar, tam çıktı ve fark
- Detay panelindeki her adım tıklanınca açılır/kapanır (`<details>`/`<summary>` ya da `aria-expanded` düğme). Açılınca `/api/adim/<sid>/<ajanId>/<adimId>` ile tembel yükle: komutun/girdinin tamamı (Bash komutu düz, diğer araçlar okunaklı JSON), çıktının tamamı (kod için monospace burada doğru; uzun çıktıda kaydırılabilir alan, satır numarası, "kopyala" düğmesi, `ciktiKesildi` notu). Hata adımı kırmızı.
- `fark` varsa satır bazlı diff görünümü (eklenen yeşil, silinen kırmızı, dosya adı başlıkta). Diff'i istemcide hesapla (küçük metinlerde LCS satır farkı; çok büyükse eski/yeni yan yana bloklar). Tümü `textContent` ile.
- Aynı adım bileşeni şef adımlarında da kullanılsın.

## 3. Şef paneli genişletmesi
Güneşe tıklayınca açılan panel (mevcut `panelSefAc`) şunları da göstersin: şefin kendi adımları (açılır), **Dosya etki haritası** (`/api/oturum/<sid>/dosyalar`: dosya yolu, okuyan/yazan ajanlar model renginde küçük işaretlerle, `cakisma` olan dosyalar en üstte uyarıyla; dosyaya tıklayınca o dosyaya dokunan ajanlar vurgulanır).

## 4. Tekrar oynatma
- Üst başlıkta "Tekrar oynat" düğmesi (ajanı olan her oturumda). Açılınca sahnenin altında ince bir zaman şeridi: oynat/duraklat, hız (1×, 4×, 16×, 64×), sürüklenebilir konum, geçen/toplam süre, "Canlıya dön". `/api/oturum/<sid>/kayit` verisiyle sahne, kartlar ve atımlar o ana göre sürülür; canlı SSE olayları bu sürede sahneye uygulanmaz (durumda biriktirilir), canlıya dönünce güncel durum yüklenir. Klavye: boşluk oynat/duraklat, ESC canlıya dön.

## 5. Genel
- Görsel dil bütün arayüzde Galaksi ile tutarlı (cam paneller, tipografi, renk tokenları şartnamedeki değerlere hizalanır). Mevcut kart/liste/panel yapısı korunur; gerekirse rafine edilir.
- `innerHTML` yok, inline script/style yok, metinler Türkçe ve sade.
- Sunucu tarafı paralel geliştirildiği için yeni uç noktalar başta olmayabilir: önce sahneyi ve bileşenleri sözleşmeye göre yaz; uç noktalar hazır olunca (`/api/oturum/<sid>` cevabında `sef` alanı görünür) `py -3 sunucu.py --demo --pencere-yok --port 47352` ile uçtan uca dene. Demo; şef adımları, çok satırlı/hatalı/uzun çıktılar, Edit/Write farkları, dosya çakışması ve QA/düzeltme bağlantısı üretecek.

## Doğrulama (bitti tanımı)
- Yerleşik tarayıcı panelinde (Playwright MCP değil) 1360×860 ve 1024×768 ekran görüntüleriyle kendi işini Galaksi şartnamesine karşı eleştir ve düzelt. Konsolda hata yok.
- Senaryolar: canlı demo (atımlar, gezegen geçişleri), güneşe tıklama → şef paneli + dosya haritası + şef adımları, bir Bash adımını açma (tam çıktı), Edit adımı farkı, QA çizgileri, tekrar oynatma (64× ile baştan sona, canlıya dönüş), WebGL yokken 2B'ye düşüş (`?webgl=0` gibi bir test anahtarı koyabilirsin), gerçek veri (`--port 47353`, yalnız okuma).
- Ölçümler: kare başına çizim ms, boşta 3 sn'de kare sayısı.
- Rapor: dosyalar, son 1360×860 ekran görüntüsünün dosya yolu (Mustafa'ya gönderilecek), ölçümler, bilinen eksikler, sözleşmeden sapma ihtiyacı (sapmadan önce dur ve raporla).
