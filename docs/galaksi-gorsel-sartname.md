# Vault Galaksi görsel şartnamesi (ajan-izleyici sahnesi için)

Kaynak: `C:/Users/Mustafa/Desktop/vault-galaksi/` (kurulu kopya `C:/Users/Mustafa/AppData/Local/IkinciBeyin/`, `js/scene/` iki yerde birebir aynı; `diff -rq` ile doğrulandı). Satır numaraları vault-galaksi deposundaki dosyalara göredir. İnceleme salt okunurdur; Galaksi'de hiçbir şey değiştirilmedi.

## 0. Özet: bu sahne neden "kaliteli" görünüyor

1. **Post-processing yok.** EffectComposer, bloom, FXAA kullanılmıyor (`js/scene/` içinde `three/addons` importu yok). Parlama tamamen parça shader'larında Gauss düşümü (`exp(-d2*k)`) + **toplamalı (One/One) karıştırma** ile üretiliyor. Bloom parametresi olmadığı için bloom strength/radius/threshold değeri de yok.
2. **Tek renk, tek sıcak vurgu.** Zemin saf siyah, yıldızlar/çizgiler sıcak-beyaz `(1.0, 0.965, 0.92)`; renkli olan tek öğe kara deliğin amber/altın diski. Bütün parlaklık hiyerarşisi alfa ile kuruluyor.
3. **Fiziksel ipuçları:** kara delikte gerçek ışın bükme (Verlet integrasyonu), Doppler parlaması, foton halkası; sürü noktaları Kepler hızıyla (`r^-1.5`) dönüyor.
4. **Derinlik:** perspektif kamera + nokta boyutunun mesafeyle `clamp(330/derinlik, 0.8, 1.7)` ölçeklenmesi + 3 katmanlı arka plan (uzak toz kabuğu, duman kabuğu, galaksi tozu) + kamerayı izleyen paralaks.
5. **Sakin hareket:** 0.03 rad/s otomatik dönüş, ataletli sürükleme, 1.7 sn `easeInOutCubic` uçuşlar, 2.6 sn açılış belirmesi.
6. **HTML etiketler** (canvas metni değil): Inter 12px/600, siyah text-shadow, çakışma önleyici yerleşim.

## 1. Three.js kaynağı

| Konu | Değer | Kaynak |
|---|---|---|
| Sürüm | `three@^0.187.0`, kurulu `0.187.0` | `package.json` dependencies; `IkinciBeyin/node_modules/three/package.json` |
| Yükleme | importmap: `"three": "./node_modules/three/build/three.module.js"`, `"three/addons/": "./node_modules/three/examples/jsm/"` | `index.html:14-21` |
| `vendor/` | Yalnız `cm.js`, `md.js` (CodeMirror, markdown-it); three vendor'da **yok** | `vendor/`, `tools/bundle-vendor.mjs` |
| Masaüstü deposu | `node_modules` yok (Windows'ta kurulmamış); çalışan kopya `IkinciBeyin/node_modules` | `ls` |
| Kullanılan dosyalar | `build/three.module.js` (658 KB) **ve** onun içe aktardığı `build/three.core.js` (1.47 MB). `three.module.min.js` bu sürümde `build/` altında yok | `three.module.js` içinde 2× `from './three.core.js'` |
| Addon kullanımı | Yok (postprocessing klasörü kurulu ama hiç import edilmiyor) | `grep three/addons js/scene` boş |
| Lisans | MIT, "Copyright © 2010-2026 three.js authors" | `node_modules/three/LICENSE`, `three.core.js` başlığı `SPDX-License-Identifier: MIT` |

Sahneyi besleyen yer: `js/app.js:260-270` `createGalaxy(sceneEl, data, {onPageClick, onGroupFocus, onHome, onFps})`; veri `data/graph.json` (`js/app.js:11,18`). Ayarlar: `lowPower` ve `arkaPlanda` açılışta uygulanır (`js/app.js:276-277`), HUD düğmesi `setBackground` çağırır (`js/app.js:84-86`). Not çalışma alanı açılınca `scene.setActive(false)` (`js/app.js:186`).

## 2. Renderer ve renk

| Ayar | Değer | Kaynak |
|---|---|---|
| `WebGLRenderer` | `antialias: true, alpha: false, powerPreference: 'high-performance'` | `js/scene/index.js:30-31` |
| Clear | `0x000000`, alfa 1 | `index.js:32` |
| Renk uzayı | `outputColorSpace = THREE.LinearSRGBColorSpace` (sRGB dönüşümü yok: shader'daki sayılar doğrudan ekrana gider) | `index.js:33` |
| Tone mapping | `THREE.NoToneMapping`; yalnız kara delik shader'ı kendi içinde `C = 1 - exp(-C * uExposure)`, `uExposure = 1.6` | `index.js:34`, `blackhole.js:164,178` |
| Pixel ratio | `min(devicePixelRatio, 2, prCap)`; uyarlanabilir (bkz. §8) | `index.js:109` |
| Kamera | `PerspectiveCamera(FOV 45, aspect, near 0.5, far 6000)` | `index.js:9,41` |
| Ortak malzeme kuralı | Tüm nokta/çizgi malzemeleri `ShaderMaterial`, `transparent:true, depthWrite:false, depthTest:false`, `CustomBlending One/One` (toplamalı). Sıralama `renderOrder` ile | `stars.js:119-124`, `backdrop.js:111-112`, `comets.js:44-48` |
| Çizim sırası | duman −10, uzak toz −9, kuyruklu yıldız yörüngesi 1, kara delik 2, sürü 3, galaksi tozu 3, takımyıldız çizgileri 4, yıldızlar 5, kuyruk 6, kuyruklu yıldız başı 7 | `backdrop.js:76,116`, `comets.js:73,96,130`, `blackhole.js:190,282`, `stars.js:153,155,182` |
| Fragment çıktısı | Önceden çarpılmış: `gl_FragColor = vec4(renk * a, a)` | `stars.js:62` vb. |

Kural: derinlik testi kapalı olduğu için örtme yok; "arkada kalma" etkisi kara delik maskesi (`bhClear`) ve alfa ile sahteleniyor.

## 3. Yıldızlar (fikir noktaları) — `js/scene/stars.js`

Tek `THREE.Points` + `BufferGeometry` (öznitelikler: `aSize, aBright, aPhase, aGroup, aPage, aSpike`), tek draw call. Instancing yok, gerek de yok.

**Vertex** (`stars.js:29-41`):
```glsl
float att = clamp(330.0 / max(1.0, -mv.z), 0.8, 1.7);            // mesafe ölçeği
float tw  = 1.0 + uTwinkle * 0.28 * sin(uTime * (0.6 + fract(aPhase*7.13)*1.6) + aPhase*37.0);
float g   = mix(1.0, mix(0.035, 1.0, inF), uDim);                 // odak dışı → %3.5
float hl  = (aPage > -0.5 && abs(aPage - uHlPage) < 0.5) ? uHl : 0.0;
vA = aBright * tw * g * (1.0 + hl*0.9) * uFade * max(bhClear(position), hl);
gl_PointSize = aSize * att * uPR * (1.0 + hl*0.35);
```
- Yanıp sönme: genlik ±%28, frekans 0.6–2.2 rad/s, faz altın oranla (`phase = i*0.618034 % 1`, `stars.js:135`). `lowPower`/reduced-motion'da `uTwinkle = 0` (`index.js:481-482`).

**Fragment** (`stars.js:43-63`): çekirdek + hale + (önemli yıldızlarda) 4 kollu kırınım çivisi.
```glsl
float k = vSpike > 0.5 ? 70.0 : 16.0;
float core = exp(-d2 * k) * 1.25;
float halo = exp(-d2 * (vSpike > 0.5 ? 14.0 : 4.5)) * 0.3;
sp = (exp(-ay*55.0)*exp(-ax*3.2) + exp(-ax*55.0)*exp(-ay*3.2)) * 0.55;   // yalnız spike
float a = (core + halo + sp) * (1.0 - d2) * vA;
gl_FragColor = vec4(vec3(1.0, 0.965, 0.92) * a, a);
```

**Boyut/parlaklık** (`layout.js:177-188`, CSS px, `att` ve `uPR` ile çarpılır):
| Tür | aSize | aBright |
|---|---|---|
| Çapa, çivili (`deg>=6` veya `nI>=6`, %75 olasılık) | 18 + min(6, deg·0.3) | min(1, 0.78 + 0.05√deg + 0.1r) |
| Çapa, tek fikirli | 6 | 0.5–0.8 |
| Çapa, normal | 8 + min(3, deg·0.15) | 0.78–1 |
| Alt fikir | 5–7.2 | 0.42–0.82 |
| Galaksi tozu (2600 adet) | 2.6–4.8 | 0.18–0.68 (`r*r` dağılım) |

**Takımyıldız çizgileri** (`stars.js:65-109`, `layout.js:190-207`): `LineSegments`, renk `(1.0, 0.97, 0.93)`, sayfa içi alfa 0.3; sayfalar arası bağ 0.085 (aynı grup) / 0.05 (farklı) × `clamp(3.2/√deg, 0.3, 1)`. Vurguda alfa ×(1+2.2·hl). Merkeze yakın parça `smoothstep(22, 48, length(vW))` ile söner. Odak dışında %2.

**Kara delik maskesi `bhClear`** (`stars.js:16-25`): yıldızın kara delik yönündeki izdüşüm uzaklığı; arkadakiler gölge yarıçapında (`uShadowR = 9.6`) tamamen, öndekiler `uClearR = 40` içinde 0.12'ye kadar soluklaşır (`stars.js:114`). CPU karşılığı seçimde kullanılır (`index.js:228-239`).

## 4. Kara delik — `js/scene/blackhole.js`

**Teknik:** kameraya dönük tek dörtgen (`PlaneGeometry(2,2)`), vertex shader'da sınır küresini tam kaplayacak boyda billboard (`blackhole.js:9-19, 205-213`); fragment'te ışın küreye girer, 150 adıma kadar **hız-Verlet** integrasyonu ile Schwarzschild benzeri bükülür, ince diski (y=0) kestiği her noktada örnekler.

| Sabit | Değer | Kaynak |
|---|---|---|
| `RS` (dünya biriminde rs) | 5.9 | `:6` |
| `RB` sınır küresi | 9.5 rs | `:7` |
| `RIN` / `ROUT` disk iç/dış | 1.78 / 7.8 rs | `:32-33` |
| `LENS` bükme gücü | 0.62 (1 = gerçek) | `:34` |
| Adım sayısı | ≤150, `dt = clamp(0.06·k·r√r, 0.02, 0.85k)` | `:122,127` |
| Pozlama | `uExposure = 1.6`, `C = 1-exp(-C·1.6)` | `:164,178` |
| Yönelim | Euler(−0.05, 0, −0.1) | `:193` |
| Kameranın en yakın mesafesi | `RB·RS·1.25 ≈ 70` | `:215` |
| Karıştırma | `One / OneMinusSrcAlpha` (premultiplied over) | `:185-186` |

Kritik parçalar:
```glsl
vec3 acc = -1.5 * LENS * h2 * pos / (r*r*r*r*r);     // bükme ivmesi (:128)
// Doppler (:84-89)
float beta = 0.48 * sqrt(RIN / r);
float g = 1.0 / (gam * (1.0 - beta * cosT));
float boost = pow(g, 3.2);
// renk rampası (:91-95)
brown (0.42,0.25,0.13) → amber (0.98,0.62,0.30) → hot (1.0,0.92,0.80)
// foton halkası (:156-159)
ring = exp(-pow((bimp - bc*1.012)/0.025, 2.0));  C += ring * vec3(1.0,0.88,0.7) * 0.6;
// yakalanan ışın: neredeyse siyah ama saf siyah değil (:151) vec3(0.075,0.066,0.058)
```
- Disk dokusu: 3 oktav değer gürültüsü + iki "ridge" katmanı, azimut boyunca gerilmiş lifler (`fibers`, `:51-57`); dönme `omega = -0.65·r^-1.5`, 14 sn periyotlu iki fazın çapraz geçişiyle kaymasız akış (`:75-80`).
- Hacimsel sis: diskin üst/altında iki Gauss kalınlık (`hz`, `hz2`), renk `(1.0,0.78,0.52)` (`:136-138,154`).
- Sıcak hale: `(1.0, 0.72, 0.42) × 0.15` (`:161-163`).
- Uyarlanabilir maliyet: `uStepK = clamp(0.85 + halfPx/500, 1, 2.2) × quality` — ekranda büyüdükçe adım seyrelir (`:208-210`).

**Sürü (swarm)** (`blackhole.js:219-284`): 24 halka × 230 = 5520 nokta, yarıçap 12.5–54.5 birim, açısal hız `0.3·(r/16)^-1.5`, halkalar her zaman bakış düzleminde (billboard daire). Boyut `(2 + aB·1.8)·att·uPR`, renk `(0.97,0.95,0.92)`, fragment `exp(-d2*4)*(1-d2)`. İç halkalar yoğun (`fill = 0.42 + 0.5(1-f)`).

## 5. Arka plan, duman, kuyruklu yıldız

**Duman** (`backdrop.js:7-80`): açılışta CPU'da üretilen 2 adet 256² `CanvasTexture` (5 oktav periyodik değer gürültüsü, eşik `(s-0.38)/0.34`, yumuşak radyal kenar). 20 `Sprite`, Fibonacci küresiyle 1700 yarıçaplı kabukta, ölçek 2000–3000, renk `0xb0b0b0`, `AdditiveBlending`, opaklık `0.03 + 0.62·dens²` (yönsel yoğunluk: bir yan daha bulutlu), dönüş ±0.005 rad/s (`lowPower`'da durur).

**Uzak toz** (`backdrop.js:82-116`): 2600 nokta, r = 2000 küre, boyut `(1.2 + aB·1.5)·pr`, parlaklık `0.12 + 0.45·r³`, gri. Her karede `far.position = camera.position × 0.9` (`:122`) → neredeyse sonsuz uzaklık paralaksı.

**Kuyruklu yıldızlar** (`comets.js`): 8 adet, yörünge yarıçapı `138 + i·8 + r·12`, eğim 10°–70°, hız 0.045–0.095 rad/s (%30 ters yön), kuyruk yayı 0.55–1.1 rad.
- Kuyruk: 96 noktalı 3 tel (`STRANDS [[0,1],[-0.32,0.45],[0.32,0.45]]`), alfa `(1-s)^1.8`, yan teller ayrıca `(1-s)^3` (`:5-6, 54-65`). Her karede CPU'da güncellenir (`DynamicDrawUsage`).
- Tam yörünge çizgisi: 160 parça, alfa **0.014** (zar zor görünür) (`:75-90`).
- Baş: 9 px nokta, `exp(-d2*22) + exp(-d2*5)*0.25` (`:114-123`).
- Kameraya yakın parça `smoothstep(40, 120, mesafe)` ile söner (`:17,113`); grup odağında %10'a iner (`index.js:492`).

## 6. Kamera ve etkileşim — `js/scene/index.js`

| Parametre | Değer | Kaynak |
|---|---|---|
| Küresel koordinat | `theta, phi, dist, target`; `phi` ∈ [−1.45, 1.45] | `:87-96, 121-133, 178` |
| Başlangıç açısı | `HOME_PHI = 0.1` (neredeyse yandan) | `:10` |
| Otomatik dönüş | `0.03 rad/s` (duraklat/reduced-motion'da 0) | `:11, 465` |
| Sürükleme | 0.0052 rad/px, 4 px eşikten sonra; atalet `vθ = -dx·k·60`, sönüm `exp(-dt·4.5)` | `:174-179, 459-464` |
| Tekerlek | `distGoal *= exp(dy·0.0011)`, sınır [20, 1100]; yumuşatma `exp(-dt·7)` | `:213-214, 467-469` |
| Ev mesafesi | galaksiyi (R=100) ekranın %86'sına sığdıran `homeDist()` | `:99-104` |
| Uçuş | `flyTo(goal, 1.7 sn)`, `easeInOutCubic`, açı en yakın 2π katına | `:21, 136-144, 449-457` |
| Grup odağı | hedef = centroid×0.55, `dist = clamp(extent·2.6+70, 170, home·0.95)`, θ+0.5 rad yan açı | `:553-566` |
| Sayfa odağı | teğet yönden bakış (kara delik arkaya düşmesin), `dist = 32` (yıldız) / `clamp(r·8,40,64)` | `:568-592` |
| Sıfırla | 1.8 sn | `:593-597` |
| Kara delik sınırı | kamera `minCameraDist` içine girmez | `:128-130` |
| Açılış | `fadeT` 2.6 sn `easeInOut`; canvas CSS opacity 2.4 sn; etiket katmanı 1.6 sn, 0.9 sn gecikme | `:445`, `labels.js:5,9` |

**Seçim (picking)** (`:243-269`): GPU picking yok; CPU'da her yıldız `project(camera)` ile ekrana izdüşürülür, ±40 px kutu ön elemesi, isabet yarıçapı `max(7, size·att·0.3 + 4)`, skor `(d/hitR + 0.15)/(0.35 + görünürlük) + derinlik·1e-5` (yakın+parlak+öndeki kazanır). Fare seçimi en fazla 30 Hz (`PICK_INTERVAL = 33`).

**Vurgu:** üzerine gelinen/seçili sayfa `uHl` ile 10/sn hızında (`exp(-dt·10)`) parlaklık ×1.9, boyut ×1.35, çizgiler ×3.2; grup odağında diğerleri `uDim` ile 4/sn hızında %3.5'e iner (`:472-479`). Ayrı halka (ring) çizimi yok; vurgu tamamen parlaklık/boyut.

**Etiketler HTML** (`labels.js`): `.gx-layer` mutlak konumlu katman; grup etiketi `12px/600 rgba(255,255,255,.94)` + sayı `10px rgba(190,190,190,.62)`, `text-shadow: 0 0 6px rgba(0,0,0,.85), 0 0 2px rgba(0,0,0,.9)`. "Ana Sayfa" hapı kara delik gölgesinin hemen altında: `rgba(38,38,40,.82)`, 1px `rgba(255,255,255,.06)`, `border-radius 999px` (`labels.js:20-24`, yer `index.js:327-332`). Tooltip `rgba(28,28,30,.88)`, radius 8px, 11.5px, 0.15 sn geçiş (`labels.js:25-29`).
Yerleşim (`index.js:317-365`): yakındaki etiket önce; çakışırsa `DY_STEPS [0, ±0.55, ±1, ±1.5]×h` dener, yer yoksa opaklık ×0.1; derinliğe göre opaklık `clamp(0.92 - 0.35·rel, 0.5, 1)`. DOM yalnız değer değişince (yarım piksele yuvarlanmış) yazılır, yalnız kamera oynayınca yeniden hesaplanır.

## 7. Palet ve HUD camı

Sahne renkleri (lineer, shader içinde):
| Öğe | RGB |
|---|---|
| Zemin | #000 |
| Yıldız | (1.0, 0.965, 0.92) |
| Çizgi | (1.0, 0.97, 0.93) |
| Sürü / kuyruklu yıldız | (0.97, 0.95, 0.92) / (1.0, 0.98, 0.95) |
| Disk rampası | (0.42,0.25,0.13) → (0.98,0.62,0.30) → (1.0,0.92,0.80) |
| Foton halkası / hale / sis | (1.0,0.88,0.7) / (1.0,0.72,0.42) / (1.0,0.78,0.52) |
| Duman | 0xb0b0b0 toplamalı |

HUD tokenları (`css/tokens.css`): `--c-hud-fill rgb(22 22 23/.82)` (:25), `--c-hud-line rgb(255 255 255/.07)` (:27), `--c-glass rgb(19 19 21/.9)` (:29), `--blur-hud blur(12px)` (:118), `--blur-glass blur(22px) saturate(1.1)` (:119), `--shadow-glass 0 30px 80px rgb(0 0 0/.55)` (:120), `--ease cubic-bezier(0.2,0.7,0.2,1)` (:123). Vurgu renkleri `--c-orange #ff7a24, --c-green #22df8f, --c-blue #2f89ff, --c-purple #a368f2` (:51-56) — ajan-izleyici'nin model renkleriyle birebir aynı.
HUD (`css/hud.css`): hap 33px yükseklik, `backdrop-filter: var(--blur-hud)`, 1px çizgi, hover'da çizgi `.2` (:171-203); alt araç çubuğu 44px, alttan 25px (:242-256); dokunma alanı `::before` ile ≥44px (:193-197, 273-277).

## 8. Performans kuralları

| Kural | Değer | Kaynak |
|---|---|---|
| Normal hız | 60 fps hedef ızgarası (144 Hz ekranda da ~60) | `index.js:13, 408-413` |
| Düşük güç / girdisizlik | 30 fps; girdi yoksa `AMBIENT_AFTER = 8000 ms` sonra (yorum "20 sn" diyor ama sabit 8 sn) | `:14-16, 409-410` |
| Girdi gelince | anında 60'a döner (`nextDue = 0`) | `:512-517` |
| Duraklatılmış + hareketsiz | döngü tamamen durur, yalnız `invalidate()` ile tek kare | `:393-406` |
| Sekme gizli | `visibilitychange` → durur | `:504-505` |
| Pencere odak dışı | durur; yalnız fare üstündeyse 3 sn çizer; `arkaPlanda` (`setBackground(true)`) açıksa sürer | `:375-379, 507-510, 607` |
| Görünmüyor | `setActive(false)` → durur | `:611-613` |
| Uyarlanabilir kalite | tam hız hedeflenirken 3 sn üst üste < 50 fps → `prCap -= 0.25` (taban 1), sonra `bhQuality += 0.4` (≤1.8); geri yükseltme yok | `:432-439` |
| `lowPower` | 30 fps, twinkle ve duman dönüşü kapalı | `:481-482, 616` |
| reduced-motion | zaman akmaz (disk, sürü, kuyruk durur), otomatik dönüş yok | `:26, 444, 465` |
| Bellek | Döngüde ayırma yok (sabit `Vector3`, `Float32Array` kutular), `setData` eski geometri/malzemeyi `dispose()` eder, `dispose()` `forceContextLoss` dahil her şeyi bırakır | `:67-70, 642-663` |
| Draw call | ~30 (20 duman sprite'ı + uzak toz + 3 kuyruklu yıldız + kara delik + sürü + toz + çizgiler + yıldızlar); instancing yok, her nokta kümesi tek `Points` | — |
| fps raporu | `onFps(n)` her saniye; durunca `0` | `:388-390, 425-431` |

## 9. Görüntüden gözlemler

Çalıştırma: `IkinciBeyin` dizininde `py -3 -m http.server 8765 --bind 127.0.0.1`, sayfa `js/scene/_dev/test.html?data=fake&fill=1`. `data/graph.json` yok; `?data=fake` ile `_dev/fake-data.js` 168 sayfalık sahte veri üretiyor ve sahne sorunsuz çalışıyor, konsol hatası yok. **Not:** gömülü tarayıcı paneli odakta olmadığı için ilk ekran tamamen siyahtı (`document.hasFocus() === false` → döngü hiç başlamadı); `api.setBackground(true)` ile görüntü geldi. Bu, odak kuralının fiilen çalıştığını doğruluyor; ajan-izleyici penceresi de açılışta odaksız kalabilirse ilk kareyi en az bir kez koşulsuz çizmek gerekir.

- **Genel görünüm:** saf siyah zemin üstünde yüzlerce sıcak-beyaz nokta ve çok ince, gri bir ağ. Parlaklık hiyerarşisi belirgin: çivili çapa yıldızları küçük beyaz "artı" gibi parlıyor, alt fikirler toz gibi. Renk sıcaklığı nötr-sıcak (hafif krem), mavi ton yok.
- **Kara delik:** ekranın tek renkli öğesi. Altın/amber disk sol tarafta (Doppler) belirgin biçimde daha parlak ve beyaza kaçıyor, sağda bakır-kahveye düşüyor; diskin üst kısmı ışın bükmeyle gölgenin üstünden dolanıyor (Interstellar görünümü). İnce, beyaz-sıcak foton halkası gölgeyi kusursuz çiziyor; gölge saf siyah değil, çok koyu gri. Çevresindeki sürü noktaları eşmerkezli, ince "toz halkaları" gibi.
- **Derinlik:** yakın yıldızlar 1.7 kata kadar büyüyor, uzaklar 0.8'e iniyor; duman çok soluk, sağ-alt köşede hafif gri bulut olarak seçiliyor; uzak toz kabuğu neredeyse sabit duruyor. Kuyruklu yıldız kuyrukları uzun, ince, beyaz yaylar halinde kadrajı kesiyor.
- **Grup odağı:** seçilen grubun takımyıldızları net, geri kalan her şey neredeyse kayboluyor; kara delik ve sürü kadrajda kalıyor; etiketler gizleniyor. Kontrast yüksek, dikkat tek noktada.
- **Etiketler:** beyaz yarı kalın isim + gri küçük sayı, arka plansız; kara delik altında koyu cam "Ana Sayfa" hapı.

## 10. Güneş sistemine uyarlama önerileri

### 10.1 Önce iki kural çelişkisi
1. `ajan-izleyici/CLAUDE.md` "Arayüz Vanilla HTML/CSS/ES modules, **Canvas 2D**; npm, framework, CDN yok" diyor. three.js'i `web/vendor/` altına almak npm/CDN kuralını bozmaz (dosya depoda, bağımlılık kurulmaz) ama "Canvas 2D" ifadesi değişmeli: CLAUDE.md'ye "Sahne: three.js r187, `web/vendor/three/` (MIT), WebGL" yazılmalı. WebGL yoksa (`WebGLRenderingContext` yok ya da `getContext` başarısız) mevcut Canvas 2D sahnesine düşmek en güvenlisi; bu yüzden `sahne.js` silinmeden `sahne2d.js` olarak kalabilir.
2. Aynı dosya "Sabit aralıklı fps kısma (eski 30/2 fps) takılmaya yol açtı, geri getirme" diyor. Galaksi'nin **8 sn girdisizlikte 30 fps** kuralı bununla çelişir; **taşınmamalı**. Taşınacak olanlar: çalışan ajan ya da süren animasyon yoksa döngüyü tamamen durdurmak, gizli sekmede durmak, odak dışında durmak (isteğe bağlı `arkaPlanda`), DPR ≤ 2 ve uyarlanabilir DPR düşürme.

### 10.2 Ölçek ve sahne iskeleti
- Dünya birimi Galaksi ile aynı tutulursa tüm sabitler (att = 330/derinlik, FOV 45, ev mesafesi formülü) aynen çalışır. Önerilen: güneş yarıçapı ≈ 6 birim (RS 5.9 ile eş), iç yörünge (çalışan) 28–60, dış yörünge (biten/duran) 75–100, sistem yarıçapı `SYS_R = 100` (`GALAXY_R` yerine).
- Disk düzlemi XZ, kamera `HOME_PHI` 0.1 yerine **0.35–0.45** (yörüngeler elips olarak okunsun; mevcut Canvas sahnesindeki `EGIM = 0.36` hissi).
- Arka plan: `backdrop.js` aynen alınabilir (duman + uzak toz). Kuyruklu yıldızlardan 2–3 tanesi, alfa yarıya indirilerek atmosfer için tutulabilir; 8 tanesi ajan gezegenleriyle dikkat yarıştırır.
- Renderer ayarları §2 ile birebir: `LinearSRGBColorSpace`, `NoToneMapping`, toplamalı `ShaderMaterial`'lar, `depthTest:false`. Bloom eklenmemeli; Galaksi'nin görünümü bloom'suz ve ek pass DPR 2'de maliyeti ikiye katlar.

### 10.3 Güneş (şef)
Kara delik dörtgen tekniğinin ucuz bir eşi: kameraya dönük tek dörtgen, fragment'te analitik küre (ışın bükme yok, döngü yok).
- Disk: `mu = sqrt(1 - (r/R)^2)`; kenar kararması `I = 1 - 0.6(1 - mu)`; granülasyon için `blackhole.js` içindeki `vnoise` 3 oktav, küre yüzeyinde `uTime·0.05` ile akan; renk rampası `--c-cekirdek #e4e3c6` merkezde (lineerde ≈ (0.89,0.89,0.78)), kenarda Galaksi'nin amber'i `(0.98,0.62,0.30)`.
- Korona: diskin dışında `exp(-(r-R)/(0.35R))·0.5 + exp(-(r-R)/(1.6R))·0.12`, renk `(1.0,0.78,0.52)`; Galaksi yıldızlarındaki 4 kollu çiviyi çok soluk (0.15) ekleyerek "parlak cisim" hissi.
- Ton: `C = 1 - exp(-C·1.6)` (Galaksi pozlaması), premultiplied `One/OneMinusSrcAlpha`.
- Etkinlik: hiçbir ajan çalışmıyorsa granülasyon akışı durur ve korona %60'a iner (sahne statik kalabilsin); çalışan varken akış sürer. Şef seçiliyken korona ×1.3.
- Etiket: Galaksi'deki "Ana Sayfa" hapı gibi güneşin hemen altında `.gx-home` stilinde "Şef" hapı (yer formülü `index.js:327-332`).
- Çevresine sürü: `createSwarm` 12 halka × 160 nokta, yarıçap 9–22, renk `(0.97,0.95,0.92)`; ajan yoksa bile sahneyi canlı gösterir ama çalışan yokken döner değil, durur.

### 10.4 Gezegenler (alt ajanlar)
Tek `Points` (tüm ajanlar, en çok birkaç düzine), öznitelikler `aColor (vec3), aSize, aBright, aState, aId`; konum her karede CPU'da hesaplanıp `DynamicDrawUsage` ile yüklenir (kuyruklu yıldız başı deseni) ya da vertex shader'da `aRadius, aPhase, aSpeed` ile hesaplanır (sürü deseni; CPU yükü 0, seçim için aynı formül CPU'da tekrar edilir).
- Fragment: Galaksi yıldızı + renk: `core = exp(-d2*16)*1.25` beyaza yakın (`mix(renk, vec3(1), 0.55)`), `halo = exp(-d2*4.5)*0.45` saf model rengi. Böylece merkez parlak-beyaz, hale renkli olur (yıldız diliyle tutarlı).
- Model rengi: CSS tokenlarından okunur (`--c-opus #a368f2`, `--c-sonnet #2f89ff`, `--c-haiku #22df8f`, `--c-fable #ff7a24`, `--c-diger #8a8a8e`), `THREE.Color` ile **sRGB→lineer dönüştürmeden** verilmeli çünkü çıktı uzayı lineer ve dönüşüm yok; Galaksi de shader'a doğrudan ekran değerleri yazıyor.
- Boyut: çalışan 14 + 4·log(1+adım/10) px (Galaksi çapa yıldızı aralığı 8–24), biten 7 px, ×`att`, ×`uPR`.
| Durum | Yörünge | Görünüm |
|---|---|---|
| `calisiyor` | iç halka, tur 80 sn (`IC_TUR_SN`) ≈ 0.079 rad/s | tam renk, parlaklık 0.9–1, twinkle genliği 0.12 (yıldızınkinin yarısı; nefes), Galaksi kuyruklu yıldız kuyruğu gibi model renginde 0.35 rad'lık iz (tek tel, `(1-s)^1.8`) |
| `bitti` | dış halka, tur 240 sn | `--c-bitti #9a9a9c` ile renk %35 karışım, parlaklık 0.45, iz yok, twinkle yok |
| `hata` | bulunduğu halkada durur | `--c-hata #ff5d6c` hale, 1.2 sn periyotla 0.6↔1 nabız; ekran uzayında ince halka (fragment'te `exp(-pow((sqrt(d2)-0.8)/0.06,2))`) |
| `durduruldu` | dış halka | `--c-diger`, parlaklık 0.3 |
- Durum geçişi: konum yarıçapı 1.6 sn (`GECIS_MS`) `easeInOutCubic` ile iç→dış kayar; renk ve parlaklık aynı sürede karışır.

### 10.5 Yörüngeler
`comets.js` yörünge çizgisi deseni: ajan başına 160 parçalı `LineSegments` daire (tek geometri, tüm ajanlar), renk `(1.0,0.97,0.93)`. Alfa: varsayılan 0.03 (Galaksi 0.014 fazla soluk kalır, burada yörünge bilgi taşıyor), seçili ajanınki 0.12 model renginde. Halkalara ±0.04 rad küçük eğim verilirse yandan bakışta üst üste binmez. Kameraya yakın parçalar `smoothstep(40,120,…)` ile söner.

### 10.6 Adım olayında ışık atımı (`sahneAtim`)
Mevcut kural korunur: yalnız `calisiyor`, reduced-motion değilse, ajan başına en çok 4 eşzamanlı, 900 ms (`ATIM_MS`).
- Güneşten gezegene giden bir **ışık başı**: kuyruklu yıldız başı fragment'i (`exp(-d2*22) + exp(-d2*5)*0.25`, 9 px), konum `mix(güneş, gezegen, easeOutCubic(t))`, renk beyazdan model rengine.
- Arkasında 0.25 boyunda kısa **iz** (2 tel, alfa `(1-s)^1.8`).
- Varışta gezegen vurgusu: Galaksi `uHl` mantığı, parlaklık ×1.9, boyut ×1.35, `exp(-dt·10)` ile söner (≈300 ms).
- Hepsi tek `Points` + tek `LineSegments` havuzu (en çok 64 atım), ayırmasız.

### 10.7 Seçim, vurgu, kamera
- Seçim: Galaksi CPU izdüşüm seçicisi (`index.js:243-269`) aynen; hedef kümesi gezegenler + güneş (güneş isabet yarıçapı = ekrandaki yarıçap + 6 px). 30 Hz sınırı. İmleç `pointer`.
- Hover: `.gx-tip` stilinde tooltip (ajan adı · model · durum). Hover olan gezegen `uHl` vurgusu.
- Tıklama: mevcut `secimFn(id, tuval)` çağrılır (panel açılır), sahne `flyTo` ile odaklar: gezegene teğet yönden (`focusPage` mantığı `index.js:577-591`), `dist = 45`, 1.7 sn; **gezegen hareket ettiği için** `st.target` her karede gezegen konumunu izlemeli (tween bitince `target.copy(gezegen)`), yoksa kamera boşluğa bakar. Şef seçilince ev görünümü (`reset`, 1.8 sn).
- Odakta diğer ajanlar `uDim` ile %25'e (Galaksi'nin %3.5'i ajan sayısı az olduğu için fazla sert), yörüngeleri %10'a iner; güneş tam kalır.
- `sahneSecimi(null)` → `reset()`.
- Sürükleme/tekerlek/atalet/sınırlar §6 ile aynı, `MAX_DIST` ≈ 600, min 20; kamera güneşin `R·3` içine girmesin.
- Etiketler: HTML katman (`labels.js` CSS'i `gx-` öneki değiştirilerek), yalnız çalışan ajanlarda ve seçili/hover olanda; `ETIKET_MAX = 30` korunur; çakışma `DY_STEPS` algoritmasıyla. Canvas'ta metin çizilmez.

### 10.8 Döngü ve performans (ajan-izleyici kurallarıyla birleşik)
- Döngü çalışır: en az bir `calisiyor` ajan **veya** süren tween/atım/geçiş/atalet **veya** sürükleme. Aksi halde tek kare çizilir ve döngü durur (Galaksi `isIdle` + `invalidate` deseni, `index.js:373, 393-406`). Otomatik dönüş yalnız çalışan ajan varken.
- vsync ile çizim, sabit fps kısma yok (CLAUDE.md kuralı). `dt` 0.1 sn ile sınırlı.
- `document.hidden` → dur; `blur` → dur (pencere odak dışında son kare kalır); ayar varsa `arkaPlanda` ile sürsün. Açılışta odaksız olunsa bile ilk kare koşulsuz çizilsin (§9 notu).
- DPR `min(dpr, 2)`; 3 sn üst üste < 50 fps → `-0.25` (taban 1).
- reduced-motion: zaman akmaz, otomatik dönüş yok, atım yok; veri değişince tek statik kare (mevcut kural).
- `setData` muadili `sahneAjanlar`: geometri yeniden kurulurken eskiler `dispose()`; tek ajan güncellemesinde (`sahneAjan`) tampon yerinde güncellenir, yeniden kurulmaz.

### 10.9 three.js'i bağımlılıksız `web/vendor/` altına alma (Windows)
Kaynak: `C:/Users/Mustafa/AppData/Local/IkinciBeyin/node_modules/three/` (0.187.0).
```
web/vendor/three/three.module.js   ← build/three.module.js   (658 KB)
web/vendor/three/three.core.js     ← build/three.core.js     (1.47 MB; three.module.js bunu './three.core.js' ile içe aktarır, ikisi aynı klasörde olmalı)
web/vendor/three/LICENSE           ← LICENSE (MIT, © 2010-2026 three.js authors)
```
- `three.module.min.js` bu sürümde `build/` içinde yok; küçültmek için esbuild gerekir, o da bağımlılık demek. Yerel sunucu için 2.1 MB küçültülmemiş dosya sorun değil (tek seferlik yükleme, tarayıcı önbelleği).
- Addon gerekmez (bloom yok, OrbitControls yerine Galaksi'nin kendi kamera kodu). İleride bloom istenirse eklenecek dosyalar: `examples/jsm/postprocessing/{EffectComposer,RenderPass,UnrealBloomPass,OutputPass,ShaderPass,MaskPass,Pass}.js` + `examples/jsm/shaders/{CopyShader,LuminosityHighPassShader,OutputShader}.js`, importmap'te `"three/addons/": "./vendor/three/addons/"`.
- `web/index.html` `<head>` içine, `js/ana.js` modülünden **önce**:
```html
<script type="importmap">{ "imports": { "three": "./vendor/three/three.module.js" } }</script>
```
- `sunucu.py` `.js` için zaten `text/javascript` döndürüyor (`TURLER`, `sunucu.py:28-32`); ek MIME gerekmez. `web/vendor/three/` yolunun statik sunucu izin listesinden geçtiği bir testle doğrulanmalı.
- Lisans: `web/vendor/three/LICENSE` dosyası korunur; `web/vendor/inter/LICENSE` ile aynı düzen. CLAUDE.md'ye tek satır: "three.js r187 MIT, `web/vendor/three/`, elle güncellenir; kaynak IkinciBeyin node_modules".
- Sürüm sabitleme: dosya başlığındaki sürüm ve SHA-256 `docs/` altındaki bir notta tutulursa güncellemeler bilinçli yapılır.
