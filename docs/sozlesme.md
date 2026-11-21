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
- `GET /api/ajan/<sid>/<agentId>` → `{...Ajan, brief: string, sonuc: string|null, adimlar: Adim[]}` (tüm adımlar).
- `GET /api/ac` → pencere açık değilse (bağlı SSE istemcisi yoksa) pencereyi açar. `{acildi: bool}`.
- `GET /api/saglik` → `{ok: true, surum, istemci: <SSE bağlantı sayısı>}`.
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
