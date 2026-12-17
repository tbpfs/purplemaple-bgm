"""Zero-dependency contract & SEO/GEO/a11y test suite for bgm.ai-purplemaple.com."""

from __future__ import annotations

import html
import json
import re
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from build_site import INDEXNOW_KEY, LANGS, SITE_ORIGIN, build_site


REPO_ROOT = Path(__file__).resolve().parent.parent
LOCAL_PATH_PATTERNS = ("C:\\Users\\", "C:/Users/", "/home/antigravity/", "/workspace/", "D:\\LocalLLM")
BANNED_AEO_PREFIXES = ("核心速答", "懶人包", "AEO 標準答案", "AEO 摘要")
FORBIDDEN_JA_TC_CHARS = set("沒說嗎呢吧裡們讓從點對關會來麼哪")


class TestSiteBuildContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        cls.dist = Path(cls._tmp.name) / "dist"
        cls.lock_path = REPO_ROOT / "data" / "catalog.lock.json"
        cls.lock = json.loads(cls.lock_path.read_text(encoding="utf-8"))
        build_site(cls.dist, cls.lock_path)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def test_lockfile_invariants(self) -> None:
        tracks = self.lock["tracks"]
        self.assertGreaterEqual(len(tracks), 60)
        cc0_n = sum(1 for tr in tracks if tr["license"] == "CC0-1.0")
        ccby_n = sum(1 for tr in tracks if tr["license"] == "CC-BY-4.0")
        self.assertEqual(cc0_n, 40)
        self.assertEqual(ccby_n, 20)
        self.assertGreaterEqual(len(self.lock.get("preview_bundles") or []), 2)
        for tr in tracks:
            self.assertIn(tr["license"], ("CC0-1.0", "CC-BY-4.0"))
            self.assertEqual(tr["tier"], "flagship" if tr["license"] == "CC-BY-4.0" else "standard")
            self.assertGreaterEqual(tr["loop_start_sample"], 1680)
            self.assertEqual(tr["loop_start_sample"] + tr["loop_length_sample"], tr["total_samples"])
            self.assertLessEqual(tr["files"]["preview_ogg_bytes"], 900_000)
            self.assertLessEqual(tr["files"]["preview_m4a_bytes"], 1_100_000)
            self.assertLessEqual(tr["seam_step_dbfs"], -24.0)
            self.assertLessEqual(tr["seam_hf_excess_db"], 6.0)
            self.assertTrue(-16.8 <= tr["integrated_lufs"] <= -15.2)
            self.assertLessEqual(tr["true_peak_dbtp"], -0.95)
            # Hyphen-unified filename check
            self.assertTrue(tr["files"]["loop_ogg_filename"].endswith("-loop.ogg"))

    def test_required_edge_and_geo_files_exist(self) -> None:
        required = [
            "404.html",
            "build-info.json",
            "_headers",
            "_redirects",
            "catalog.json",
            "llms.txt",
            "sitemap.xml",
            "robots.txt",
            "ads.txt",
            f"{INDEXNOW_KEY}.txt",
            "rss.xml",
            "zh-tw/rss.xml",
            "ja/rss.xml",
            "ko/rss.xml",
            "static/css/style.css",
            "static/js/player.js",
            "static/assets/og-cover.jpg",
        ]
        for rel in required:
            self.assertTrue((self.dist / rel).is_file(), f"Missing built artifact: {rel}")

        self.assertEqual((self.dist / f"{INDEXNOW_KEY}.txt").read_text(encoding="utf-8").strip(), INDEXNOW_KEY)
        not_found_html = (self.dist / "404.html").read_text(encoding="utf-8")
        self.assertIn('content="noindex, nofollow"', not_found_html)

    def test_headers_and_redirects_integrity(self) -> None:
        headers_txt = (self.dist / "_headers").read_text(encoding="utf-8")
        self.assertIn("! Cache-Control", headers_txt)
        self.assertIn("X-Frame-Options: SAMEORIGIN", headers_txt)
        self.assertIn("Content-Type: text/markdown; charset=utf-8", headers_txt)
        self.assertIn("Access-Control-Allow-Origin: *", headers_txt)

        redirects_txt = (self.dist / "_redirects").read_text(encoding="utf-8")
        for tr in self.lock["tracks"]:
            tid = tr["id"]
            self.assertIn(f"/dl/{tid}.ogg ", redirects_txt)
            self.assertIn(f"/dl/{tid}-loop.ogg ", redirects_txt)
        for pk in self.lock["packs"]:
            self.assertIn(f"/packs/{pk['pack_id']}.zip ", redirects_txt)

    def test_all_60_canonical_pages_seo_a11y_and_jsonld(self) -> None:
        sm_root = ET.fromstring((self.dist / "sitemap.xml").read_text(encoding="utf-8"))
        ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        locs = [el.text for el in sm_root.findall("s:url/s:loc", ns) if el.text]
        self.assertEqual(len(locs), 60, f"Expected 60 high-density canonical pages, got {len(locs)}")

        for loc in locs:
            rel_url = loc.replace(SITE_ORIGIN, "")
            html_path = self.dist / ("index.html" if rel_url == "/" else f"{rel_url.strip('/')}/index.html")
            self.assertTrue(html_path.is_file(), f"Sitemap URL missing HTML: {loc}")
            text = html_path.read_text(encoding="utf-8")

            # GTM/GA4 right below <head>
            head_idx = text.index("<head>")
            gtm_idx = text.index("GTM-WNSFQT5V")
            self.assertLess(gtm_idx - head_idx, 120, f"GTM must be first inside <head>: {loc}")
            self.assertIn("G-B24GXZ32MW", text)

            # No AdSense script, no CJK Google Fonts, no forbidden viewport, no local path leaks
            self.assertNotIn("adsbygoogle.js", text)
            self.assertNotIn("Noto+Sans", text)
            self.assertNotIn("user-scalable=no", text)
            self.assertNotIn("maximum-scale=1", text)
            for leak in LOCAL_PATH_PATTERNS:
                self.assertNotIn(leak, text, f"Local path leaked in {loc}: {leak}")
            for bad in BANNED_AEO_PREFIXES:
                self.assertNotIn(bad, text, f"Banned mechanical AEO prefix in {loc}: {bad}")

            # Exact canonical match + 5 hreflang links (en, zh-Hant, ja, ko, x-default)
            can_m = re.search(r'<link rel="canonical" href="([^"]+)">', text)
            self.assertIsNotNone(can_m)
            self.assertEqual(can_m.group(1), loc)
            hreflangs = set(re.findall(r'rel="alternate" hreflang="([^"]+)"', text))
            self.assertEqual(hreflangs, {"en", "zh-Hant", "ja", "ko", "x-default"})

            # SERP title & meta description length gates
            t_m = re.search(r"<title>([^<]+)</title>", text)
            d_m = re.search(r'<meta name="description" content="([^"]+)">', text)
            self.assertIsNotNone(t_m)
            self.assertIsNotNone(d_m)
            is_en = not any(rel_url.startswith(f"/{l}/") for l in ("zh-tw", "ja", "ko"))
            t_txt = html.unescape(t_m.group(1))
            d_txt = html.unescape(d_m.group(1))
            t_len = len(t_txt)
            d_len = len(d_txt)
            if is_en:
                self.assertLessEqual(t_len, 60, f"EN title too long ({t_len}): {t_txt}")
                self.assertLessEqual(d_len, 155, f"EN desc too long ({d_len}): {d_txt}")
            else:
                self.assertLessEqual(t_len, 36, f"CJK title too long ({t_len}): {t_txt}")
                self.assertLessEqual(d_len, 120, f"CJK desc too long ({d_len}): {d_txt}")

            # JSON-LD parses cleanly & points to #creator
            ld_m = re.search(r'<script type="application/ld\+json">\s*(\{.*?\})\s*</script>', text, re.S)
            self.assertIsNotNone(ld_m, f"Missing JSON-LD on {loc}")
            ld = json.loads(ld_m.group(1))
            ld_str = json.dumps(ld, ensure_ascii=False)
            self.assertIn("https://ai-purplemaple.com/#creator", ld_str)

            # Language-specific purity checks
            if rel_url.startswith("/ja/"):
                bad_ja = [ch for ch in FORBIDDEN_JA_TC_CHARS if ch in text]
                self.assertEqual(bad_ja, [], f"Traditional-Chinese leakage in JA page {loc}: {bad_ja}")
                hiragana = len(re.findall(r"[\u3040-\u309f]", text))
                self.assertGreater(hiragana, 40, f"Too few hiragana chars on JA page {loc}")
            elif rel_url.startswith("/ko/"):
                hangul = len(re.findall(r"[\uac00-\ud7a3]", text))
                self.assertGreater(hangul, 40, f"Too few Hangul chars on KO page {loc}")

            # Hash cache-busting on CSS/JS
            self.assertRegex(text, r'/static/css/style\.css\?v=[0-9a-f]{8}')
            self.assertRegex(text, r'/static/js/player\.js\?v=[0-9a-f]{8}')

    def test_hf_dataset_card_generation(self) -> None:
        import sys
        scripts_dir = str(REPO_ROOT / "scripts")
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        from publish_assets import _build_hf_dataset_card

        card = _build_hf_dataset_card(
            "AI-Purple-maple/purplemaple-anime-game-bgm",
            self.lock["tracks"],
            self.lock["packs"],
        )
        self.assertTrue(card.startswith("---\nlicense: cc-by-4.0"))
        self.assertIn("pretty_name: Purple Maple Anime Game BGM (Seamless Loop Dataset)", card)
        for pk in self.lock["packs"]:
            pid = pk["pack_id"]
            self.assertIn(f"`{pid}`", card)
            self.assertIn(f"https://bgm.ai-purplemaple.com/packs/{pid}/?utm_source=huggingface&utm_medium=dataset_card", card)
        self.assertIn('load_dataset("AI-Purple-maple/purplemaple-anime-game-bgm"', card)
        for sp_id in ("4G6iUvgAX41XT8hVeOAN2z", "27M5OLKLaaelSPM72QZyxB", "5Yxl5AAfwgKmiKobigXtWb", "5zOSRlYTgjr7HFk2GWerNM"):
            self.assertIn(sp_id, card)
        for yt_id in ("PLOmJnr4Dmyas", "PLfvISAmY3Hk0", "PLaW3552fZviU", "PLJyMNgRtXdTY"):
            self.assertIn(yt_id, card)
        self.assertIn("https://www.facebook.com/tbpfs2/", card)
        self.assertIn("https://www.facebook.com/AilyAIAI/", card)
        self.assertNotIn("PLhxda" + "TcUMi3ncxq_-VGk1pKJytTD4F1Lv", card)

    def test_player_js_ga4_engagement_telemetry_hooks(self) -> None:
        js = (REPO_ROOT / "dist" / "static" / "js" / "player.js").read_text(encoding="utf-8")
        self.assertIn('transport_type: "beacon"', js)
        self.assertIn('target.closest("[data-dl-type]")', js)
        self.assertIn('"bgm_play_10s"', js)
        self.assertIn('"bgm_filter_select"', js)
        self.assertIn('"bgm_search_used"', js)

    def test_pages_dev_redirect_middleware(self) -> None:
        mw_path = REPO_ROOT / "functions" / "_middleware.js"
        self.assertTrue(mw_path.is_file(), "Missing functions/_middleware.js for *.pages.dev 301 redirect")
        mw = mw_path.read_text(encoding="utf-8")
        self.assertIn(".pages.dev", mw)
        self.assertIn("bgm.ai-purplemaple.com", mw)
        self.assertIn("301", mw)


if __name__ == "__main__":
    unittest.main()
