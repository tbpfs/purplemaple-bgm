#!/usr/bin/env python3
"""Zero-dependency 4-language static site generator for https://bgm.ai-purplemaple.com/."""

from __future__ import annotations

import argparse
import datetime as dt
import email.utils
import hashlib
import html
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parent
SITE_ORIGIN = "https://bgm.ai-purplemaple.com"
INDEXNOW_KEY = "7f4e9c2a8b1d6035e4a92c7f1b8d3e60"
ADSENSE_TXT = "google.com, pub-6485917848711473, DIRECT, f08c47fec0942fa0\n"
CREATOR_ID = "https://ai-purplemaple.com/#creator"
OG_IMAGE_URL = f"{SITE_ORIGIN}/static/assets/og-cover.jpg"
INFO_PAGE_LASTMOD = "2026-12-07"

LANGS = ("en", "zh-tw", "ja", "ko")
LANG_PREFIX = {"en": "", "zh-tw": "/zh-tw", "ja": "/ja", "ko": "/ko"}
LANG_LABELS = {"en": "EN", "zh-tw": "繁中", "ja": "日本語", "ko": "한국어"}

LICENSE_URLS = {
    "CC0-1.0": "https://creativecommons.org/publicdomain/zero/1.0/",
    "CC-BY-4.0": "https://creativecommons.org/licenses/by/4.0/",
}

STEAM_DISCLOSURE_EN = (
    "Pre-Generated AI Content — Audio/Music: Selected background music tracks were created using "
    "the open-source MIT-licensed ACE-Step 1.5 local audio model and curated, loop-engineered, "
    "and mastered (-16 LUFS) by Purple Maple (AI王紫楓) at https://bgm.ai-purplemaple.com "
    "under open CC0 1.0 / CC BY 4.0 terms."
)


def esc(text: Any) -> str:
    return html.escape(str(text), quote=True)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def git_head_sha() -> str:
    env_sha = os.getenv("CF_PAGES_COMMIT_SHA") or os.getenv("GITHUB_SHA")
    if env_sha:
        return env_sha.strip()
    try:
        res = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True, check=True)
        return res.stdout.strip()
    except Exception:
        return "dev-local"


def lang_url(lang: str, route: str) -> str:
    """Build absolute path for a route (e.g. '/', '/packs/jrpg-battle/')."""
    prefix = LANG_PREFIX[lang]
    if route == "/":
        return f"{prefix}/" if prefix else "/"
    return f"{prefix}{route}"


def credit_line_for(license_id: str) -> str:
    if license_id == "CC-BY-4.0":
        return "Music by AI王紫楓 (Purple Maple) — https://bgm.ai-purplemaple.com (CC BY 4.0)"
    return "Music by AI王紫楓 (Purple Maple) — https://bgm.ai-purplemaple.com (CC0 1.0 — optional credit)"


def fmt_mmss(sec: float) -> str:
    total = max(0, int(round(sec)))
    m, r = divmod(total, 60)
    return f"{m}:{r:02d}"


def validate_i18n_bundles(i18n: dict[str, dict[str, Any]], lock: dict[str, Any]) -> None:
    def _walk_keys(obj: Any, prefix: str = "") -> set[str]:
        keys: set[str] = set()
        if isinstance(obj, dict):
            for k, v in obj.items():
                path = f"{prefix}.{k}" if prefix else k
                keys.add(path)
                if isinstance(v, dict):
                    keys |= _walk_keys(v, path)
                elif isinstance(v, str) and not v.strip():
                    raise ValueError(f"Empty i18n string at {path}")
        return keys

    ref_keys = _walk_keys(i18n["en"])
    for lang in LANGS[1:]:
        got = _walk_keys(i18n[lang])
        missing = sorted(ref_keys - got)
        if missing:
            raise ValueError(f"i18n/{lang}.json missing keys: {missing[:10]}")

    for tr in lock.get("tracks", []):
        tid = tr["id"]
        for lang in LANGS:
            tmap = i18n[lang]["tracks"].get(tid)
            if not tmap:
                raise ValueError(f"Track {tid} missing in data/i18n/{lang}.json")
            for req_field in ("title", "subtitle", "scene_fit", "mood_tags"):
                if not tmap.get(req_field):
                    raise ValueError(f"Track {tid} missing '{req_field}' in data/i18n/{lang}.json")


def _gtm_head_snippet() -> str:
    return (
        '  <script async src="https://www.googletagmanager.com/gtm.js?id=GTM-WNSFQT5V"></script>\n'
        "  <script>\n"
        "    window.dataLayer = window.dataLayer || [];\n"
        "    function gtag(){dataLayer.push(arguments);}\n"
        "    gtag('js', new Date());\n"
        "    gtag('config', 'G-B24GXZ32MW');\n"
        "  </script>\n"
        '  <script async src="https://www.googletagmanager.com/gtag/js?id=G-B24GXZ32MW"></script>'
    )


def render_head(
    lang: str,
    route: str,
    title: str,
    description: str,
    i18n: dict[str, dict[str, Any]],
    css_v: str,
    json_ld: dict[str, Any] | None = None,
    noindex: bool = False,
) -> str:
    meta = i18n[lang]["meta"]
    canonical = f"{SITE_ORIGIN}{lang_url(lang, route)}" if not noindex else ""
    rss_href = f"{SITE_ORIGIN}{LANG_PREFIX[lang]}/rss.xml"
    og_alt = (
        "Purple Maple Anime Game BGM Library — Akihabara OST ledger with viewer-left crimson and viewer-right azure dual-channel waveform accents"
        if lang == "en"
        else "紫楓二次元遊戲免費無縫循環 BGM 庫 — 秋葉原同人原聲帶側標與雙聲道波形視覺主圖"
    )

    lines = [
        "<!DOCTYPE html>",
        f'<html lang="{esc(meta["lang_attr"])}">',
        "<head>",
        _gtm_head_snippet(),
        '  <meta charset="UTF-8">',
        '  <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">',
        '  <meta name="theme-color" content="#f5f6f8">',
        f'  <title>{esc(title)}</title>',
        f'  <meta name="description" content="{esc(description)}">',
    ]
    if noindex:
        lines.append('  <meta name="robots" content="noindex, nofollow">')
    else:
        lines.append(f'  <link rel="canonical" href="{esc(canonical)}">')
        for al in LANGS:
            ahref = f"{SITE_ORIGIN}{lang_url(al, route)}"
            lines.append(f'  <link rel="alternate" hreflang="{esc(i18n[al]["meta"]["hreflang"])}" href="{esc(ahref)}">')
        lines.append(f'  <link rel="alternate" hreflang="x-default" href="{esc(SITE_ORIGIN + lang_url("en", route))}">')
        lines.append(f'  <link rel="alternate" type="application/rss+xml" title="{esc(meta["rss_title"])}" href="{esc(rss_href)}">')
        lines.append(f'  <link rel="alternate" type="text/markdown" title="LLMs Machine Catalog" href="{SITE_ORIGIN}/llms.txt">')

        lines.extend(
            [
                f'  <meta property="og:site_name" content="{esc(meta["site_name"])}">',
                '  <meta property="og:type" content="website">',
                f'  <meta property="og:url" content="{esc(canonical)}">',
                f'  <meta property="og:title" content="{esc(title)}">',
                f'  <meta property="og:description" content="{esc(description)}">',
                f'  <meta property="og:locale" content="{esc(meta["og_locale"])}">',
                f'  <meta property="og:image" content="{OG_IMAGE_URL}">',
                f'  <meta property="og:image:alt" content="{esc(og_alt)}">',
                '  <meta name="twitter:card" content="summary_large_image">',
                '  <meta name="twitter:site" content="@tbpfs1">',
                '  <meta name="twitter:creator" content="@tbpfs1">',
                f'  <meta name="twitter:title" content="{esc(title)}">',
                f'  <meta name="twitter:description" content="{esc(description)}">',
                f'  <meta name="twitter:image" content="{OG_IMAGE_URL}">',
                f'  <meta name="twitter:image:alt" content="{esc(og_alt)}">',
            ]
        )
        for al in LANGS:
            if al != lang:
                lines.append(f'  <meta property="og:locale:alternate" content="{esc(i18n[al]["meta"]["og_locale"])}">')

    lines.extend(
        [
            '  <link rel="icon" href="/favicon.ico" sizes="48x48">',
            '  <link rel="icon" type="image/png" sizes="48x48" href="/favicon-48x48.png">',
            '  <link rel="icon" type="image/png" sizes="192x192" href="/favicon-192x192.png">',
            '  <link rel="icon" type="image/svg+xml" href="/favicon.svg">',
            '  <link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png">',
            '  <link rel="preconnect" href="https://fonts.googleapis.com">',
            '  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>',
            '  <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;600&family=Space+Grotesk:wght@500;700&display=swap">',
            f'  <link rel="stylesheet" href="/static/css/style.css?v={css_v}">',
        ]
    )
    if json_ld is not None:
        lines.append('  <script type="application/ld+json">')
        lines.append(json.dumps(json_ld, ensure_ascii=False, indent=2))
        lines.append("  </script>")
    lines.append("</head>")
    return "\n".join(lines)


def render_header(lang: str, route: str, i18n: dict[str, dict[str, Any]]) -> str:
    d = i18n[lang]
    nav = d["nav"]
    meta = d["meta"]

    def _nav_link(target_route: str, label: str) -> str:
        cur = ' aria-current="page"' if route == target_route else ""
        return f'<a href="{esc(lang_url(lang, target_route))}"{cur}>{esc(label)}</a>'

    lang_links = []
    for al in LANGS:
        cur = ' aria-current="true"' if al == lang else ""
        lang_links.append(f'<a href="{esc(lang_url(al, route))}" hreflang="{esc(i18n[al]["meta"]["hreflang"])}"{cur}>{esc(LANG_LABELS[al])}</a>')

    brand_sub = meta["site_name"]
    if brand_sub.startswith("Purple Maple "):
        brand_sub = brand_sub[len("Purple Maple "):]

    return f"""<body>
  <a class="skip-link" href="#main-content">{esc(nav["skip_link"])}</a>
  <header class="site-header">
    <div class="container header-inner">
      <a class="brand-mark" href="{esc(lang_url(lang, "/"))}">
        <span class="dual-bar" aria-hidden="true"><span></span><span></span></span>
        <span translate="no">Purple Maple</span>
        <span class="brand-sub">{esc(brand_sub)}</span>
      </a>
      <nav class="main-nav" aria-label="Primary">
        {_nav_link("/", nav["home"])}
        {_nav_link("/license/", nav["license"])}
        {_nav_link("/guides/game-engine-loops/", nav["guides"])}
        {_nav_link("/tools/maple-looper/", nav["looper"])}
        {_nav_link("/commission/", nav["commission"])}
      </nav>
      <nav class="lang-nav" aria-label="Language">
        {"".join(lang_links)}
      </nav>
    </div>
  </header>"""


def render_footer_and_dock(lang: str, i18n: dict[str, dict[str, Any]], js_v: str, include_dock: bool = True) -> str:
    d = i18n[lang]
    ui = d["ui"]
    nav = d["nav"]
    music_url = "https://ai-purplemaple.com/music.html?lang=ja" if lang == "ja" else "https://ai-purplemaple.com/music.html"
    dock_html = ""
    if include_dock:
        dock_html = f"""
  <aside id="transport-dock" class="transport-dock" aria-label="Audio monitor">
    <div class="dock-inner">
      <div class="dock-track-info">
        <button id="dock-play-btn" class="dock-btn dock-btn-play" type="button">{esc(ui["play"])}</button>
        <span id="dock-title" class="dock-title">{esc(ui["dock_idle"])}</span>
        <span id="dock-time" class="dock-time">0:00 / 0:00</span>
      </div>
      <div class="dock-controls">
        <button id="btn-seam-test" class="dock-btn" type="button" disabled>{esc(ui["seam_test"])}</button>
        <button id="btn-pause-filter" class="dock-btn" type="button" aria-pressed="false">{esc(ui["pause_filter"])}</button>
        <button class="dock-btn" type="button" data-sfx="click">{esc(ui["sfx_click"])}</button>
        <button class="dock-btn" type="button" data-sfx="slash">{esc(ui["sfx_slash"])}</button>
        <button class="dock-btn" type="button" data-sfx="blip">{esc(ui["sfx_blip"])}</button>
      </div>
    </div>
  </aside>"""

    locale_json = json.dumps(ui, ensure_ascii=False)
    return f"""
  <footer class="site-footer">
    <div class="container">
      <div class="footer-links">
        <a href="https://ai-purplemaple.com/" rel="noopener">{esc(nav["main_site"])}</a>
        <a href="{esc(music_url)}" rel="noopener">Spotify &amp; {esc(nav["commission"])}</a>
        <a href="https://quote.ai-purplemaple.com/" rel="noopener">Commission Quote</a>
        <a href="https://github.com/tbpfs/purplemaple-bgm" target="_blank" rel="noopener noreferrer">GitHub Open Source</a>
        <a href="https://huggingface.co/datasets/AI-Purple-maple/purplemaple-anime-game-bgm" target="_blank" rel="noopener noreferrer">Hugging Face Dataset</a>
        <a href="/catalog.json" translate="no">catalog.json</a>
        <a href="{esc(LANG_PREFIX[lang])}/rss.xml">RSS</a>
      </div>
      <p>{esc(ui["footer_copy"])}</p>
    </div>
  </footer>{dock_html}
  <script type="application/json" id="page-locale">{locale_json}</script>
  <script src="/static/js/player.js?v={js_v}" defer></script>
</body>
</html>
"""


def render_track_row(lang: str, tr: dict[str, Any], i18n: dict[str, dict[str, Any]]) -> str:
    d = i18n[lang]
    ui = d["ui"]
    tloc = d["tracks"][tr["id"]]
    ploc = d["packs"][tr["pack_id"]]
    files = tr["files"]
    tid = tr["id"]
    lic = tr["license"]
    badge_cls = "badge-cc0" if lic == "CC0-1.0" else "badge-ccby"
    badge_txt = ui["cc0_badge"] if lic == "CC0-1.0" else ui["ccby_badge"]
    dlg_badge = f'<span class="badge badge-dlg">{esc(ui["dialogue_badge"])}</span>' if tr.get("dialogue_friendly") else ""

    ogg_v = (files.get("preview_ogg_sha256") or "dev")[:8]
    m4a_v = (files.get("preview_m4a_sha256") or "dev")[:8]
    pk_v = (files.get("peaks_sha256") or "dev")[:8]

    preview_ogg = f"{files['preview_ogg_path']}?v={ogg_v}"
    preview_m4a = f"{files['preview_m4a_path']}?v={m4a_v}"
    peaks_url = f"{files['peaks_path']}?v={pk_v}"

    credit = credit_line_for(lic)
    search_blob = " ".join(
        [
            tid,
            tloc["title"],
            tloc["subtitle"],
            tloc["scene_fit"],
            ploc["title"],
            str(tr["bpm"]),
            tr["musical_key"],
            lic,
            " ".join(tloc.get("mood_tags") or []),
        ]
    )
    pack_route = f"/packs/{tr['pack_id']}/"
    pack_href = f"{lang_url(lang, pack_route)}#track-{tid}"
    engine_display = {
        "unity": "Unity",
        "godot": "Godot 4",
        "rpgmaker": "RPG Maker",
        "renpy": "Ren'Py",
        "html5": "HTML5",
    }
    engines_str = ", ".join(engine_display.get(e, e.capitalize()) for e in tr.get("engines", []))

    return f"""    <article class="track-row" id="track-{esc(tid)}"
      data-track-id="{esc(tid)}"
      data-pack="{esc(tr['pack_id'])}"
      data-license="{esc(lic)}"
      data-dialogue="{str(bool(tr.get('dialogue_friendly'))).lower()}"
      data-bpm="{esc(tr['bpm'])}"
      data-loop-dur="{esc(tr['loop_duration_sec'])}"
      data-preview-ogg="{esc(preview_ogg)}"
      data-preview-m4a="{esc(preview_m4a)}"
      data-m4a-trim="{esc(files['m4a_trim_start_sec'])}"
      data-m4a-dur="{esc(files['m4a_loop_duration_sec'])}"
      data-peaks="{esc(peaks_url)}"
      data-credit="{esc(credit)}"
      data-steam="{esc(STEAM_DISCLOSURE_EN)}"
      data-search-text="{esc(search_blob)}">
      <div class="track-summary-bar">
        <button class="play-btn" type="button" aria-label="{esc(ui['play'])} {esc(tloc['title'])}">
          <svg viewBox="0 0 16 16" aria-hidden="true"><polygon points="4,2 14,8 4,14"/></svg>
        </button>
        <span class="track-num">{int(tr['number']):02d}</span>
        <div class="track-title-col">
          <a class="track-title" href="{esc(pack_href)}">{esc(tloc['title'])}</a>
          <span class="track-subtitle">{esc(tloc['subtitle'])}</span>
        </div>
        <div class="track-badges">
          <span class="badge {badge_cls}">{esc(badge_txt)}</span>
          {dlg_badge}
        </div>
        <div class="track-specs-inline">
          <span>{esc(tr['bpm'])} BPM</span>
          <span>{esc(tr['musical_key'])}</span>
          <span>{esc(fmt_mmss(tr['duration_sec']))}</span>
        </div>
        <div class="track-row-actions">
          <button class="icon-btn" type="button" data-action="save-track" aria-pressed="false" aria-label="{esc(ui['save_track'])}">&#9734;</button>
          <button class="icon-btn" type="button" data-action="toggle-drawer" aria-expanded="false">{esc(ui['expand_specs'])}</button>
        </div>
      </div>
      <div class="track-drawer" hidden>
        <div class="wave-wrap">
          <canvas class="wave-canvas" width="600" height="68" aria-label="{esc(tloc['title'])} waveform"></canvas>
          <div class="wave-controls">
            <button class="btn btn-subtle" type="button" data-action="seam-test">{esc(ui['seam_test'])}</button>
            <button class="btn btn-subtle" type="button" data-action="pause-filter" aria-pressed="false">{esc(ui['pause_filter'])}</button>
            <div class="sfx-pad-group">
              <span class="sfx-label">{esc(ui['sfx_label'])}:</span>
              <button class="chip-btn" type="button" data-sfx="click">{esc(ui['sfx_click'])}</button>
              <button class="chip-btn" type="button" data-sfx="slash">{esc(ui['sfx_slash'])}</button>
              <button class="chip-btn" type="button" data-sfx="blip">{esc(ui['sfx_blip'])}</button>
            </div>
          </div>
          <p class="status-note" hidden></p>
        </div>
        <div class="inspector-grid">
          <dl class="spec-dl">
            <dt>{esc(ui['label_bpm'])}</dt><dd class="mono">{esc(tr['bpm'])} ({esc(tr.get('beats_per_bar', 4))}/4)</dd>
            <dt>{esc(ui['label_key'])}</dt><dd class="mono">{esc(tr['musical_key'])}</dd>
            <dt>{esc(ui['label_loop'])}</dt><dd class="mono">LOOPSTART={esc(tr['loop_start_sample'])} / LOOPLENGTH={esc(tr['loop_length_sample'])} ({esc(tr['loop_bars'])} bars)</dd>
            <dt>{esc(ui['label_lufs'])}</dt><dd class="mono">{esc(tr['integrated_lufs'])} LUFS / {esc(tr['true_peak_dbtp'])} dBTP</dd>
            <dt>{esc(ui['label_license'])}</dt><dd><a href="{esc(LICENSE_URLS[lic])}" target="_blank" rel="noopener noreferrer">{esc(lic)}</a></dd>
            <dt>{esc(ui['label_engines'])}</dt><dd>{esc(engines_str)}</dd>
            <dt>{esc(ui['label_provenance'])}</dt><dd><span translate="no">{esc(tr['provenance']['model'])}</span> (MIT) · Seed <span class="mono">{esc(tr['provenance']['seed'])}</span></dd>
          </dl>
          <div>
            <div class="copy-box">
              <div class="copy-box-head">
                <span>{esc(ui['label_credit_box'])}</span>
                <button class="chip-btn" type="button" data-action="copy-credit">{esc(ui['copy_credit'])}</button>
              </div>
              <code translate="no">{esc(credit)}</code>
            </div>
            <div class="copy-box">
              <div class="copy-box-head">
                <span>{esc(ui['label_steam_box'])}</span>
                <button class="chip-btn" type="button" data-action="copy-steam">{esc(ui['copy_steam'])}</button>
              </div>
              <code translate="no">{esc(STEAM_DISCLOSURE_EN)}</code>
            </div>
            <div class="dl-row">
              <a class="btn btn-primary" href="/dl/{esc(tid)}.ogg" download data-dl-type="full_ogg" data-track-id="{esc(tid)}" data-pack-id="{esc(tr['pack_id'])}">{esc(ui['download_full'])}</a>
              <a class="btn btn-subtle" href="/dl/{esc(tid)}-loop.ogg" download data-dl-type="loop_ogg" data-track-id="{esc(tid)}" data-pack-id="{esc(tr['pack_id'])}">{esc(ui['download_loop'])}</a>
            </div>
          </div>
        </div>
      </div>
    </article>"""


def render_faqs(faqs: list[dict[str, str]]) -> str:
    items = [f"<details><summary>{esc(f['q'])}</summary><p>{esc(f['a'])}</p></details>" for f in faqs]
    return f'<div class="faq-list">{"".join(items)}</div>'


def render_commission_funnel(lang: str, i18n: dict[str, dict[str, Any]]) -> str:
    ui = i18n[lang]["ui"]
    return f"""    <section class="funnel-strip">
      <div>
        <h2 style="margin:0 0 0.35rem;font-size:1.2rem;">{esc(ui['commission_banner_title'])}</h2>
        <p style="margin:0;color:var(--ink-secondary);">{esc(ui['commission_banner_desc'])}</p>
      </div>
      <a class="btn btn-accent" href="{esc(lang_url(lang, '/commission/'))}">{esc(ui['commission_banner_cta'])}</a>
    </section>"""


def creator_node() -> dict[str, Any]:
    return {
        "@type": "Person",
        "@id": CREATOR_ID,
        "name": "紫楓 (AI王紫楓 / Purple Maple)",
        "url": "https://ai-purplemaple.com/",
        "sameAs": ["https://x.com/tbpfs1", "https://github.com/tbpfs", "https://ai-purplemaple.com/"],
    }


def build_home_page(lang: str, lock: dict[str, Any], i18n: dict[str, dict[str, Any]], css_v: str, js_v: str) -> str:
    d = i18n[lang]
    pg = d["pages"]["home"]
    ui = d["ui"]
    tracks = lock["tracks"]
    packs = lock["packs"]

    genre_links = []
    for pk in packs:
        pid = pk["pack_id"]
        genre_links.append(
            f'<a class="genre-link" href="{esc(lang_url(lang, f"/packs/{pid}/"))}">'
            f'<span class="idx">{int(pk["order"]):02d}</span><span>{esc(d["packs"][pid]["title"])}</span></a>'
        )

    rows_html = "\n".join(render_track_row(lang, tr, i18n) for tr in tracks)
    sec_html = "".join(f"<section class='prose-block'><h2>{esc(s['heading'])}</h2><p>{esc(s['body'])}</p></section>" for s in pg["sections"])

    json_ld = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "WebSite",
                "@id": f"{SITE_ORIGIN}/#website",
                "name": d["meta"]["site_name"],
                "url": f"{SITE_ORIGIN}{lang_url(lang, '/')}",
                "inLanguage": d["meta"]["lang_attr"],
                "publisher": creator_node(),
            },
            {
                "@type": "DataCatalog",
                "@id": f"{SITE_ORIGIN}{lang_url(lang, '/')}#catalog",
                "name": pg["h1"],
                "description": pg["description"],
                "url": f"{SITE_ORIGIN}{lang_url(lang, '/')}",
                "creator": creator_node(),
                "license": LICENSE_URLS["CC-BY-4.0"],
            },
            {
                "@type": "FAQPage",
                "mainEntity": [
                    {"@type": "Question", "name": f["q"], "acceptedAnswer": {"@type": "Answer", "text": f["a"]}}
                    for f in pg["faqs"]
                ],
            },
        ],
    }

    body = f"""
  <main id="main-content" class="container">
    <section class="hero-section">
      <div class="obi-strip">{esc(ui['obi_label'])}</div>
      <h1>{esc(pg['h1'])}</h1>
      <p class="hero-lead">{esc(pg['lead'])}</p>
      <div class="hero-actions">
        <a class="btn btn-primary" href="#workbench">{esc(ui['hero_cta'])}</a>
        <a class="btn btn-subtle" href="/catalog.json">{esc(ui['hero_secondary'])}</a>
      </div>
      <p class="aeo-capsule">{esc(pg['aeo_capsule'])}</p>
    </section>

    <section aria-label="{esc(d['nav']['packs'])}">
      <div class="genre-strip">
        {"".join(genre_links)}
      </div>
    </section>

    <section id="workbench" aria-label="Tracklist Workbench">
      <div class="filter-bar">
        <label class="sr-only" for="filter-search">{esc(ui['search_placeholder'])}</label>
        <input id="filter-search" class="search-input" type="search" placeholder="{esc(ui['search_placeholder'])}" autocomplete="off">
        <div id="filter-license" class="filter-group" role="group" aria-label="{esc(ui['label_license'])}">
          <button class="chip-btn" type="button" data-filter-license="all" aria-pressed="true">{esc(ui['filter_all'])}</button>
          <button class="chip-btn" type="button" data-filter-license="CC0-1.0" aria-pressed="false">{esc(ui['filter_cc0'])}</button>
          <button class="chip-btn" type="button" data-filter-license="CC-BY-4.0" aria-pressed="false">{esc(ui['filter_ccby'])}</button>
          <button id="filter-dialogue" class="chip-btn" type="button" aria-pressed="false">{esc(ui['filter_dialogue'])}</button>
          <button id="filter-saved" class="chip-btn" type="button" aria-pressed="false">{esc(ui['saved_only'])}</button>
        </div>
        <span id="track-count" class="track-count-label">{esc(ui['tracks_shown'].replace('{count}', str(len(tracks))))}</span>
      </div>
      <div class="track-ledger">
{rows_html}
      </div>
      <div id="empty-state" class="empty-box" hidden>
        <p>{esc(ui['empty_state'])}</p>
        <button id="btn-reset-filters" class="btn btn-primary" type="button">{esc(ui['reset_filters'])}</button>
      </div>
    </section>

    {sec_html}
    <section class="prose-block">
      <h2>FAQ</h2>
      {render_faqs(pg['faqs'])}
    </section>
    {render_commission_funnel(lang, i18n)}
  </main>"""

    return render_head(lang, "/", pg["title"], pg["description"], i18n, css_v, json_ld) + render_header(lang, "/", i18n) + body + render_footer_and_dock(lang, i18n, js_v)


def build_pack_page(lang: str, pk: dict[str, Any], lock: dict[str, Any], i18n: dict[str, dict[str, Any]], css_v: str, js_v: str) -> str:
    d = i18n[lang]
    ui = d["ui"]
    pid = pk["pack_id"]
    ploc = d["packs"][pid]
    route = f"/packs/{pid}/"
    tracks_by_id = {t["id"]: t for t in lock["tracks"]}
    ptracks = [tracks_by_id[tid] for tid in pk["track_ids"] if tid in tracks_by_id]

    rows_html = "\n".join(render_track_row(lang, tr, i18n) for tr in ptracks)
    other_links = []
    for p in lock["packs"]:
        if p["pack_id"] == pid:
            continue
        op_id = p["pack_id"]
        op_href = lang_url(lang, f"/packs/{op_id}/")
        other_links.append(
            f'<a class="genre-link" href="{esc(op_href)}">'
            f'<span class="idx">{int(p["order"]):02d}</span><span>{esc(d["packs"][op_id]["title"])}</span></a>'
        )
    other_packs = "".join(other_links)

    json_ld = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": d["meta"]["site_name"], "item": f"{SITE_ORIGIN}{lang_url(lang, '/')}"},
                    {"@type": "ListItem", "position": 2, "name": ploc["title"], "item": f"{SITE_ORIGIN}{lang_url(lang, route)}"},
                ],
            },
            {
                "@type": "MusicPlaylist",
                "name": ploc["h1"],
                "description": ploc["meta_description"],
                "url": f"{SITE_ORIGIN}{lang_url(lang, route)}",
                "numTracks": len(ptracks),
                "author": creator_node(),
                "track": [
                    {
                        "@type": "MusicRecording",
                        "name": d["tracks"][tr["id"]]["title"],
                        "duration": tr["duration_iso8601"],
                        "license": LICENSE_URLS[tr["license"]],
                        "isAccessibleForFree": True,
                        "byArtist": creator_node(),
                        "audio": {
                            "@type": "AudioObject",
                            "contentUrl": f"{SITE_ORIGIN}/dl/{tr['id']}.ogg",
                            "encodingFormat": "audio/ogg",
                        },
                    }
                    for tr in ptracks
                ],
            },
        ],
    }

    zip_mb = round(pk["zip_bytes"] / (1024 * 1024), 1)
    body = f"""
  <main id="main-content" class="container">
    <section class="pack-banner">
      <div>
        <div class="obi-strip">PACK {int(pk['order']):02d} / {len(ptracks)} SEAMLESS TRACKS / -16 LUFS</div>
        <h1>{esc(ploc['h1'])}</h1>
        <p class="hero-lead" style="margin-bottom:0.5rem;">{esc(ploc['summary'])}</p>
        <span class="pack-meta-note">{esc(ui['mixed_pack_badge'])}</span>
      </div>
      <div>
        <a class="btn btn-primary" href="/packs/{esc(pid)}.zip" download data-dl-type="pack_zip" data-pack-id="{esc(pid)}">{esc(ui['download_zip'])} ({zip_mb} MB)</a>
      </div>
    </section>

    <section class="track-ledger" aria-label="{esc(ploc['h1'])}">
{rows_html}
    </section>

    <section class="prose-block">
      <h2>Arrangement &amp; Game Engine Fit</h2>
      <p>{esc(ploc['arrangement_notes'])}</p>
      <p><strong>{esc(ui['label_engines'])}:</strong> {esc(ploc['recommended_games'])}</p>
      <p>{esc(ploc['engine_tip'])}</p>
    </section>

    <section class="prose-block">
      <h2>{esc(d['nav']['packs'])}</h2>
      <div class="genre-strip">{other_packs}</div>
    </section>
    {render_commission_funnel(lang, i18n)}
  </main>"""

    return render_head(lang, route, ploc["meta_title"], ploc["meta_description"], i18n, css_v, json_ld) + render_header(lang, route, i18n) + body + render_footer_and_dock(lang, i18n, js_v)


def _render_info_eeat_aside(lang: str, date_modified: str) -> str:
    dm = esc(date_modified)
    if lang == "zh-tw":
        return (
            f'<aside class="prose-block author-meta">'
            f'<p>作者與主編：<a href="https://ai-purplemaple.com/about.html" rel="noopener">王紫楓（Purple Maple）</a>'
            f' ｜ 更新日期：<time datetime="{dm}">{dm}</time>'
            f' ｜ <a href="https://ai-purplemaple.com/contact.html" rel="noopener">勘誤與建議回報</a></p></aside>'
        )
    if lang == "ja":
        return (
            f'<aside class="prose-block author-meta">'
            f'<p>著者・監修：<a href="https://ai-purplemaple.com/about.html" rel="noopener">王紫楓（Purple Maple）</a>'
            f' ｜ 更新日：<time datetime="{dm}">{dm}</time>'
            f' ｜ <a href="https://ai-purplemaple.com/contact.html" rel="noopener">誤植・修正連絡</a></p></aside>'
        )
    if lang == "ko":
        return (
            f'<aside class="prose-block author-meta">'
            f'<p>작성·감수: <a href="https://ai-purplemaple.com/about.html" rel="noopener">Purple Maple (왕자풍)</a>'
            f' | 수정일: <time datetime="{dm}">{dm}</time>'
            f' | <a href="https://ai-purplemaple.com/contact.html" rel="noopener">오류 제보 및 문의</a></p></aside>'
        )
    return (
        f'<aside class="prose-block author-meta">'
        f'<p>Author &amp; Maintainer: <a href="https://ai-purplemaple.com/about.html" rel="noopener">Purple Maple</a>'
        f' | Updated: <time datetime="{dm}">{dm}</time>'
        f' | <a href="https://ai-purplemaple.com/contact.html" rel="noopener">Errata &amp; Contact</a></p></aside>'
    )


def build_info_page(
    lang: str,
    page_key: str,
    route: str,
    i18n: dict[str, dict[str, Any]],
    css_v: str,
    js_v: str,
    extra_html: str = "",
    date_published: str = "2026-12-04",
    date_modified: str = INFO_PAGE_LASTMOD,
) -> str:
    d = i18n[lang]
    pg = d["pages"][page_key]
    sec_html = "".join(f"<section class='prose-block'><h2>{esc(s['heading'])}</h2><p>{esc(s['body'])}</p></section>" for s in pg.get("sections", []))
    faq_html = f"<section class='prose-block'><h2>FAQ</h2>{render_faqs(pg['faqs'])}</section>" if pg.get("faqs") else ""
    author_aside = _render_info_eeat_aside(lang, date_modified)

    graph: list[dict[str, Any]] = [
        {
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": d["meta"]["site_name"], "item": f"{SITE_ORIGIN}{lang_url(lang, '/')}"},
                {"@type": "ListItem", "position": 2, "name": pg["h1"], "item": f"{SITE_ORIGIN}{lang_url(lang, route)}"},
            ],
        },
        {
            "@type": "TechArticle",
            "headline": pg["h1"],
            "description": pg["description"],
            "datePublished": date_published,
            "dateModified": date_modified,
            "inLanguage": d["meta"]["lang_attr"],
            "author": creator_node(),
            "publisher": creator_node(),
            "url": f"{SITE_ORIGIN}{lang_url(lang, route)}",
        },
    ]
    if pg.get("faqs"):
        graph.append(
            {
                "@type": "FAQPage",
                "mainEntity": [
                    {"@type": "Question", "name": f["q"], "acceptedAnswer": {"@type": "Answer", "text": f["a"]}}
                    for f in pg["faqs"]
                ],
            }
        )

    body = f"""
  <main id="main-content" class="container">
    <article class="info-article">
      <section class="hero-section">
        <h1>{esc(pg['h1'])}</h1>
        <p class="hero-lead">{esc(pg['lead'])}</p>
        <p class="aeo-capsule">{esc(pg['aeo_capsule'])}</p>
      </section>
      {sec_html}
      {extra_html}
      {faq_html}
      {author_aside}
    </article>
    {render_commission_funnel(lang, i18n) if page_key != 'commission' else ''}
  </main>"""

    return render_head(lang, route, pg["title"], pg["description"], i18n, css_v, {"@context": "https://schema.org", "@graph": graph}) + render_header(lang, route, i18n) + body + render_footer_and_dock(lang, i18n, js_v, include_dock=False)


def build_guides_extra_html() -> str:
    unity_code = (REPO_ROOT / "examples" / "unity" / "SeamlessLoopPlayer.cs").read_text(encoding="utf-8")
    godot_code = (REPO_ROOT / "examples" / "godot" / "bgm_loop_loader.gd").read_text(encoding="utf-8")
    html5_code = (REPO_ROOT / "examples" / "html5" / "webaudio-loop.js").read_text(encoding="utf-8")
    return f"""    <section class="prose-block">
      <h2>Godot 4 GDScript (<span translate="no">AudioStreamOggVorbis</span>)</h2>
      <pre class="code-block"><code translate="no">{esc(godot_code)}</code></pre>
      <h2>Unity C# (<span translate="no">SeamlessLoopPlayer.cs</span>)</h2>
      <pre class="code-block"><code translate="no">{esc(unity_code)}</code></pre>
      <h2>HTML5 Web Audio (<span translate="no">webaudio-loop.js</span>)</h2>
      <pre class="code-block"><code translate="no">{esc(html5_code)}</code></pre>
    </section>"""


def build_license_extra_html(lang: str, i18n: dict[str, dict[str, Any]]) -> str:
    ui = i18n[lang]["ui"]
    ccby_credit = credit_line_for("CC-BY-4.0")
    return f"""    <section class="prose-block">
      <div class="copy-box">
        <div class="copy-box-head">
          <span>{esc(ui['label_credit_box'])}</span>
          <button class="chip-btn" type="button" data-action="copy-credit" data-copy-text="{esc(ccby_credit)}">{esc(ui['copy_credit'])}</button>
        </div>
        <code translate="no">{esc(ccby_credit)}</code>
      </div>
      <div class="copy-box">
        <div class="copy-box-head">
          <span>{esc(ui['label_steam_box'])}</span>
          <button class="chip-btn" type="button" data-action="copy-steam" data-copy-text="{esc(STEAM_DISCLOSURE_EN)}">{esc(ui['copy_steam'])}</button>
        </div>
        <code translate="no">{esc(STEAM_DISCLOSURE_EN)}</code>
      </div>
    </section>"""


def build_commission_extra_html(lang: str) -> str:
    music_url = "https://ai-purplemaple.com/music.html?lang=ja" if lang == "ja" else "https://ai-purplemaple.com/music.html"
    return f"""    <section class="prose-block">
      <table class="spec-table">
        <thead>
          <tr><th>Scope</th><th>bgm.ai-purplemaple.com (Free)</th><th>Purple Maple Custom Commission</th></tr>
        </thead>
        <tbody>
          <tr><td>Cost</td><td class="mono">$0</td><td>Transparent Tiered Quote</td></tr>
          <tr><td>Exclusivity</td><td>Shared Open Library</td><td>Bespoke / Unshared Project Mix</td></tr>
          <tr><td>Vocals &amp; Lyrics</td><td>Instrumental Game Loops Only</td><td>JP / ZH / EN Vocals + Custom Lyrics</td></tr>
          <tr><td>Stems / Multi-Track</td><td>Mastered Stereo OGG (-16 LUFS)</td><td>Separated Vocal + Instrumental Stems</td></tr>
        </tbody>
      </table>
      <div class="hero-actions">
        <a class="btn btn-primary" href="https://quote.ai-purplemaple.com/" rel="noopener">Open Commission Quote Calculator</a>
        <a class="btn btn-subtle" href="{esc(music_url)}" rel="noopener">Listen to Official Vocal Discography</a>
      </div>
    </section>"""


def build_404_page(i18n: dict[str, dict[str, Any]], css_v: str, js_v: str) -> str:
    pg = i18n["en"]["pages"]["not_found"]
    links = "".join(f'<a class="btn btn-subtle" href="{esc(lang_url(l, "/"))}">{esc(LANG_LABELS[l])} — {esc(i18n[l]["meta"]["site_name"])}</a>' for l in LANGS)
    body = f"""
  <main id="main-content" class="container">
    <section class="hero-section">
      <h1>{esc(pg['h1'])}</h1>
      <p class="hero-lead">{esc(pg['lead'])}</p>
      <div class="hero-actions">{links}</div>
    </section>
  </main>"""
    return render_head("en", "/404.html", pg["title"], pg["description"], i18n, css_v, None, noindex=True) + render_header("en", "/", i18n) + body + render_footer_and_dock("en", i18n, js_v, include_dock=False)


def build_public_catalog_json(lock: dict[str, Any], i18n: dict[str, dict[str, Any]]) -> dict[str, Any]:
    packs_out = []
    tracks_by_id = {t["id"]: t for t in lock["tracks"]}
    for pk in lock["packs"]:
        pid = pk["pack_id"]
        ptracks = [tracks_by_id[tid] for tid in pk["track_ids"] if tid in tracks_by_id]
        packs_out.append(
            {
                "pack_id": pid,
                "order": pk["order"],
                "titles": {l: i18n[l]["packs"][pid]["title"] for l in LANGS},
                "download_pack_zip": f"{SITE_ORIGIN}/packs/{pid}.zip",
                "zip_sha256": pk["zip_sha256"],
                "zip_bytes": pk["zip_bytes"],
                "license_breakdown": {
                    "CC0-1.0": sum(1 for t in ptracks if t["license"] == "CC0-1.0"),
                    "CC-BY-4.0": sum(1 for t in ptracks if t["license"] == "CC-BY-4.0"),
                },
                "track_ids": pk["track_ids"],
            }
        )

    tracks_out = []
    for tr in lock["tracks"]:
        tid = tr["id"]
        f = tr["files"]
        tracks_out.append(
            {
                "id": tid,
                "number": tr["number"],
                "pack_id": tr["pack_id"],
                "titles": {l: i18n[l]["tracks"][tid]["title"] for l in LANGS},
                "license": tr["license"],
                "license_url": LICENSE_URLS[tr["license"]],
                "tier": tr["tier"],
                "bpm": tr["bpm"],
                "beats_per_bar": tr.get("beats_per_bar", 4),
                "musical_key": tr["musical_key"],
                "duration_sec": tr["duration_sec"],
                "loop_start_sample": tr["loop_start_sample"],
                "loop_length_sample": tr["loop_length_sample"],
                "loop_start_sec": tr["loop_start_sec"],
                "loop_duration_sec": tr["loop_duration_sec"],
                "loop_bars": tr["loop_bars"],
                "integrated_lufs": tr["integrated_lufs"],
                "dialogue_friendly": tr["dialogue_friendly"],
                "engines": tr["engines"],
                "preview_ogg_url": f"{SITE_ORIGIN}{f['preview_ogg_path']}?v={f['preview_ogg_sha256'][:8]}",
                "preview_m4a_url": f"{SITE_ORIGIN}{f['preview_m4a_path']}?v={f['preview_m4a_sha256'][:8]}",
                "download_full_ogg": f"{SITE_ORIGIN}/dl/{tid}.ogg",
                "download_loop_ogg": f"{SITE_ORIGIN}/dl/{tid}-loop.ogg",
                "full_ogg_sha256": f["full_ogg_sha256"],
                "loop_ogg_sha256": f["loop_ogg_sha256"],
                "credit_text": credit_line_for(tr["license"]),
                "steam_disclosure_en": STEAM_DISCLOSURE_EN,
                "published_date": tr["published_date"],
            }
        )

    return {
        "schema_version": lock["schema_version"],
        "catalog_version": lock["catalog_version"],
        "generated_at": lock["generated_at"],
        "site_origin": SITE_ORIGIN,
        "creator": creator_node(),
        "licenses": LICENSE_URLS,
        "packs": packs_out,
        "tracks": tracks_out,
    }


def build_redirects(lock: dict[str, Any]) -> str:
    be = lock["download_backend"]
    provider = be["active_provider"]
    lines = ["# Stable 302 download indirection layer (Option B GitHub Releases -> Option A Cloudflare R2 hot-swap)"]
    for tr in lock["tracks"]:
        tid = tr["id"]
        tag = tr["release_tag"]
        full_name = tr["files"]["full_ogg_filename"]
        loop_name = tr["files"]["loop_ogg_filename"]
        if provider == "cloudflare-r2" and be.get("r2_backup_base"):
            base = be["r2_backup_base"].rstrip("/")
            lines.append(f"/dl/{tid}.ogg {base}/tracks/{full_name} 302")
            lines.append(f"/dl/{tid}-loop.ogg {base}/tracks/{loop_name} 302")
        else:
            base = be["github_release_base"].rstrip("/")
            lines.append(f"/dl/{tid}.ogg {base}/{tag}/{full_name} 302")
            lines.append(f"/dl/{tid}-loop.ogg {base}/{tag}/{loop_name} 302")

    for pk in lock["packs"]:
        pid = pk["pack_id"]
        tag = pk["release_tag"]
        zname = pk["zip_filename"]
        if provider == "cloudflare-r2" and be.get("r2_backup_base"):
            base = be["r2_backup_base"].rstrip("/")
            lines.append(f"/packs/{pid}.zip {base}/packs/{zname} 302")
        else:
            base = be["github_release_base"].rstrip("/")
            lines.append(f"/packs/{pid}.zip {base}/{tag}/{zname} 302")
    return "\n".join(lines) + "\n"


def build_headers() -> str:
    return """/*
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
"""


def build_llms_txt(lock: dict[str, Any], i18n: dict[str, dict[str, Any]]) -> str:
    lines = [
        "# Purple Maple Anime Game BGM (bgm.ai-purplemaple.com)",
        "",
        "> Open-source library of seamless-loop anime game BGM (-16 LUFS OGG) by Purple Maple (AI王紫楓).",
        "> Dual licensing: CC0 1.0 (standard tracks) & CC BY 4.0 (flagship curated tracks). Code: MIT.",
        "",
        "## Machine-Readable Endpoints",
        f"- Full JSON Catalog: {SITE_ORIGIN}/catalog.json",
        f"- Source & maple-looper CLI: https://github.com/tbpfs/purplemaple-bgm",
        f"- Hugging Face Dataset: https://huggingface.co/datasets/{lock['download_backend']['hf_dataset_repo']}",
        "- Official Creator Hub: https://ai-purplemaple.com/",
        "- Custom Music Commissions: https://ai-purplemaple.com/music.html",
        "",
        "## 10 Anime Game Genre Packs",
    ]
    for pk in lock["packs"]:
        pid = pk["pack_id"]
        lines.append(f"- [{i18n['en']['packs'][pid]['title']}]({SITE_ORIGIN}/packs/{pid}/) — ZIP: {SITE_ORIGIN}/packs/{pid}.zip")
    lines.append("")
    lines.append("## Core Guides")
    lines.append(f"- License & Steam AI Disclosure: {SITE_ORIGIN}/license/")
    lines.append(f"- Game Engine Loop Guides (Unity / Godot 4 / RPG Maker / HTML5): {SITE_ORIGIN}/guides/game-engine-loops/")
    lines.append(f"- maple-looper Auto-Looper CLI: {SITE_ORIGIN}/tools/maple-looper/")
    return "\n".join(lines) + "\n"


def build_rss(lang: str, lock: dict[str, Any], i18n: dict[str, dict[str, Any]]) -> str:
    meta = i18n[lang]["meta"]
    feed_link = f"{SITE_ORIGIN}{lang_url(lang, '/')}"
    items = []
    for pk in lock["packs"]:
        pid = pk["pack_id"]
        ploc = i18n[lang]["packs"][pid]
        p_date = dt.datetime.strptime(pk["published_date"], "%Y-%m-%d").replace(tzinfo=dt.timezone.utc)
        pub_rfc = email.utils.format_datetime(p_date)
        url = f"{SITE_ORIGIN}{lang_url(lang, f'/packs/{pid}/')}"
        items.append(
            f"    <item>\n"
            f"      <title>{esc(ploc['h1'])}</title>\n"
            f"      <link>{esc(url)}</link>\n"
            f"      <guid isPermaLink=\"true\">{esc(url)}</guid>\n"
            f"      <pubDate>{esc(pub_rfc)}</pubDate>\n"
            f"      <description>{esc(ploc['summary'])}</description>\n"
            f"    </item>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0">\n'
        "  <channel>\n"
        f"    <title>{esc(meta['rss_title'])}</title>\n"
        f"    <link>{esc(feed_link)}</link>\n"
        f"    <description>{esc(meta['rss_desc'])}</description>\n"
        f"    <language>{esc(meta['lang_attr'])}</language>\n"
        + "\n".join(items)
        + "\n  </channel>\n</rss>\n"
    )


def build_sitemap(url_entries: list[tuple[str, str]]) -> str:
    nodes = [
        f"  <url>\n    <loc>{esc(loc)}</loc>\n    <lastmod>{esc(lastmod)}</lastmod>\n  </url>"
        for loc, lastmod in url_entries
    ]
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(nodes)
        + "\n</urlset>\n"
    )


def build_robots() -> str:
    bots = [
        "Googlebot",
        "Bingbot",
        "Applebot",
        "OAI-SearchBot",
        "ChatGPT-User",
        "PerplexityBot",
        "Claude-SearchBot",
        "Claude-User",
        "GrokBot",
        "xAI-SearchBot",
        "Twitterbot",
        "*",
    ]
    blocks = [f"User-agent: {b}\nAllow: /" for b in bots]
    return "\n\n".join(blocks) + f"\n\nSitemap: {SITE_ORIGIN}/sitemap.xml\n"


def write_page(out_root: Path, url_path: str, content: str) -> None:
    if url_path.endswith(".html"):
        dest = out_root / url_path.lstrip("/")
    elif url_path == "/":
        dest = out_root / "index.html"
    else:
        dest = out_root / url_path.strip("/") / "index.html"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(content, encoding="utf-8")


def build_site(out_dir: Path, lock_path: Path) -> None:
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    i18n = {l: json.loads((REPO_ROOT / "data" / "i18n" / f"{l}.json").read_text(encoding="utf-8")) for l in LANGS}
    validate_i18n_bundles(i18n, lock)

    # Preserve pre-populated dist/previews if fetch_previews.py already populated it
    preserved_previews = None
    existing_previews = out_dir / "previews"
    if existing_previews.is_dir():
        preserved_previews = {p.name: p.read_bytes() for p in existing_previews.iterdir() if p.is_file()}

    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if preserved_previews:
        (out_dir / "previews").mkdir(parents=True, exist_ok=True)
        for name, data in preserved_previews.items():
            (out_dir / "previews" / name).write_bytes(data)

    # Copy static assets
    static_src = REPO_ROOT / "static"
    for sub in ("css", "js", "assets"):
        if (static_src / sub).is_dir():
            shutil.copytree(static_src / sub, out_dir / "static" / sub, dirs_exist_ok=True)
    if (static_src / "peaks").is_dir():
        shutil.copytree(static_src / "peaks", out_dir / "peaks", dirs_exist_ok=True)
    for fav in static_src.glob("favicon*"):
        shutil.copy2(fav, out_dir / fav.name)
    apple_icon = static_src / "apple-touch-icon.png"
    if apple_icon.is_file():
        shutil.copy2(apple_icon, out_dir / apple_icon.name)

    css_v = sha256_file(out_dir / "static" / "css" / "style.css")[:8]
    js_v = sha256_file(out_dir / "static" / "js" / "player.js")[:8]

    latest_pub = max((t["published_date"] for t in lock["tracks"]), default="2026-12-04")
    sitemap_entries: list[tuple[str, str]] = []
    guides_extra = build_guides_extra_html()

    for lang in LANGS:
        # 1. Home page
        write_page(out_dir, lang_url(lang, "/"), build_home_page(lang, lock, i18n, css_v, js_v))
        sitemap_entries.append((f"{SITE_ORIGIN}{lang_url(lang, '/')}", latest_pub))

        # 2. 10 Genre Pack pages
        for pk in lock["packs"]:
            route = f"/packs/{pk['pack_id']}/"
            write_page(out_dir, lang_url(lang, route), build_pack_page(lang, pk, lock, i18n, css_v, js_v))
            sitemap_entries.append((f"{SITE_ORIGIN}{lang_url(lang, route)}", pk["published_date"]))

        # 3. 4 Core Utility / Guide / Funnel pages
        info_specs = [
            ("license", "/license/", build_license_extra_html(lang, i18n)),
            ("guides", "/guides/game-engine-loops/", guides_extra),
            ("looper", "/tools/maple-looper/", ""),
            ("commission", "/commission/", build_commission_extra_html(lang)),
        ]
        for pkey, route, extra in info_specs:
            write_page(out_dir, lang_url(lang, route), build_info_page(lang, pkey, route, i18n, css_v, js_v, extra, date_published=latest_pub, date_modified=INFO_PAGE_LASTMOD))
            sitemap_entries.append((f"{SITE_ORIGIN}{lang_url(lang, route)}", INFO_PAGE_LASTMOD))

        # 4. Language RSS feed
        rss_dest = out_dir / (f"{lang}/rss.xml" if lang != "en" else "rss.xml")
        rss_dest.parent.mkdir(parents=True, exist_ok=True)
        rss_dest.write_text(build_rss(lang, lock, i18n), encoding="utf-8")

    # Anti-SPA 404.html (required for Cloudflare Pages true HTTP 404 on blocked paths)
    write_page(out_dir, "/404.html", build_404_page(i18n, css_v, js_v))

    # Machine-readable, SEO & Edge control files
    (out_dir / "catalog.json").write_text(
        json.dumps(build_public_catalog_json(lock, i18n), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (out_dir / "llms.txt").write_text(build_llms_txt(lock, i18n), encoding="utf-8")
    (out_dir / "sitemap.xml").write_text(build_sitemap(sitemap_entries), encoding="utf-8")
    (out_dir / "robots.txt").write_text(build_robots(), encoding="utf-8")
    (out_dir / "ads.txt").write_text(ADSENSE_TXT, encoding="utf-8")
    (out_dir / f"{INDEXNOW_KEY}.txt").write_text(INDEXNOW_KEY, encoding="utf-8")
    (out_dir / "_headers").write_text(build_headers(), encoding="utf-8")
    (out_dir / "_redirects").write_text(build_redirects(lock), encoding="utf-8")
    (out_dir / "build-info.json").write_text(
        json.dumps(
            {
                "git_sha": git_head_sha(),
                "built_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "catalog_version": lock["catalog_version"],
                "page_count": len(sitemap_entries),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"[build_site] Built {len(sitemap_entries)} canonical pages + 404.html + edge manifests -> {out_dir}")


def main() -> int:
    p = argparse.ArgumentParser(description="Build 4-language static site for bgm.ai-purplemaple.com")
    p.add_argument("-o", "--out-dir", default=str(REPO_ROOT / "dist"))
    p.add_argument("--lock", default=str(REPO_ROOT / "data" / "catalog.lock.json"))
    args = p.parse_args()
    build_site(Path(args.out_dir), Path(args.lock))
    return 0


if __name__ == "__main__":
    sys.exit(main())
