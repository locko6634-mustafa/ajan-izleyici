# Veri sözleşmesi (sunucu ↔ arayüz)

Sunucu ile arayüz arasındaki tek kaynak. Alan eklemek/değiştirmek iki tarafı ve testleri aynı işte günceller.

## Kaynak dosyalar (Claude Code, salt okunur)

- Kök: `~/.claude/projects/<proje-slug>/` (Windows: `C:/Users/<ad>/.claude/projects`). `--projeler` ile değiştirilebilir.
- Oturum: `<proje-slug>/<session_id>.jsonl` (ana konuşma) ve `<proje-slug>/<session_id>/` klasörü.
- Başlık: `<session_id>/custom-title.json` → `{"customTitle": "..."}` (yoksa başlık = proje slug'ının son parçası + kısa id).
- Alt ajan: `<session_id>/subagents/agent-<agentId>.meta.json` ajan başlarken yazılır:
  `{"agentType","isBuiltIn","description","toolUseId","spawnDepth","requestShape","model","effort","pickedEffortModel","finished"?, "stoppedByUser"?, "worktreeBranch"?, "worktreePath"?}`.
  `finished` ajan çalışırken yoktur, bitince `true` olur.
- Alt ajan konuşması: `agent-<agentId>.jsonl`, satır satır JSON, canlı büyür. Satır türleri (`type`): `user`, `assistant`, `attachment`, `api-request`, `api-request-blob`, `api-request-shape` (son üçü ve `attachment` büyük olabilir, yoksay). Ortak alanlar: `timestamp` (ISO), `agentId`, `sessionId`, `uuid`.
  - İlk `user` satırının `message.content` (string) = ajana verilen brief.
  - `assistant` satırı: `message.model` (ör. `claude-sonnet-5-5`), `message.id`, `message.content` = blok listesi (`text`, `thinking`, `tool_use{name,input,id}`), `message.usage{input_tokens, output_tokens, cache_read_input_tokens, cache_creation_input_tokens}`.
    **Aynı `message.id` birden çok satırda tekrarlanabilir (bloklar ayrı satırlarda); token toplarken `message.id` başına bir kez say.**
  - `user` satırı araç sonucu taşıyabilir: `message.content` = `[{type:"tool_result", tool_use_id, content, is_error}]`.
  - Sonuç raporu: `tool_use` adı `SubagentHandback` olan bloğun `input.message` alanı; yoksa son `assistant` satırının `text` blokları.
- Orkestrasyon işaretleri: `%LOCALAPPDATA%/ajan-izleyici/oturumlar.jsonl` (hook yazar), satır: `{"session_id","zaman","cwd","transcript_path","skill"}`.

## HTTP (yalnız 127.0.0.1, varsayılan port 47321)

Tüm JSON UTF-8. Zamanlar ISO 8601 string, süreler milisaniye.

- `GET /` ve statik dosyalar: `web/` klasörü (yalnız bu klasörün içi; `..` reddedilir).
- `GET /api/oturumlar` → `Oturum[]` (en son etkinlik önce).
- `GET /api/oturum/<sid>` → `{...Oturum, ajanlar: Ajan[]}` (ajanlar başlangıç sırasına göre).
- `GET /api/ajan/<sid>/<agentId>` → `{...Ajan, brief: string, sonuc: string|null, adimlar: Adim[]}` (tüm adımlar). İsteğe bağlı `?son=N`: `adimlar` yalnız sondan N tanedir (varsayılan tümü; geçersiz değer yok sayılır).
- `GET /api/ac` → açık uygulama penceresi yoksa (SSE bağlantısı `/olaylar?pencere=1` ile gelen istemci yoksa; sıradan tarayıcı sekmeleri sayılmaz) pencereyi açar. Uygulama penceresi `/?pencere=1` adresiyle açılır. `{acildi: bool}`.
- `GET /api/saglik` → `{ok: true, surum, istemci: <SSE bağlantı sayısı>, pencere: <uygulama penceresi sayısı>}`.
- `GET /olaylar` → Server-Sent Events. Bağlanınca bir `oturumlar` olayı gönderilir. 15 sn'de bir `: ping` yorumu.
  - `event: oturumlar` · `data: Oturum[]` — liste değiştiğinde.
  - `event: ajan` · `data: Ajan` — bir ajanın durumu/token/adım sayısı değiştiğinde.
  - `event: adim` · `data: {oturum, ajan, adim: Adim}` — ajanın yeni adımı.

## Tipler

```
Oturum = {
  id, baslik, proje,              // proje: slug'dan okunur ad (ör. "Vault")
  orkestrasyon: bool,             // oturumlar.jsonl'de işaretli mi
  aktif: bool,                    // en az bir ajan "calisiyor"
  calisanAjan: int, toplamAjan: int,
  token: Token,                   // ajanların toplamı
  baslangic, sonEtkinlik          // ISO
}
Ajan = {
  id, oturum, tur,                // tur = agentType (Explore, general-purpose...)
  aciklama,                       // meta.description
  model,                          // "opus" | "sonnet" | "haiku" | "fable" | "diger" (message.model'den, yoksa meta.model)
  modelTam,                       // ör. "claude-sonnet-5-5" ya da null
  durum,                          // "calisiyor" | "bitti" | "hata" | "durduruldu"
  baslangic, bitis,               // bitis: bitmemişse null
  sureMs,                         // çalışıyorsa şimdiye kadar
  token: Token,
  aracSayisi: int,
  sonAdimlar: Adim[],             // en fazla son 10
  toolUseId, worktreeDali         // worktreeDali yoksa null
}
Token = { girdi, cikti, onbellekOkuma, onbellekYazma, toplam }   // toplam = girdi + onbellekYazma + cikti (önbellekten okunan hariç)
Adim = {
  zaman, tur,                     // tur: "arac" | "metin" | "sonuc"
  arac,                           // araç adı ya da null
  ozet,                           // tek satır, en çok 120 karakter (ör. "Read · index.html", "Bash · git status")
  hata: bool
}
```

Durum kuralları: `meta.stoppedByUser` → `durduruldu`; `meta.finished` → `bitti`; son assistant satırında `isApiErrorMessage` ya da `error` alanı varsa → `hata`; aksi halde `calisiyor`. `finished` yokken jsonl 30 dakikadır değişmediyse `durduruldu` sayılır (oturum kapanmış).

Adım özeti: `Read/Edit/Write` → dosya adı (yolun son parçası); `Bash/PowerShell` → `description` varsa o, yoksa komutun ilk 80 karakteri; `Grep/Glob` → `pattern`; `Agent` → `description`; diğer araçlar → ad. `text` blokları → ilk satırın ilk 120 karakteri (`tur: "metin"`). `SubagentHandback` → `tur: "sonuc"`.

## Sürüm 2 ekleri (2026-11-21)

Önceki alanlar değişmez; aşağıdakiler eklenir. Şef (ana sohbet) her yerde `ajan` kimliği `"__sef__"` olan sözde ajan olarak geçer.

### Kaynak: şefin adımları
- Ana konuşma `<proje-slug>/<session_id>.jsonl`. Yalnız `isSidechain` değeri `true` olmayan satırlar şefe aittir. Biçim alt ajan jsonl'iyle aynı (`assistant` → `tool_use`, `user` → `tool_result`). Dosya büyük olabilir (onlarca MB): artımlı oku, 2 MB'tan büyük satırı ayrıştırmadan atla.
- Şefin brief'i yoktur; `Agent` aracı çağrıları şef adımı olarak görünür (`ozet` = description).

### Tip ekleri
```
Adim += {
  id,                 // tool_use_id; metin/sonuç adımlarında "<uuid>:<sıra>" gibi kararlı bir kimlik
  dosya: { yol, islem } | null   // islem: "okuma" (Read, Glob/Grep path'i değil) | "yazma" (Edit, MultiEdit, Write, NotebookEdit)
}
Oturum detay (/api/oturum/<sid>) += {
  sef: Ajan,          // id "__sef__", model ana konuşmanın modeli, aciklama "Şef", brief yok
  baglantilar: Baglanti[]
}
Baglanti = { kaynak, hedef, tur }   // tur: "denetim" (QA ajanı → denetlediği yazar), "duzeltme" (düzeltme ajanı → kendisini tetikleyen QA)
```

Bağlantı sezgisi (sunucuda, belgeli ve testli): bir ajanın yalnız `aciklama` (meta.description) alanı `QA|denetim|denetle|incele|review|kontrol` içeriyorsa **QA ajanı**dır; `düzelt|duzelt|fix|onar` içeriyorsa **düzeltme ajanı**dır. Devam ettirilen (SendMessage) ajan aynı kimlikle yeniden çalıştığı için `bitis`e güvenilmez; kurallar başlangıç ve yazma adımı zamanlarına dayanır. QA ajanı, QA olmayan ve QA'nın başlangıcından ÖNCE zaman damgalı en az bir `yazma` adımı olan, önceki QA ajanı varsa o yazma adımı onun başlangıcından sonra olan ajanlara `denetim` bağlantısı alır (ilk QA için alt sınır yok). Düzeltme ajanı, kendi başlangıcından önce başlamış en son QA ajanına `duzeltme` bağlantısı alır. Hiçbiri uymazsa bağlantı yok.

### Yeni uç noktalar
- `GET /api/adim/<sid>/<ajanId>/<adimId>` → tam ayrıntı, istek anında diskten okunur (bellekte tutulmaz):
  `{ id, arac, zaman, girdi: object|null, cikti: string|null, ciktiKesildi: bool, hata: bool, fark: Fark[] }`
  - `cikti`: tool_result `content` (string ya da `[{type:"text",text}]` → metinler birleştirilir; resim blokları `[görsel]`). En çok 200 000 karakter, aşarsa kesilir ve `ciktiKesildi: true`.
  - `fark`: `Edit` → `[{dosya, eski: old_string, yeni: new_string}]`; `MultiEdit` → her edit için bir öğe; `Write` → `[{dosya, eski: null, yeni: content}]`; diğerleri `[]`.
  - `ajanId` `"__sef__"` olabilir. Bulunamazsa 404.
- `GET /api/ajan/<sid>/__sef__` → şefin detayı, ajan detayıyla aynı biçim (`adimlar` tam liste; brief yok). Arayüz şef panelinde şefin tüm adımları için kullanır.
- `GET /api/oturum/<sid>/dosyalar` → `Dosya[]` (yazılanlar önce, sonra yola göre):
  `Dosya = { yol, okuyanlar: string[], yazanlar: string[], cakisma: bool }` (`cakisma` = farklı iki ajan aynı dosyaya yazdı; şef dahil).
- `GET /api/oturum/<sid>/kayit` → tekrar oynatma verisi:
  `{ baslangic, bitis, ajanlar: [{id, model, aciklama, baslangic, bitis, durum}], olaylar: [{id, zaman, ajan, tur, arac, ozet, hata}] }`
  `olaylar` zamana göre sıralı, en çok 5000 (fazlası eşit aralıklı seyreltilir); şef adımları dahil.

### SSE
- `adim` olayı şefin adımları için de gelir (`ajan: "__sef__"`).
- `ajan` olayı şef için de gelir (`id: "__sef__"`); şefin `durum`'u: ana jsonl son 2 dakikada değiştiyse `calisiyor`, değilse `bitti`.
