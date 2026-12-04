# Audio Assets Dual-Tier Licensing & AI Provenance Policy

This repository separates **software code** (MIT License, see `LICENSE`) from **curated game BGM audio assets** hosted at [bgm.ai-purplemaple.com](https://bgm.ai-purplemaple.com/), GitHub Releases, and Hugging Face Datasets.

---

## 1. Dual-Tier Audio Licenses

Every track in `data/catalog.lock.json` and every downloaded archive explicitly declares one of two licenses:

### Tier 1 — CC0 1.0 Universal (Public Domain Dedication)
- **License URL**: https://creativecommons.org/publicdomain/zero/1.0/
- **Applies to**: All tracks marked `license: "CC0-1.0"` (`tier: "standard"`), stored in `cc0/` inside genre ZIP packs.
- **Permissions**: Unlimited personal and commercial use in games (Steam, itch.io, mobile, web, Game Jam), videos, streams, and AI-assisted projects. No attribution legally required.
- **Optional Appreciation Credit**:
  ```text
  Music by AI王紫楓 (Purple Maple) — https://bgm.ai-purplemaple.com
  ```

### Tier 2 — CC BY 4.0 International (Flagship Curated Tracks)
- **License URL**: https://creativecommons.org/licenses/by/4.0/
- **Applies to**: All tracks marked `license: "CC-BY-4.0"` (`tier: "flagship"`), stored in `cc-by-4.0/` inside genre ZIP packs, as well as the written documentation, editorial curation, track metadata, and multilingual notes on this site.
- **Scope & Severability**: CC BY 4.0 covers the creator's human creative direction, multi-pass curation, structural editing, seamless loop engineering, mastering, and editorial compilation to the fullest extent permitted by applicable law. If any portion of an underlying AI-assisted recording is deemed ineligible for copyright protection in a given jurisdiction, the remainder of this notice and license continues in full force, and we kindly request keeping attribution intact as community goodwill.
- **Required Credit Format**:
  ```text
  Music by AI王紫楓 (Purple Maple) — https://bgm.ai-purplemaple.com (CC BY 4.0)
  ```

---

## 2. AI Provenance & Steamworks Disclosure Transparency

- **Generation Engine**: Locally executed open-source **ACE-Step 1.5** (MIT License), directed, curated, loop-engineered, and mastered (`-16 LUFS / -1.0 dBTP`) by Purple Maple (AI王紫楓).
- **Steam Pre-Generated AI Content Disclosure Template** (copy into Steamworks Content Survey if you use tracks from this library in a Steam release):
  ```text
  Pre-Generated AI Content — Audio/Music:
  Selected background music tracks were created using the open-source MIT-licensed ACE-Step 1.5 local audio model and curated, loop-engineered, and mastered by Purple Maple (AI王紫楓) at https://bgm.ai-purplemaple.com under open CC0 1.0 / CC BY 4.0 terms.
  ```

---

## 3. Need Exclusive Non-Shared Music or Vocal Themes?

If your commercial project requires exclusive non-shared rights, custom vocal themes, or separated stems, visit:
- Official Music Portfolio & Custom Commissions: https://ai-purplemaple.com/music.html
- Instant Commission Quote Calculator: https://quote.ai-purplemaple.com/
