# 紫楓二次元免費遊戲 BGM 開源平台（`bgm.ai-purplemaple.com`）技術設計書

> **文件狀態**：EGM Draft **v2.0（已完成零上下文五階段金魚審查與全阻塞項修補，待紫楓核准開工）**  
> **變更分級**：Tier B（新建 4 語公開子站 ＋ 開源無縫循環工具 `maple-looper` ＋ 跨倉庫星系聯邦掛載）  
> **設計原則**：本檔嚴守 EGM No-Code 規則與公開庫零本機路徑紅線（可直接原檔存入公開倉庫 `docs/designs/`）。

---

## 0. EGM 金魚審查修補追蹤摘要（Resolution Log）
本版已全數解決零上下文五階段審查回報之 **6 項 `🔴 Blocker`、7 項 `🟡 Major`、5 項 `🟢 Nit` 及 14 項實作就緒缺口**：
1. **`🔴 B-1`（試聽 AAC Priming ＋ 長度錯配）** ➔ `PROPOSE FIX`：同源試聽檔改為 **100% 完整循環體**（與下載版同一條接縫）；主格式 **64 kbps Ogg Vorbis**（Chrome/Edge/Firefox 0-sample priming 精準循環）＋ Safari 專屬 **80 kbps M4A** 附離線交叉相關對齊偏移（`m4a_trim_start_sec` / `m4a_loop_duration_sec`），全瀏覽器達成 0ms 真無縫試聽；`peaks.json` 100% 對齊循環體。
2. **`🔴 B-2`（缺 `404.html` 觸發 Cloudflare Pages SPA 模式）** ➔ `PROPOSE FIX`：`build_site.py` 強制產出 `dist/404.html`（`noindex, nofollow` ＋ 4 語返回連結）並納入單測斷言，根絕 `/server.py` 與 `/.env` 回傳 200 的資安冒煙失敗與 Soft 404。
3. **`🔴 B-3`（`pm.py` 路徑錯誤、公開庫本機路徑、缺欄位、非同步建置與 302 冒煙）** ➔ `PROPOSE FIX`：修正源碼路徑為 `antigravity-backup/scripts/pm.py`；本檔全面去除本機絕對路徑；補齊 `projects.json` 全欄位；新增 `dist/build-info.json` 輪詢就緒等待（最多 180s）與不跟隨轉址之 `run_redirect_smoke()`。
4. **`🔴 B-4`（Godot 4 尾奏破壞 EOF 循環 ＋ `ffmpeg` Vorbis Tag 層級錯誤）** ➔ `PROPOSE FIX`：`<id>.ogg` 嚴格截斷於 `loop_end_sample`（`total_samples == loop_start_sample + loop_length_sample`），一次相容 RPG Maker、Godot 4 與 HTML5；Vorbis Tags 改採串流層 `-metadata:s:a:0` 並由 `ffprobe` 驗 `streams[0].tags`。
5. **`🔴 B-5`（`_headers` 重複標頭 ＋ 未雜湊 `immutable` 快取毒化）** ➔ `PROPOSE FIX`：`_headers` 採 `! Cache-Control` 明確覆寫語法；所有靜態資產與試聽／波形 URL 一律由 `build_site.py` 注入內容雜湊 `?v=<sha256[:8]>`。
6. **`🔴 B-6` & `🟡 M-4`（跨 Wave Tag 寫死、底線／連字號分歧、R2/HF 路徑空白、Git 膨脹）** ➔ `PROPOSE FIX`：改由每曲／每包自帶 `release_tag`；全站統一連字號命名 `<id>-loop.ogg`；預覽檔不進 Git，改於 Cloudflare Pages 建置期由 `scripts/fetch_previews.py` 自 GitHub Release 拉取校驗（Repo 永遠 `< 2 MB`）；補齊 HF 與 R2 目錄契約及 `Content-Disposition: attachment` 規格。

---

## 1. Overview, Problem Statement & Goals / Non-Goals

### 1.1 問題陳述與品牌導流策略
獨立遊戲開發者、Game Jam 團隊、AI Vibe-Coding 使用者（Cursor / Claude Code / Antigravity）與個人勢 VTuber 急需「免費、商用透明、直接可放進引擎無縫循環」的二次元遊戲配樂，但市面免費素材普遍存在「換圈卡拍爆音」、「`-14 LUFS` 響度壓過語音特效」、「未標示 AI 揭露與授權邊界」、「無結構化機器目錄」四大痛點。

本站以地端 MIT 開源音樂模型（`ACE-Step 1.5`）搭配自研開源無縫循環工具 **`maple-looper`**，打造 **\$0 雲端費、100% 開源、4 語系（英／繁中／日／韓）、偏重二次元遊戲場景** 的素材工作台 `https://bgm.ai-purplemaple.com`，並與主站 `https://ai-purplemaple.com/music.html` 明確分層（零 SEO 蠶食）：
* **本站 `bgm.ai-purplemaple.com`**：公用純器樂無縫循環素材庫 ＋ 開源工具 ➔ 頂部自然流量與 GitHub/HF/AI Agent 品牌曝光入口。
* **主站 `ai-purplemaple.com/music.html` & `quote.ai-purplemaple.com`**：原創人聲歌曲作品集 ＋ 專屬不撞曲客製／人聲主題曲／分軌 Stems 付費委託 ➔ 商業轉換承接頁。

### 1.2 構想簡報 vs. 技術設計書對齊表（Brief-vs-Draft Reconciliation）
| 維度 | 紫楓拍板決議 | 本設計書落實規格 |
| :--- | :--- | :--- |
| **託管架構** | **先用方案 B（\$0 免綁卡），保留方案 A（Cloudflare R2）備援**；靜態站改採 **Cloudflare Pages** | 公開 GitHub Repo `tbpfs/purplemaple-bgm`（`< 2 MB`，零大檔入庫）串接 **Cloudflare Pages**；建置時自動從 GitHub Release 拉取同源試聽包進 `dist/previews/`；完整 OGG / 純 Loop OGG / 10 包 ZIP 主下載託管於 **GitHub Releases**，同步鏡像至 **Hugging Face Datasets**；所有對外下載 URL 經 `_redirects`（`/dl/*`、`/packs/*`）302 抽象層，切 R2 零斷鏈。 |
| **雙層授權** | **部分 L1（CC0 1.0）＋ 部分 L2（CC BY 4.0）** | 單曲欄位 `license: "CC0-1.0" \| "CC-BY-4.0"` 驅動 UI 篩選器、JSON-LD、Vorbis Tags 與一鍵 Credit 盒。每個場景每 3 首含 **2 首 `CC0-1.0`（極速零門檻商用＋推薦署名）＋ 1 首 `CC-BY-4.0`（旗艦精修版，經多輪篩選／結構編排／人工母帶精修，明確要求署名 `AI王紫楓`）**。Pack ZIP 內強制拆為 `cc0/` 與 `cc-by-4.0/` 子目錄防誤用。 |
| **視覺風格** | **提案 A（秋葉原同人 OST 側標 × 專業監聽目錄，淺色）** | `Operate` 主模式（高密度唱片曲目列＋展開式波形接縫／SFX 實測抽屜＋底部常駐監聽條）＋ `Persuade` 首屏；冷紙白 OKLCH ＋ 艾莉紅藍異色瞳雙聲道語意（左聲道緋紅、右聲道蒼藍）；零重型 CJK 網路字體、零標題裝飾 Emoji、全站不載入 AdSense 腳本（僅保留 `/ads.txt`）。 |
| **4 語系架構** | **`/`（`en`）、`/zh-tw/`、`/ja/`、`/ko/`** | 獨立子路徑純靜態 SSG（共 **60 頁高密度 HTML** ＋ `404.html`，不生 120 個單曲薄頁）、全連接雙向 `hreflang` ＋ `x-default`、自指 `canonical`、4 語摘要 RSS。 |
| **首發曲庫** | **Wave 1 先發 30 首精品（10 場景 × 3 首）**，Wave 2 擴至 60 首 | 資料契約以每曲／每包獨立 `release_tag` 支援跨 Wave 無縫增量發布（`v1.0.0` ➔ `v1.1.0`）。 |

### 1.3 Goals / Non-Goals
* **Goals**：\$0 零綁卡營運、全瀏覽器 0ms 真無縫試聽、RPG Maker / Godot 4 / Unity / HTML5 零改碼無縫接入、60 頁 4 語反薄頁 SEO ＋ AI Agent `/catalog.json` GEO、單一不可變 `catalog.lock.json` 防 Split-Brain、完整整合 `pm.py verify` / `pm.py ship`。
* **Non-Goals**：無會員／DB／留言區／付費金流；無即時雲端生曲；無單曲獨立薄內容頁；不在全站插入干擾型廣告腳本。

---

## 2. Technical Plan (Data Model, Component Boundaries & Signatures)

### 2.1 高階端對端架構與資料流
```mermaid
flowchart TD
    subgraph Offline["Phase 1: 地端產線 (Windows RTX 3080 Ti · $0 API費)"]
        SPEC["data/track_specs.json<br/>(Wave 1: 10場景 x 3首)"] --> GEN["scripts/batch_generate.py<br/>POST /release_task -> /query_result"]
        GEN --> RAW["local_masters/raw/*.wav + *.json<br/>(.gitignore 排除)"]
        RAW --> LOOP["maple_looper CLI (numpy + ffmpeg)<br/>SSM切點 -> 跨接 -> -16 LUFS -> OGG/預覽/peaks"]
        LOOP --> QA["maple_looper.qa<br/>數學QA閘門 + 接縫/中段盲聽包"]
        QA -- "PASS + 人工核准" --> PUB["scripts/publish_assets.py<br/>打包ZIP/預覽包 -> GitHub Releases & HF Dataset"]
        PUB --> LOCK["data/catalog.lock.json<br/>(唯一真相源 + SHA-256)"]
    end

    subgraph Build["Phase 2: Cloudflare Pages / 本機建置 (Python 3.12 stdlib)"]
        LOCK --> FETCH["scripts/fetch_previews.py<br/>自 Release 下載並校驗預覽包 -> dist/previews/"]
        LOCK --> I18N["data/i18n/{en,zh-tw,ja,ko}.json"]
        I18N --> SSG["build_site.py<br/>60 HTML + 404.html + build-info.json<br/>+ _headers + _redirects + catalog.json + llms.txt + RSS/Sitemap"]
        FETCH --> SSG
    end

    subgraph Edge["Phase 3: Cloudflare Pages 邊緣與零斷鏈下載"]
        SSG --> CF["https://bgm.ai-purplemaple.com"]
        CF --> PLAY["同源 Web Audio 試聽器<br/>(/previews/*.ogg + Safari *.m4a 對齊偏移)"]
        CF --> REDIR["_redirects 302 抽象層<br/>/dl/<id>.ogg, /dl/<id>-loop.ogg, /packs/<pack>.zip"]
        REDIR --> GH["方案 B 主下載: GitHub Releases<br/>+ HF Datasets (ML/GEO 鏡像)"]
        REDIR -. "未來熱切: active_provider=cloudflare-r2" .-> R2["方案 A 備援: Cloudflare R2"]
    end
```

### 2.2 10 大二次元遊戲場景清冊（SSOT `pack_id` 與排序）
| 排序 | `pack_id`（URL Slug） | 場景定位（偏重日系動漫／同人遊戲） | Wave 1 配置 |
| :-: | :--- | :--- | :--- |
| `01` | `jrpg-battle` | 王道 JRPG 戰鬥（疾走電吉他、弦樂四重奏） | 2×CC0 ＋ 1×CC BY 4.0 |
| `02` | `anime-boss` | 魔王城與 Boss 二階段（哥德交響金屬、管風琴） | 2×CC0 ＋ 1×CC BY 4.0 |
| `03` | `mecha-action` | 超機人與星際機戰（熱血銅管進行曲、重金屬 Riff） | 2×CC0 ＋ 1×CC BY 4.0 |
| `04` | `cyberpunk-city` | 賽博霓虹與近未來都市（Synthwave、硬派電子貝斯） | 2×CC0 ＋ 1×CC BY 4.0 |
| `05` | `wagakki-fantasy` | 和風妖怪與櫻吹雪（古箏、尺八、三味線搖滾／電音） | 2×CC0 ＋ 1×CC BY 4.0 |
| `06` | `fantasy-town` | 奇幻王國城鎮與公會酒館（木吉他、長笛、手風琴、圓舞曲） | 2×CC0 ＋ 1×CC BY 4.0 |
| `07` | `vn-daily` | 視覺小說：校園日常、電波可愛與 VTuber 雜談待機 | 2×CC0 ＋ 1×CC BY 4.0 |
| `08` | `vn-emotional` | 視覺小說：星空抒情與催淚高潮（澄澈鋼琴、大編制弦樂） | 2×CC0 ＋ 1×CC BY 4.0 |
| `09` | `anime-chiptune` | 8-bit / 16-bit 復古二次元像素（動漫旋律晶片音色） | 2×CC0 ＋ 1×CC BY 4.0 |
| `10` | `mystery-system` | 懸疑推理、迷宮探索與標題／勝利短循環（Jingle） | 2×CC0 ＋ 1×CC BY 4.0 |

### 2.3 完整資料契約（Data Models & Schemas）

#### A. 地端生成企劃檔：`data/track_specs.json`
每筆曲目規格物件欄位：
* `id: str`（格式 `pm-<NN>-<kebab-slug>`，例如 `pm-01-crimson-blade`）
* `number: int`（1–30）、`pack_id: str`（必屬於上表 10 個 slug）
* `license: "CC0-1.0" | "CC-BY-4.0"`、`tier: "standard" | "flagship"`
* `prompt: str`（嚴守 `local-music-studio` 100% 正向樂器詞鐵則，嚴禁負向禁唱詞）
* `bpm: int`（60–190）、`musical_key: str`（如 `"D Minor"`）、`time_signature: "3" | "4"`（預設 `"4"`）
* `target_duration_sec: float`（65.0–95.0，留足夠餘裕讓 SSM 挑 16/24/32 整數小節）
* `steps: int`（`standard`: 8 turbo steps；`flagship`: 32–48 steps 或多組盲抽精選）、`batch_size: int`（預設 1，符合 12GB VRAM 護欄）、`seed: int`（`-1` 隨機或鎖定正整數）
* `dialogue_friendly: bool`（是否低搶戲主旋律、適合掛在對話框下）
* `engines: list[str]`（固定子集 `["unity", "godot", "rpgmaker", "renpy", "html5"]`）

#### B. 唯一不可變真相清單：`data/catalog.lock.json`（`schema_version: "1.0.0"`）
```json
{
  "schema_version": "1.0.0",
  "catalog_version": "1.0.0",
  "generated_at": "2026-12-05T00:00:00Z",
  "site_origin": "https://bgm.ai-purplemaple.com",
  "download_backend": {
    "active_provider": "github-releases",
    "github_release_base": "https://github.com/tbpfs/purplemaple-bgm/releases/download",
    "hf_dataset_repo": "<hf_username>/purplemaple-anime-game-bgm",
    "hf_resolve_base": "https://huggingface.co/datasets/<hf_username>/purplemaple-anime-game-bgm/resolve/main",
    "r2_backup_base": null
  },
  "preview_bundles": [
    {
      "release_tag": "v1.0.0",
      "zip_filename": "pm-bgm-previews-v1.0.0.zip",
      "zip_sha256": "<64-hex>",
      "zip_bytes": 28500000
    }
  ],
  "packs": [
    {
      "pack_id": "jrpg-battle",
      "order": 1,
      "release_tag": "v1.0.0",
      "zip_filename": "pm-bgm-01-jrpg-battle-v1.0.0.zip",
      "zip_sha256": "<64-hex>",
      "zip_bytes": 18500000,
      "published_date": "2026-12-05",
      "track_ids": ["pm-01-crimson-blade", "pm-02-astral-vanguard", "pm-03-scarlet-oath"]
    }
  ],
  "tracks": [
    {
      "id": "pm-01-crimson-blade",
      "number": 1,
      "pack_id": "jrpg-battle",
      "release_tag": "v1.0.0",
      "license": "CC0-1.0",
      "tier": "standard",
      "bpm": 154,
      "beats_per_bar": 4,
      "musical_key": "D Minor",
      "sample_rate": 48000,
      "channels": 2,
      "total_samples": 3308160,
      "duration_sec": 68.92,
      "duration_iso8601": "PT1M9S",
      "loop_start_sample": 312960,
      "loop_length_sample": 2995200,
      "loop_start_sec": 6.52,
      "loop_duration_sec": 62.40,
      "loop_bars": 32,
      "integrated_lufs": -16.1,
      "true_peak_dbtp": -1.2,
      "seam_step_dbfs": -48.5,
      "seam_hf_excess_db": 1.4,
      "dialogue_friendly": false,
      "engines": ["unity", "godot", "rpgmaker", "renpy", "html5"],
      "provenance": {
        "model": "ACE-Step-1.5",
        "model_license": "MIT",
        "seed": 421908,
        "curation_notes": "Single-pass instrumental + SSM 32-bar seamless loop + -16 LUFS game mastering",
        "steam_ai_disclosure_required": true
      },
      "files": {
        "preview_ogg_path": "/previews/pm-01-crimson-blade.ogg",
        "preview_ogg_bytes": 468000,
        "preview_ogg_sha256": "<64-hex>",
        "preview_m4a_path": "/previews/pm-01-crimson-blade.m4a",
        "preview_m4a_bytes": 584000,
        "preview_m4a_sha256": "<64-hex>",
        "m4a_trim_start_sec": 0.044000,
        "m4a_loop_duration_sec": 62.400000,
        "peaks_path": "/peaks/pm-01-crimson-blade.json",
        "peaks_sha256": "<64-hex>",
        "full_ogg_filename": "pm-01-crimson-blade.ogg",
        "full_ogg_bytes": 1680400,
        "full_ogg_sha256": "<64-hex>",
        "loop_ogg_filename": "pm-01-crimson-blade-loop.ogg",
        "loop_ogg_bytes": 1490200,
        "loop_ogg_sha256": "<64-hex>"
      },
      "published_date": "2026-12-05"
    }
  ]
}
```
> **強制不變量（由 `tests/test_site_build.py` 鎖死）**：
> 1. `loop_start_sample >= 1680`（至少大於 `35ms @ 48kHz` 跨接緩衝，確保前奏自然殘響可用於等功率跨接）。
> 2. **`loop_start_sample + loop_length_sample == total_samples`**（嚴格截斷於循環終點無尾奏，確保 Godot 4 EOF 折返、RPG Maker Vorbis Tags 與 HTML5 100% 一致）。
> 3. `license == "CC-BY-4.0"` 必對應 `tier == "flagship"`；`license == "CC0-1.0"` 必對應 `tier == "standard"`。
> 4. `preview_ogg_bytes <= 900_000` 且 `preview_m4a_bytes <= 1_100_000`；`seam_step_dbfs <= -28.0` 且 `seam_hf_excess_db <= 6.0`；`-16.8 <= integrated_lufs <= -15.2` 且 `true_peak_dbtp <= -1.0`。

#### C. 多語字典 Schema：`data/i18n/{en,zh-tw,ja,ko}.json`
四份字典必須具 **100% 相同鍵名樹**（缺任何鍵或空字串一律建置失敗 `KeyError/ValueError`）：
* `meta`: `{ "lang_attr", "hreflang", "og_locale", "site_name", "tagline", "author_display", "rss_title", "rss_desc" }`
  * 確切四語對照：`en` (`lang="en"`, `hreflang="en"`, `og_locale="en_US"`)、`zh-tw` (`lang="zh-TW"`, `hreflang="zh-Hant"`, `og_locale="zh_TW"`)、`ja` (`lang="ja"`, `hreflang="ja"`, `og_locale="ja_JP"`)、`ko` (`lang="ko"`, `hreflang="ko"`, `og_locale="ko_KR"`)；`x-default` 一律指向英文根路徑。
* `nav`: `{ "home", "packs", "license", "guides", "looper", "commission", "main_site", "skip_link" }`
* `pages`: `{ "home", "license", "guides", "looper", "commission", "not_found" }`（每頁含 `title`、`description`、`h1`、`lead`、`aeo_capsule`、`sections[]`、`faqs[]`）
* `ui`: 前端控制與 `<script id="page-locale">` 注入字串（`play`, `pause`, `loading`, `retry`, `seam_test`, `pause_filter`, `sfx_click`, `sfx_slash`, `sfx_blip`, `copy_credit`, `copy_steam`, `copied`, `filter_all`, `filter_cc0`, `filter_ccby`, `filter_dialogue`, `search_placeholder`, `saved_only`, `fallback_notice`, `mixed_pack_badge`, `download_full`, `download_loop`, `download_zip`）
* `packs`: `<pack_id> -> { "title", "meta_title", "meta_description", "h1", "summary", "arrangement_notes", "recommended_games", "engine_tip" }`
* `tracks`: `<track_id> -> { "title", "subtitle", "scene_fit", "mood_tags": list[str] }`

#### D. 公開 AI Agent 目錄：`dist/catalog.json`
頂層欄位：`schema_version`、`catalog_version`、`generated_at`、`site_origin`、`creator`（`@id`, `name`, `url`）、`licenses`（`CC0-1.0` 與 `CC-BY-4.0` 完整 URL 與規則）、`packs[]`（含 `pack_id`, `download_pack_zip`, `zip_sha256`, `license_breakdown`, `track_ids`）、`tracks[]`（含 `id`, `pack_id`, `titles: {en, zh-tw, ja, ko}`, `license`, `license_url`, `bpm`, `musical_key`, `duration_sec`, `loop_start_sample`, `loop_length_sample`, `loop_start_sec`, `loop_duration_sec`, `integrated_lufs`, `dialogue_friendly`, `engines`, `preview_ogg_url`, `preview_m4a_url`, `download_full_ogg`, `download_loop_ogg`, `full_ogg_sha256`, `loop_ogg_sha256`, `credit_text`, `steam_disclosure_en`）。

---

### 2.4 核心元件邊界、演算法與介面簽章

#### 元件 1：地端批次生曲腳本 `scripts/batch_generate.py`
* **對接本機 ACE-Step 1.5 REST API（實核自 `local-music-studio/scripts/agy_music.py`）**：
  * 健康檢查：`GET http://127.0.0.1:8001/health`（未啟動時提示啟動，不強制覆蓋 LM Studio 顯存，遵守單張 12GB VRAM 避讓規範）。
  * 送出任務：`POST /release_task`，JSON 欄位：`{ "prompt", "lyrics": "[Instrumental]", "vocal_language": "unknown", "bpm", "key_scale", "time_signature", "audio_duration", "audio_format": "wav", "inference_steps", "batch_size": 1, "thinking": true, "use_random_seed", "seed" }`。
  * 輪詢結果：`POST /query_result` 傳 `{"task_id_list": [task_id]}`，每 2 秒輪詢直到 `data[0].status == 1`（`status == 2` 報錯記錄），下載 `result[0].file` 至 `local_masters/raw/<id>.wav` 並寫入同名 `<id>.json`。
  * 斷點與成本護欄：`local_masters/batch_state.json` 記錄已完成曲目 ID；設 `--max-tracks-per-run`（預設 10）單次上限，結束後提醒關閉 `acestep-api` 釋放 ~2.9 GB VRAM。

#### 元件 2：開源無縫循環引擎 `maple_looper/`（純 `numpy` ＋ `ffmpeg`/`ffprobe`）
* **核心 Dataclass 規格**：
  * `LoopCandidate(bpm: float, beats_per_bar: int, loop_bars: int, loop_start_sample: int, loop_length_sample: int, score: float, rank: int)`
  * `TrackMetadata(track_id: str, title: str, artist: str, album: str, license_id: str, comment_url: str, bpm: int, musical_key: str)`
  * `RenderedBundle(full_ogg: Path, loop_ogg: Path, preview_ogg: Path, preview_m4a: Path, m4a_trim_start_sec: float, m4a_loop_duration_sec: float, seam_audit_wav: Path, mid_audit_wav: Path, peaks_json: Path, total_samples: int, loop_start_sample: int, loop_length_sample: int, integrated_lufs: float, true_peak_dbtp: float)`
  * `SeamQAReport(passed: bool, seam_step_dbfs: float, seam_hf_excess_db: float, integrated_lufs: float, true_peak_dbtp: float, tags_verified: bool, decode_clean: bool, failures: list[str])`
* **修正後的 DSP 精準處理順序（解決 `🟡 M-1` 與 `🔴 B-4`）**：
  1. `decode_mono_f32(input_path, sr=22050) -> np.ndarray` ＋ `estimate_bpm_and_beats(samples, sr, hint_bpm, beats_per_bar=4)`。
  2. `find_best_loop_candidates(samples, sr, bpm, beats_per_bar=4, candidate_bars=(16, 24, 32), min_intro_sec=2.0, max_intro_sec=14.0, top_k=5) -> list[LoopCandidate]`：於拍同步 12-bin Chroma ＋ 8-band Log-Energy 自相似矩陣取前 `top_k=5` 組最佳候選（若 Top 1 未通過 QA，自動依序試算 Top 2–5；若全敗才標記需重生成）。
  3. **48 kHz 立體聲精準裁切與跨接（先跨接、再定常線性響度、最後編碼）**：
     * 解碼原檔為 48 kHz float32 立體聲 PCM；確保 `loop_start_sample >= crossfade_samples`（`35ms = 1680 samples`）。
     * **截斷於 `loop_end_sample`**（`total_samples == loop_start_sample + loop_length_sample`，無殘留尾奏）。
     * 將 `[loop_start - 1680 : loop_start]` 與 `[loop_end - 1680 : loop_end]` 進行等功率餘弦跨接（`cos`/`sin`）寫回尾端 `1680 samples`。
     * 以循環體 `[loop_start : loop_end]` 執行 `ffmpeg ebur128` 量測 Integrated LUFS，對整首套用**固定常數線性增益（Constant Linear Gain）**（避免動態壓縮造成循環點音量階差）＋ 輕量 `alimiter`（limit `-1.0 dBTP`）。
  4. **輸出 6 項產物**：
     * `<id>.ogg`（48 kHz Ogg Vorbis Q6，**`-metadata:s:a:0 LOOPSTART=<n> -metadata:s:a:0 LOOPLENGTH=<m>`** ＋ `TITLE` / `ARTIST=AI王紫楓 (Purple Maple)` / `ALBUM` / `LICENSE` / `COMMENT=https://bgm.ai-purplemaple.com`）。
     * `<id>-loop.ogg`（純循環體 `[loop_start : loop_end]`，同樣帶 `-metadata:s:a:0` 授權標籤，Unity 零程式碼直接循環）。
     * 雙同源試聽檔（100% 完整循環體）：`<id>.ogg`（64 kbps Ogg Vorbis 試聽版）＋ `<id>.m4a`（80 kbps AAC-LC，透過解碼 PCM 與原循環體 WAV 跑互相關計算精準 `m4a_trim_start_sec` 與 `m4a_loop_duration_sec`）。
     * 離線波形 `peaks/<id>.json`（由 `<id>-loop.ogg` 切成 120 區段取 RMS/峰值正規化）。
     * 雙盲聽審計檔：`<id>_seam_audit.wav`（`loop_end 前 4s` ＋ `loop_start 後 4s`）與 `<id>_mid_audit.wav`（中段 25% / 50% / 75% 各取 3 秒串燒，確保人工聽檢不漏抓中段假人聲）。
  5. **自動化 QA 數學閘門（`maple_looper/qa.py`）**：
     * `seam_step_dbfs`: 計算 `20 * log10(max(|x[loop_end-1] - x[loop_start]|, 1e-6))`，必 `≤ -28.0 dBFS`。
     * `seam_hf_excess_db`: 比較跨接視窗（4096 samples）內 `> 4 kHz` STFT 幀間能量差與循環體中位數幀間能量差之 dB 比值，必 `≤ +6.0 dB`。
     * `ebur128` 驗證 `-16.8 <= integrated_lufs <= -15.2` 且 `true_peak_dbtp <= -1.0`。
     * `ffprobe -show_streams -of json` 驗證 `streams[0].tags`（大小寫不敏感檢查 `LOOPSTART`、`LOOPLENGTH`、`ARTIST`、`LICENSE`）與 `sample_rate=48000`、`channels=2`，以及 `ffmpeg -xerror` 零錯誤。
* **CLI 介面與退出碼（`maple_looper/cli.py`）**：
  * `maple-looper cut <input_wav> --out-dir <dir> --id <id> --bpm <bpm> --key <key> --license <CC0-1.0|CC-BY-4.0> [--beats-per-bar 4] [--top-k 5]`（成功回 `0`、QA 全數候選失敗回 `2`、缺 `ffmpeg` 回 `3`）
  * `maple-looper qa <dir_or_lock_draft>`（驗證全部或單曲，任一失敗回 `1`）
  * `maple-looper batch --specs data/track_specs.json --raw-dir local_masters/raw --work-dir local_masters/rendered`（輸出中繼草稿 `local_masters/rendered/lock_draft.json`）

#### 元件 3：冪等資產發布器 `scripts/publish_assets.py`
* **CLI 參數**：`--draft local_masters/rendered/lock_draft.json --release-tag v1.0.0 --target github,hf [--r2-bucket ...] [--dry-run]`
* **Pack ZIP 雙層授權隔離結構（防法務誤用）**：
  ```text
  pm-bgm-01-jrpg-battle-v1.0.0.zip
  ├── README_LICENSE.txt          # 逐曲授權清單、署名範本、Steam AI 揭露範本
  ├── manifest.json               # 機器可讀曲目授權/BPM/LOOPSTART/SHA-256 清單
  ├── cc0/
  │   ├── pm-01-crimson-blade.ogg
  │   └── pm-01-crimson-blade-loop.ogg
  └── cc-by-4.0/
      ├── pm-03-scarlet-oath.ogg
      └── pm-03-scarlet-oath-loop.ogg
  ```
* **遠端目錄與路徑契約**：
  * **GitHub Releases**（`tbpfs/purplemaple-bgm`）：所有資產扁平掛載於對應 `release_tag` 下，使用 `gh release upload <tag> <files...> --clobber`（先比對前版 `catalog.lock.json` 的 SHA-256 僅傳變更檔；同步上傳 `pm-bgm-previews-<tag>.zip` 供 Cloudflare Pages 建置拉取）。
  * **Hugging Face Datasets**（`<hf_username>/purplemaple-anime-game-bgm`，認證取環境變數 `HF_TOKEN` 或本機 `hf auth login`）：
    * 路徑：`audio/<pack_id>/<id>.ogg`、`audio/<pack_id>/<id>-loop.ogg`、`metadata.jsonl`（HF AudioFolder 標準欄位 `file_name, track_id, pack_id, license, bpm, musical_key, loop_start_sample, loop_length_sample, model, attribution`）、`README.md`（帶 YAML Dataset Card 與導流連結）。遇暫時性 429/5xx 採指數退避最多重試 3 次。
  * **Cloudflare R2（方案 A 備援，透過 `--target r2` 啟用）**：
    * 物件鍵名：`tracks/<id>.ogg`、`tracks/<id>-loop.ogg`、`packs/<zip_filename>`，上傳一律寫入 `Content-Disposition: attachment; filename="<basename>"` 與 `Cache-Control: public, max-age=31536000, immutable`。
* **原子收尾**：全部選定 target 上傳成功後，才原子寫入 `data/catalog.lock.json`（並將 `peaks/*.json` 同步至 `static/peaks/`）。

#### 元件 4：建置與同源預覽同步器（`scripts/fetch_previews.py` ＋ `build_site.py`）
* **`scripts/fetch_previews.py`**：
  * 依 `catalog.lock.json` 的 `preview_bundles[]`：本機若存在 `local_masters/previews/` 且全檔 SHA-256 吻合則直接複製至 `dist/previews/`；否則（如 Cloudflare Pages CI 環境）從 `github_release_base/<release_tag>/<zip_filename>` 下載、校驗 `zip_sha256` 後解壓至 `dist/previews/` 並逐檔驗證各音檔 SHA-256，任一不符立即報錯中止建置。
* **`static/` ➔ `dist/` 精確檔案映射表**：
  | 來源路徑 | 建置輸出路徑（`dist/`） | 雜湊破快取策略 |
  | :--- | :--- | :--- |
  | `static/css/style.css` | `dist/static/css/style.css` | HTML 引用注入 `?v=<sha256[:8]>` |
  | `static/js/player.js` | `dist/static/js/player.js` | HTML 引用注入 `?v=<sha256[:8]>` |
  | `static/assets/og-cover.jpg`、`favicon.*` | `dist/static/assets/*`、`dist/favicon.*` | OG 用絕對網址 `https://bgm.ai-purplemaple.com/static/assets/og-cover.jpg` |
  | `static/peaks/*.json` | `dist/peaks/*.json` | HTML/JSON 引用注入 `?v=<peaks_sha256[:8]>` |
  | `local_masters/previews/*` 或 Release 預覽包 | `dist/previews/*.ogg` & `*.m4a` | HTML/JSON 引用注入 `?v=<preview_sha256[:8]>` |
  | `build_site.py` 動態產出 | `dist/{en,zh-tw,ja,ko} 60頁`、`dist/404.html`、`dist/build-info.json`、`dist/catalog.json`、`dist/llms.txt`、`dist/sitemap.xml`、`dist/{,zh-tw/,ja/,ko/}rss.xml`、`dist/robots.txt`、`dist/ads.txt`、`dist/7f4e9c2a8b1d6035e4a92c7f1b8d3e60.txt`、`dist/_headers`、`dist/_redirects` | HTML 與 `build-info.json` 嚴格 `no-cache` |
* **`dist/_headers` 完整精準規則（解決 `🔴 B-5` 零重複標頭衝突）**：
  ```text
  /*
    X-Content-Type-Options: nosniff
    X-Frame-Options: SAMEORIGIN
    Referrer-Policy: strict-origin-when-cross-origin
    Permissions-Policy: camera=(), microphone=(), geolocation=()
    Cache-Control: no-cache

  /static/*
    ! Cache-Control
    Cache-Control: public, max-age=31536000, immutable

  /previews/*
    ! Cache-Control
    Cache-Control: public, max-age=31536000, immutable

  /peaks/*
    ! Cache-Control
    Cache-Control: public, max-age=31536000, immutable

  /catalog.json
    ! Cache-Control
    Cache-Control: public, max-age=3600
    Access-Control-Allow-Origin: *

  /llms.txt
    Content-Type: text/markdown; charset=utf-8

  /build-info.json
    ! Cache-Control
    Cache-Control: no-store
  ```
* **`dist/_redirects` 動態展開規則**：
  * 由 `build_site.py` 逐曲逐包展開（Wave 1 共 70 條，Wave 2 共 130 條，遠低於 Cloudflare Pages 2,000 條上限）：
    * `active_provider == "github-releases"`：
      * `/dl/<id>.ogg <github_release_base>/<track.release_tag>/<id>.ogg 302`
      * `/dl/<id>-loop.ogg <github_release_base>/<track.release_tag>/<id>-loop.ogg 302`
      * `/packs/<pack_id>.zip <github_release_base>/<pack.release_tag>/<zip_filename> 302`
    * `active_provider == "cloudflare-r2"`：
      * `/dl/<id>.ogg <r2_backup_base>/tracks/<id>.ogg 302`
      * `/dl/<id>-loop.ogg <r2_backup_base>/tracks/<id>-loop.ogg 302`
      * `/packs/<pack_id>.zip <r2_backup_base>/packs/<zip_filename> 302`
* **JSON-LD 嚴格對齊契約**：
  * License URL 固定映射：`CC0-1.0` ➔ `"https://creativecommons.org/publicdomain/zero/1.0/"`；`CC-BY-4.0` ➔ `"https://creativecommons.org/licenses/by/4.0/"`。
  * `creator` / `byArtist` / `publisher` 統一指向 `{"@type": "Person", "@id": "https://ai-purplemaple.com/#creator", "name": "紫楓 (AI王紫楓 / Purple Maple)", "url": "https://ai-purplemaple.com/"}`。
  * 合輯頁 `MusicPlaylist` 內含 `track: MusicRecording[]`，每首含 `name`、`duration`（ISO 8601）、`license`、`isAccessibleForFree: true`、`audio: {"@type": "AudioObject", "contentUrl": "https://bgm.ai-purplemaple.com/dl/<id>.ogg", "encodingFormat": "audio/ogg"}`。
* **視覺與字體契約（提案 A ＋ `pm-ui-antislop`）**：
  * **字體堆疊（0 KB CJK ＋ `< 45 KB` 拉丁展示／等寬）**：
    * 拉丁展示：Google Fonts 僅載入 `Space Grotesk:wght@500;700` ＋ `JetBrains Mono:wght@400;600`（`display=swap`＋`preconnect`，嚴禁任何 Noto CJK）。
    * 中／日／韓正文：走各語系 `:lang()` OS 原生無襯線堆疊（`zh-TW`: `"PingFang TC", "Microsoft JhengHei", sans-serif`；`ja`: `"Hiragino Kaku Gothic ProN", "Yu Gothic", "Meiryo", sans-serif`；`ko`: `"Apple SD Gothic Neo", "Malgun Gothic", sans-serif`）。
  * **AdSense 策略**：全站 60 頁 **完全不載入 `adsbygoogle.js` 與 AdSense meta**（零首屏干擾），僅於根目錄保留標準 `/ads.txt` 以符全生態系站點衛生規範。

#### 元件 5：同源 Web Audio 實機遊戲試聽器 `static/js/player.js`
* **HTML DOM 介面契約**：
  * 曲目列：`<article class="track-row" id="track-<id>" data-track-id="<id>" data-pack="<pack_id>" data-license="<CC0-1.0|CC-BY-4.0>" data-dialogue="<true|false>" data-bpm="<bpm>" data-preview-ogg="/previews/<id>.ogg?v=..." data-preview-m4a="/previews/<id>.m4a?v=..." data-m4a-trim="<sec>" data-m4a-dur="<sec>" data-peaks="/peaks/<id>.json?v=..." data-credit="..." data-steam="...">`
  * 篩選器 DOM ID：`#filter-search`、`#filter-license`（按鈕群 `data-filter-license="all|CC0-1.0|CC-BY-4.0"`）、`#filter-dialogue`、`#filter-saved`、`#track-count`。
  * 底部常駐監聽條：`#transport-dock`（含播放／暫停、進度與接縫前 4 秒鈕 `#btn-seam-test`、800Hz 暫停模擬鈕 `#btn-pause-filter`、SFX 測試墊 `[data-sfx="click|slash|blip"]`）。
  * 收藏狀態：`localStorage["pm_bgm_saved_v1"]` 存 JSON 字串陣列 `["pm-01-crimson-blade", ...]`。
* **修正後的雙軌狀態機（解決 `🟡 M-5` 狀態回跳與焦點劫持）**：
  ```mermaid
  stateDiagram-v2
      [*] --> Idle
      Idle --> Loading : 播放 (逾時 10s)
      Loading --> PlayingWebAudio : decodeAudioData 成功
      Loading --> PlayingFallbackAudio : decodeAudioData 失敗 (顯示降級提示、禁用800Hz濾波)
      Loading --> ErrorState : 網路 404/逾時 (顯示重試 + /dl/<id>.ogg)
      PlayingWebAudio --> PausedWebAudio : 暫停
      PausedWebAudio --> PlayingWebAudio : 續播
      PlayingFallbackAudio --> PausedFallback : 暫停
      PausedFallback --> PlayingFallbackAudio : 續播
      PlayingFallbackAudio --> ErrorState : audio error
      PlayingWebAudio --> Loading : 切換曲目
      PlayingFallbackAudio --> Loading : 切換曲目
  ```
  * **音訊路由**：BGM 經 `BiquadFilterNode`（關閉時 bypass / 開啟時 `lowpass 800Hz, Q=0.7`）➔ `bgmGain` ➔ `destination`；**3 種程式合成 SFX 直接接 `sfxGain` ➔ `destination`（嚴格繞過低通濾波器）**：
    * `click`：1200Hz→400Hz 短三角波（35ms）
    * `slash`：帶通濾波白噪聲 2400Hz→600Hz 掃頻（140ms）
    * `blip`：660Hz 方波對話打字音（25ms，3 連發間隔 55ms）
  * **快捷鍵保護**：僅當 `document.activeElement` 非 `INPUT / TEXTAREA / SELECT / BUTTON / A` 且非 `isContentEditable` 時，`Space` 才切換播放／暫停、`L` 觸發接縫前 4 秒。
  * **GA4 自訂事件**：`bgm_play_start`（`track_id`, `pack_id`, `license`, `engine_mode`）、`bgm_seam_test`、`bgm_credit_copy`（`copy_type: "credit" | "steam"`）、`bgm_download_click`（`asset_type: "full_ogg" | "loop_ogg" | "pack_zip"`）。

#### 元件 6：Cloudflare Pages 與 `pm.py` 上架整合
* **Cloudflare Pages 專案設定**（Dashboard 一次綁定公開庫 `tbpfs/purplemaple-bgm`）：
  * Project name：`purplemaple-bgm`
  * Production branch：`main`
  * Build command：`python3 scripts/fetch_previews.py && python3 build_site.py`
  * Build output directory：`dist`
  * 環境變數：`PYTHON_VERSION=3.12`
  * Custom domain：`bgm.ai-purplemaple.com`（由 Cloudflare Pages 自動配置同帳號同區 DNS 與 Edge SSL，零 ACME 衝突）。
* **`antigravity-backup/scripts/pm.py` 擴充規格**：
  * `deploy_target == "cloudflare-pages"` 執行順序：
    1. `verify`（一律全量掃描 `dist/`，不因 `--changed-only` 略過 `.gitignore` 產物）
    2. `git commit & push origin main`
    3. 輪詢 `https://<custom_domain>/build-info.json`（每 5s，上限 180s，`--skip-wait` 可跳過初次引導）直到 `git_sha == head_full`
    4. `purge_cloudflare_paths()`
    5. `run_live_smoke(base_url, smoke_paths, check_blocked_paths=True)`（驗 60 頁抽樣、`404.html` 阻擋 `/server.py` 與 `/.env`）＋ 新增 **`run_redirect_smoke(base_url, redirect_smoke_paths)`**（以自訂 `NoRedirectHandler` 驗證 `/dl/...` 與 `/packs/...` 回傳 `HTTP 302` 且 `Location` 符合預期前綴，不下載大檔）
    6. `indexnow_push.py` ＋ `AI_HANDOFF.md` & Issue `#5` 交接。

---

## 3. Alternatives Considered（駁回方案與技術理由）

| 主題 | 駁回方案 | 明確技術理由 |
| :--- | :--- | :--- |
| **靜態託管** | GitHub Pages + Cloudflare 橘雲代理 | 90 天 Let's Encrypt HTTP-01 續期遭攔截易爆 HTTP 526；不支援 `_headers` 與 `_redirects`。改用 **Cloudflare Pages**（同為 \$0 免綁卡、連同公開 GitHub Repo）。 |
| **試聽格式** | 單一 31s 切半 `.m4a`（裸開 `loop=true`） | AAC priming silence 造成 40–80ms 接縫頓點，且切半與 62s 真循環窗脫鉤。改採 **完整循環體雙格式（主 64k `.ogg` ＋ Safari 精準對齊偏移 `.m4a`）**。 |
| **預覽檔版本控管** | 直接把 30–60 個 `.m4a`/`.ogg` commit 進 Git | 汙染 Git 歷史並拖慢 `pip install maple-looper`。改打包為 Release 預覽包，由 Cloudflare Pages 建置期 `fetch_previews.py` 校驗拉取，Repo 永遠 `< 2 MB`。 |
| **尾奏處理** | 保留 `.ogg` 循環點後的原始尾奏 | 破壞 Godot 4 EOF 折返循環並導致跨接點後線性播放爆音。改為嚴格截斷於 `loop_end_sample`。 |
| **SEO 頁數** | 30 首 × 4 語 ＝ 120 個單曲薄內容頁 | 易觸發 Google Scaled Content Abuse 與 Crawl Budget 稀釋。改為 4 語 60 頁高密度合輯與工具實戰頁（單曲用 `#track-<id>` 錨點聚焦）。 |
| **DSP 依賴** | `librosa` + `mutagen` | 拉入重型編譯相依（`numba`/`llvmlite`），新手安裝門檻高。改用純 `numpy` ＋ `ffmpeg`/`ffprobe`（`-metadata:s:a:0`）。 |

---

## 4. Detailed Implementation Plan（檔案級變更全清冊）

### 4.1 新建公開開源庫：`tbpfs/purplemaple-bgm`（本機目錄 `purplemaple-bgm/`）
| 檔案路徑（相對 Repo 根目錄） | 操作 | 職責與驗證要件 |
| :--- | :---: | :--- |
| `README.md` | 新增 | 英／繁中雙語門面、`bgm.ai-purplemaple.com` 連結、`maple-looper` 安裝與範例、AI Agent `/catalog.json` 一鍵取曲指令、雙層授權與 `ai-purplemaple.com` 品牌導流。 |
| `LICENSE`、`LICENSES-AUDIO.md` | 新增 | MIT 程式碼授權；`LICENSES-AUDIO.md` 明文分列 `CC0 1.0` 與 `CC BY 4.0` 策展／後製條款、可分性聲明、ACE-Step 1.5 (MIT) 透明履歷與 Steam 揭露範本。 |
| `pyproject.toml`、`.gitignore` | 新增 | 僅打包 `maple_looper/`（相依 `numpy>=1.24`）；`.gitignore` 排除 `dist/`、`local_masters/`、`*.wav`、`__pycache__/`、`.env`。 |
| `docs/designs/紫楓二次元免費遊戲BGM平台技術設計書.md` | 新增 | 本設計書定稿無本機路徑純淨版。 |
| `maple_looper/__init__.py`、`analysis.py`、`render.py`、`qa.py`、`cli.py` | 新增 | 純 `numpy + ffmpeg` SSM 節拍切點、48kHz 跨接＋常數線性 `-16 LUFS`、stream-level Vorbis Tags、雙試聽檔＋M4A 對齊偏移、接縫/中段審計檔與自動化 QA 閘門。 |
| `data/track_specs.json` | 新增 | Wave 1 30 首二次元企劃規格（10 場景 × 3 首：2×CC0 ＋ 1×CC BY 4.0 旗艦）。 |
| `data/catalog.lock.json` | 新增 | 唯一不可變真相清單（含每曲／每包 `release_tag`、SHA-256、loop samples、M4A 對齊偏移與下載後端設定）。 |
| `data/i18n/{en,zh-tw,ja,ko}.json` | 新增 | 4 語完整對應字典與正文（同鍵名樹，過 `local-llm-i18n-translator` 機械漏翻與平假名／母語質檢）。 |
| `static/peaks/*.json` | 新增 | 30 個 120 柱離線波形陣列（合計 `< 30 KB`，進 Git 供快速渲染）。 |
| `static/css/style.css` | 新增 | 提案 A OKLCH 淺色系統、紅藍雙聲道語意、OS 原生 CJK ＋ `Space Grotesk`/`JetBrains Mono`、`375px` 零溢位、行動端 6 項補丁與 `prefers-reduced-motion`。 |
| `static/js/player.js` | 新增 | 同源 Web Audio 0ms 無縫循環（Ogg 主＋Safari M4A 偏移對齊）、Canvas 波形、接縫前 4 秒、800Hz 暫停濾波、3 種繞過濾波之合成 SFX 墊、雙軌降級狀態機、搜尋欄快捷鍵防呆、GA4 事件。 |
| `static/assets/og-cover.jpg`、`static/favicon.*` | 新增 | `1200×630` JPG 分享圖與標準網站圖示組。 |
| `examples/{unity/SeamlessLoopPlayer.cs, godot/bgm_loop_loader.gd, rpgmaker/README.md, html5/webaudio-loop.js}` | 新增 | 四大引擎實機無縫循環最小可跑範例。 |
| `scripts/batch_generate.py` | 新增 | 呼叫本機 ACE-Step 1.5 REST API（`/release_task` + `/query_result`）批次生曲與斷點續跑。 |
| `scripts/publish_assets.py` | 新增 | 確定性打包（ZIP 內分 `cc0/` 與 `cc-by-4.0/`）＋ `pm-bgm-previews-<tag>.zip`、冪等同步 GitHub Releases / HF Datasets / 選配 R2、最後原子更新 `catalog.lock.json`。 |
| `scripts/fetch_previews.py` | 新增 | Cloudflare Pages / 本機建置前置：拉取並校驗預覽包 SHA-256 解壓至 `dist/previews/`。 |
| `build_site.py` | 新增 | Python 3.12 stdlib 零依賴 SSG：產出 60 頁 4 語 HTML、`dist/404.html`、`dist/build-info.json`、`_headers`、`_redirects`、`catalog.json`、`llms.txt`、`sitemap.xml`、4 語 `rss.xml`、`robots.txt`、`ads.txt`、IndexNow 金鑰檔。 |
| `tests/test_site_build.py` | 新增 | **純標準庫零外部依賴單測**（供 `pm.py verify` 與 CI 必跑）：驗 60 頁＋`404.html`、無 JS 正文、4 語全連接 `hreflang`＋自指 `canonical`、Title/Meta 長度紅線、JSON-LD 完整 CC URL 與 `#creator`、4 語漏翻閘門、`_headers` 無重複 `Cache-Control`、`_redirects` 覆蓋率、零 `adsbygoogle.js`、零本機路徑。 |
| `tests/test_maple_looper.py` | 新增 | 合成波形單測（於含 `numpy`+`ffmpeg` 環境自動執行）：驗證 SSM 切點精度、`-metadata:s:a:0` Vorbis Tags、截斷無尾奏不變量與 QA 攔截人工插入爆音。 |
| `.github/workflows/ci.yml` | 新增 | 40 碼 SHA 釘選 CI：安裝 `ffmpeg`＋`numpy`、跑 `py_compile`、`test_maple_looper.py`、`build_site.py`（帶 `--allow-mock-previews` 或拉取預覽包）與 `test_site_build.py`。 |
| `.github/workflows/weekly-asset-probe.yml` | 新增 | 每週低速（1 req/s）匿名 HTTP `HEAD` 抽檢 GitHub Releases 與 HF Dataset 可用性；失敗時寫入告警並自動開立／更新 GitHub Issue（宣告 `permissions: issues: write`）。 |

### 4.2 跨倉庫星系聯邦整合清冊（實核確切路徑）
| 所屬儲存庫與確切檔案路徑 | 操作 | 修改規格 |
| :--- | :---: | :--- |
| `antigravity-backup/scripts/pm.py`（經 `pm.py sync` 同步至本機 `bin/pm.py`） | 修改 | 新增 `deploy_target == "cloudflare-pages"`：實作 `wait_for_pages_deploy()`（輪詢 `build-info.json` 最多 180s，`--skip-wait` 可跳過）、`purge_cloudflare_paths()`、`run_live_smoke(..., check_blocked_paths=True)` 與不跟隨 302 之 `run_redirect_smoke()`。 |
| `antigravity-backup/projects.json` | 修改 | 新增 `id: "bgm"`：`is_private: false`、`local_dirs: ["purplemaple-bgm"]`、`deploy_target: "cloudflare-pages"`、`cloudrun_service: null`、`custom_domains: ["bgm.ai-purplemaple.com"]`、`public_seo_gate: true`、`verify_steps`、`purge_paths`、`smoke_paths`、`redirect_smoke_paths`、`indexnow_urls`。 |
| `antigravity-backup/scripts/indexnow_push.py` | 修改 | 於 `DEFAULT_URLS` 補入 `bgm.ai-purplemaple.com` 4 語首頁與 10 大場景合輯頁。 |
| `antigravity-portfolio_site/index.html`、`music.html`、`projects.html`、`llms.txt`、`llms-full.txt`、`tests/test_portfolio.js` | 修改 | Hub-to-Spoke 雙向掛載：`#website.hasPart` 補入 `bgm.ai-purplemaple.com`、`music.html` 補雙語免費遊戲素材入口（日文指向 `/ja/`）並明確區隔付費客製與免費公用素材、同步更新 `llms*.txt` 與測試斷言。 |
| `antigravity-oracle_deploy/linkcheck/urls.example.txt` | 修改 | 補入 `https://bgm.ai-purplemaple.com/`、`/zh-tw/`、`/ja/`、`/ko/`、`/catalog.json`、`/robots.txt`、`/sitemap.xml`、`/rss.xml`、`/ads.txt`、`/llms.txt`。 |

### 4.3 驗證與上線閉環
1. **離線單測與音訊 QA**：`test_maple_looper.py` ＋ `test_site_build.py` 100% 通過；Wave 1 30 首全部通過數學 QA 閘門與雙盲聽驗收（接縫 8 秒＋中段 3 點抽聽零誤生人聲）。
2. **雙輪 E2E**：
   * Round 1（本機 HTTP 實機瀏覽器）：驗 `375px`/`1440px` 零溢位、Chrome/Edge 實播 Ogg 無縫接縫與 Safari 模擬 M4A 對齊、接縫前 4 秒、800Hz 濾波、SFX 繞過濾波、授權篩選、4 語切換、零 Console 錯誤。
   * Round 2（`https://bgm.ai-purplemaple.com` 正式網域）：經 `pm.py ship bgm` 驗證 `build-info.json` 生效、HTML `no-cache`、`404.html` 攔截 `/server.py` 與 `/.env`、`/previews/*` `206`＋`immutable`、`/dl/*` & `/packs/*` `302` 導向正確資產、GSC `sc-domain:ai-purplemaple.com` 提交 Sitemap/4 語 RSS、Bing Webmaster 與 IndexNow 回傳 `200/202`。
