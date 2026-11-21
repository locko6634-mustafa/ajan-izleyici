# Brief: arayüz (Opus)

Repo `C:/Users/Mustafa/Desktop/ajan-izleyici`. Önce `CLAUDE.md` ve `docs/sozlesme.md` (bağlayıcı veri sözleşmesi) dosyalarını oku. Sunucu (`sunucu.py`, `izleyici/`) hazır ve test edilmiş; ona dokunma, yalnız `web/` altında çalış. Git commit yapma. Tasarım işi: başlamadan `frontend-standartlari` ve `frontend-design` skill'lerini Skill aracıyla yükle ve uygula.

## Ne için
Mustafa, Claude Code'da "orkestrasyon şefi" çalışırken alt ajanların ne yaptığını görmek istiyor: hangi model, hangi görev, şu an ne yapıyor, kaç token harcadı, bitti mi. Kişisel, yerel bir araç; tek kullanıcı. Kardeş uygulaması "Vault Galaksi" (`C:/Users/Mustafa/Desktop/vault-galaksi/`, özellikle `css/tokens.css`, `css/hud.css`) ile aynı aileden görünmeli: siyah uzay, cam HUD paneller, ince beyaz çizgiler, Inter. Mustafa açıkça "çok sade olmasın, Vault Galaksi gibi biraz şaşalı dursun, göze hoş gelsin" dedi. Ama bilgisayarı yormamalı.

## Verilmiş kararlar (değiştirme)
- **Hep koyu tema.** Normal pencere (Chromium `--app` penceresi, ~1360×860; 1024 genişliğe kadar düzgün kalmalı, 900 altı tek sütun yeterli).
- **Yerleşim:** solda sohbet listesi (cam panel; her satırda başlık, proje, çalışan ajan sayısı rozeti, toplam token; orkestrasyon olmayan sohbetler ayrı ve soluk grupta; altta "Geçmiş" bölümü: biten orkestrasyonlar). Ana alanda üstte **yörünge sahnesi**, altında **ajan kartları**. Karta (ya da sahnedeki gezegene) tıklayınca sağdan açılan **detay paneli**: brief, canlı adımlar, sonuç raporu, token dökümü. Üstte seçili sohbet başlığı ve oturum toplam token.
- **Yörünge sahnesi (akılda kalan unsur):** şef ortada parlayan bir çekirdek; ajanlar yörüngede dönen ışıklı gezegenler, rengi modele göre: Opus mor `#a368f2`, Sonnet mavi `#2f89ff`, Haiku yeşil `#22df8f`, Fable turuncu `#ff7a24`, diğer gri; hata `#ff5d6c`. Şeften her çalışan ajana ince bir ışın; ajana `adim` olayı geldiğinde ışın boyunca şeften ajana bir ışık atımı akar. Ajan bitince gezegen yumuşakça söner, küçülür ve dış yörüngeye yerleşir; hata veren kırmızımsı bir hale ile kalır. Seyrek, yavaş yanıp sönen yıldız tozu arka plan. Canvas 2D, devicePixelRatio'ya göre net.
- **Ajan kartı:** sol kenarda model rengi şeridi, model adı, görev açıklaması, durum (çalışıyor animasyonlu nokta / bitti / hata / durduruldu), süre (çalışıyorsa canlı sayar), token toplamı, son adım tek satır. Kartlar şablon kart kiti gibi durmasın; cam, ince çizgi, hiyerarşi net.
- **Bildirim:** bir ajan `calisiyor` → `bitti`/`hata` geçişinde Web Notification (ilk açılışta izin iste; izin yoksa uygulama içi küçük toast). Pencere odaktayken yalnız toast.
- **Performans (zorunlu):** sahne etkinlik varken en çok 30 fps, 8 sn olay gelmezse 2 fps, `document.hidden` iken çizim yok; `prefers-reduced-motion`'da animasyonsuz statik çizim. DOM güncellemeleri hedefli (her olayda tüm listeyi yeniden kurma). Uzun süre açık kalacak: bellek sızıntısı yok (adım listeleri sınırlı, kopan SSE yeniden bağlanır).
- **Yazı:** `web/vendor/inter/` içindeki Inter (latin + latin-ext, Türkçe glifler), `@font-face` ile, `font-display: swap`. Ağdan hiçbir şey yüklenmez (CDN yok). Sayılar `tabular-nums`.
- **Metin:** tamamı Türkçe, sade son kullanıcı dili ("Çalışıyor", "Bitti", "Hata verdi", "Durduruldu", boş durumda "Şu an çalışan orkestrasyon yok. Orkestrasyon şefi kullanıldığında burada görünecek."). Teknik jargon yok. Token sayıları kısaltılmış (12,4 B gibi Türkçe biçim: bin = B, milyon = M) ve detayda tam.
- **Veri:** `fetch('/api/oturumlar')`, `/api/oturum/<sid>`, `/api/ajan/<sid>/<id>` ve `EventSource('/olaylar')` (`oturumlar`, `ajan`, `adim` olayları). Dinamik metin yalnız `textContent`; `innerHTML` ile veri basma.
- **Kod düzeni:** `web/index.html`, `web/css/` (tokens → base → bileşenler → responsive → motion), `web/js/` ES modules (ör. `ana.js`, `api.js`, `durum.js`, `sahne.js`, `liste.js`, `kartlar.js`, `panel.js`, `bildirim.js`, `bicim.js`). Global değişken, inline handler, inline script/style yok. Renk/aralık/radius/motion değerleri `:root` değişkenlerinde.
- **Erişilebilirlik:** semantik HTML, `lang="tr"`, tek `h1`, klavyeyle kart/sohbet seçimi, görünür `:focus-visible`, detay paneli ESC ile kapanır ve focus yönetimi doğru (`<dialog>` ya da uygun yerel API).

## Klişelerden kaçın
Her başlıkta BÜYÜK HARF etiket, ` · ` ile birleştirilmiş meta zincirleri, `→` ekli butonlar, küçük etiketler için monospace, aynı gölgeli yuvarlak kart kiti, rastgele gradyan lekeleri yok. Cesaret tek yerde: yörünge sahnesi. Gerisi disiplinli.

## Doğrulama (bitti tanımı)
- `py -3 sunucu.py --demo --pencere-yok` ile sunucuyu başlat (arka planda), yerleşik tarayıcı panelinde (`mcp__Claude_Browser__*`; Playwright MCP kullanma) `http://127.0.0.1:47321/` aç.
- Ekran görüntüleriyle kendi işini eleştir ve düzelt: 1360×860 ve 1024×768; canlı gezegen + atım animasyonu görünüyor mu, kart güncellemeleri, detay paneli, sohbet geçişi, geçmiş, hata ajanı, boş durum (gerçek veri: `py -3 sunucu.py --pencere-yok` farklı portta, `--port 47322`).
- Konsolda hata yok (`read_console_messages`). 60 sn açık bırakınca 8 sn sessizlikte fps düşüşünü ve gizliyken çizim durmasını kodda/ölçümle göster.
- İş bitince başlattığın sunucuları durdur.
- Rapor: dosyalar, ekran görüntülerinden gözlemler, bilinen eksikler, sözleşmeden sapma ihtiyacı (sapmadan önce dur ve raporla).
