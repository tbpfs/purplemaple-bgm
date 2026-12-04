# Purple Maple Anime Game BGM & `maple-looper`

[![Live Library](https://img.shields.io/badge/Live%20Library-bgm.ai--purplemaple.com-d63356)](https://bgm.ai-purplemaple.com/)
[![Dataset](https://img.shields.io/badge/Hugging%20Face-Audio%20Dataset-2486d6)](https://huggingface.co/datasets/AI-Purple-maple/purplemaple-anime-game-bgm)
[![Code License: MIT](https://img.shields.io/badge/Code-MIT-1f232c)](./LICENSE)
[![Audio License](https://img.shields.io/badge/Audio-CC0%201.0%20%26%20CC%20BY%204.0-2b8a3e)](./LICENSES-AUDIO.md)

**Open-source, royalty-free anime game BGM library (Waves 1–2: 60 seamless-loop OGG tracks across 10 genres) + zero-bloat Python auto-looper CLI (`maple-looper`) by [Purple Maple (AI王紫楓)](https://ai-purplemaple.com/).**

繁體中文・日本語・English・한국어 四語系免費商用二次元遊戲無縫循環 BGM 開源素材庫與自動切循環引擎。

---

## Why This Exists

Most free game BGM portals distribute streaming-loudness (`-14 LUFS`) MP3s with fade-out endings that stutter in game engines and overpower dialogue. Every track in **Purple Maple Anime Game BGM** is:

1. **Mathematically Verified Seamless Loop**: Bar-aligned via beat-synchronous Self-Similarity Matrix (`maple-looper`), equal-power crossfaded at 48 kHz, and strictly truncated at `loop_end` (zero outro gap in Godot 4).
2. **Engine-Ready Out of the Box**:
   - `<id>.ogg`: Full track with natural intro + stream-level `LOOPSTART` / `LOOPLENGTH` Vorbis tags (plug-and-play in **RPG Maker MV/MZ** and **Godot 4**).
   - `<id>-loop.ogg`: Pure loop body (zero-code `AudioSource.loop = true` in **Unity** and **Ren'Py**).
3. **Game-Mix Mastered**: Calibrated to **`-16.0 LUFS / <= -1.0 dBTP`** so combat SFX and character dialogue stay clear.
4. **Dual-Tier Transparent Licensing & Steam AI Disclosure**:
   - **40 Standard Tracks (`CC0 1.0`)**: Public domain commercial use with zero attribution required.
   - **20 Flagship Tracks (`CC BY 4.0`)**: Curated centerpiece tracks requiring credit: `Music by AI王紫楓 (Purple Maple) — https://bgm.ai-purplemaple.com`.
   - Every track discloses local MIT-licensed **ACE-Step 1.5** provenance and provides a 1-click **Steam Pre-Generated AI Content** disclosure template.

---

## Install & Use `maple-looper` (Zero-Bloat NumPy + FFmpeg)

Turn any raw `.wav`/`.mp3` into a game-ready seamless OGG with RPG Maker `LOOPSTART`/`LOOPLENGTH` tags, `-16 LUFS` loudness, waveform peaks, and mathematical seam click QA:

```bash
pip install git+https://github.com/tbpfs/purplemaple-bgm.git

maple-looper cut raw_battle.wav \
  --out-dir ./rendered \
  --id my-boss-01 \
  --bpm 156 \
  --key "D Minor" \
  --license CC0-1.0
```

Only requires **Python 3.10+**, **NumPy**, and **FFmpeg/FFprobe** — no `librosa` or `numba` compilation headaches.

---

## AI Coding Agent Quick-Fetch (`/catalog.json`)

Point **Cursor**, **Claude Code**, or **Antigravity** to our machine-readable catalog:

```text
Catalog URL: https://bgm.ai-purplemaple.com/catalog.json
Download Full (Intro + Loop Tags): https://bgm.ai-purplemaple.com/dl/<track-id>.ogg
Download Loop-Only (Unity/HTML5):  https://bgm.ai-purplemaple.com/dl/<track-id>-loop.ogg
Download Genre ZIP Pack:           https://bgm.ai-purplemaple.com/packs/<pack-id>.zip
```

---

## 10 Anime Game Genre Packs (60 Tracks: 6 per Pack)

| # | Pack | URL | Licenses |
| :-: | :--- | :--- | :--- |
| 01 | JRPG Battle | [bgm.ai-purplemaple.com/packs/jrpg-battle/](https://bgm.ai-purplemaple.com/packs/jrpg-battle/) | 2× CC0 1.0 + 1× CC BY 4.0 |
| 02 | Anime Boss & Dark Castle | [bgm.ai-purplemaple.com/packs/anime-boss/](https://bgm.ai-purplemaple.com/packs/anime-boss/) | 2× CC0 1.0 + 1× CC BY 4.0 |
| 03 | Mecha & Orbital Action | [bgm.ai-purplemaple.com/packs/mecha-action/](https://bgm.ai-purplemaple.com/packs/mecha-action/) | 2× CC0 1.0 + 1× CC BY 4.0 |
| 04 | Cyberpunk & Midnight City | [bgm.ai-purplemaple.com/packs/cyberpunk-city/](https://bgm.ai-purplemaple.com/packs/cyberpunk-city/) | 2× CC0 1.0 + 1× CC BY 4.0 |
| 05 | Wagakki & Sakura Fantasy | [bgm.ai-purplemaple.com/packs/wagakki-fantasy/](https://bgm.ai-purplemaple.com/packs/wagakki-fantasy/) | 2× CC0 1.0 + 1× CC BY 4.0 |
| 06 | Fantasy Town & Tavern | [bgm.ai-purplemaple.com/packs/fantasy-town/](https://bgm.ai-purplemaple.com/packs/fantasy-town/) | 2× CC0 1.0 + 1× CC BY 4.0 |
| 07 | Visual Novel Daily & VTuber | [bgm.ai-purplemaple.com/packs/vn-daily/](https://bgm.ai-purplemaple.com/packs/vn-daily/) | 2× CC0 1.0 + 1× CC BY 4.0 |
| 08 | Visual Novel Emotional | [bgm.ai-purplemaple.com/packs/vn-emotional/](https://bgm.ai-purplemaple.com/packs/vn-emotional/) | 2× CC0 1.0 + 1× CC BY 4.0 |
| 09 | Anime Chiptune & Pixel | [bgm.ai-purplemaple.com/packs/anime-chiptune/](https://bgm.ai-purplemaple.com/packs/anime-chiptune/) | 2× CC0 1.0 + 1× CC BY 4.0 |
| 10 | Mystery, Dungeon & Title | [bgm.ai-purplemaple.com/packs/mystery-system/](https://bgm.ai-purplemaple.com/packs/mystery-system/) | 2× CC0 1.0 + 1× CC BY 4.0 |

---

## Creator Ecosystem
- **Official Hub**: [ai-purplemaple.com](https://ai-purplemaple.com/)
- **Vocal Discography & Custom Commissions**: [ai-purplemaple.com/music.html](https://ai-purplemaple.com/music.html)
- **Instant Commission Quote Calculator**: [quote.ai-purplemaple.com](https://quote.ai-purplemaple.com/)
- **X (Twitter)**: [@tbpfs1](https://x.com/tbpfs1)
