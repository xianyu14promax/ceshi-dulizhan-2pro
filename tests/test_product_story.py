"""商品详情长图区（product_story）数据完整性与 29 个详情页渲染验收。"""
from __future__ import annotations

import os
import re
import unittest

from purrfeeder import create_app
from purrfeeder.product_story import (
    STORY,
    STORY_ICONS,
    STORY_IMAGES,
    gallery_for,
    get_product_story,
    hero_image,
)
from tests.pg_support import reset_database, test_database_url
from tests.test_front_i18n import chinese_residue, CJK_RE

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC = os.path.join(ROOT, "static")


class ProductStoryDataTestCase(unittest.TestCase):
    def test_all_29_products_have_complete_bilingual_story(self) -> None:
        self.assertEqual(sorted(STORY.keys()), list(range(1, 30)))
        for pid, item in STORY.items():
            for lang in ("zh", "en"):
                d = item.get(lang)
                self.assertIsInstance(d, dict, f"{pid}/{lang} missing")
                for key in ("eyebrow", "tagline", "summary", "stats", "highlights",
                            "showcase", "specs", "box", "faq", "scene_tags", "alts"):
                    self.assertTrue(d.get(key), f"{pid}/{lang} empty {key}")
                self.assertEqual(len(d["stats"]), 3, f"{pid}/{lang} stats")
                self.assertEqual(len(d["highlights"]), 4, f"{pid}/{lang} highlights")
                self.assertEqual(len(d["showcase"]), 2, f"{pid}/{lang} showcase")
                self.assertTrue(6 <= len(d["specs"]) <= 8, f"{pid}/{lang} specs")
                self.assertEqual(len(d["faq"]), 3, f"{pid}/{lang} faq")
                for h in d["highlights"]:
                    self.assertIn(h["icon"], STORY_ICONS, f"{pid}/{lang} icon {h['icon']}")
                    self.assertTrue(h["title"] and h["desc"])
                for sc in d["showcase"]:
                    self.assertTrue(sc["tag"] and sc["title"] and sc["desc"])
                    self.assertEqual(len(sc["bullets"]), 3, f"{pid}/{lang} bullets")
                    self.assertTrue(sc["img"].startswith(f"images/story/p{pid:02d}-"), sc["img"])
                    self.assertTrue(os.path.exists(os.path.join(STATIC, sc["img"])), sc["img"])
                self.assertEqual(set(d["alts"].keys()), {"scene", "detail"})

    def test_english_copy_has_no_chinese_characters(self) -> None:
        for pid, item in STORY.items():
            blob = str(item["en"])
            hits = CJK_RE.findall(blob)
            self.assertEqual(hits, [], f"{pid} en has CJK: {hits[:8]}")

    def test_story_images_exist_for_every_product(self) -> None:
        self.assertEqual(len(STORY_IMAGES), 29)
        for pid in range(1, 30):
            self.assertEqual(hero_image(pid), f"images/story/p{pid:02d}-scene.jpg")
            for kind in ("scene", "detail"):
                path = os.path.join(STATIC, "images", "story", f"p{pid:02d}-{kind}.jpg")
                self.assertTrue(os.path.exists(path), path)
                self.assertGreater(os.path.getsize(path), 30_000, path)
        self.assertEqual(len(gallery_for(2, "zh")), 2)
        self.assertIn("静音", gallery_for(2, "zh")[0]["alt"])
        self.assertNotRegex(gallery_for(2, "en")[0]["alt"], CJK_RE)

    def test_get_product_story_copy_is_independent(self) -> None:
        a = get_product_story(1, "zh")
        a["tagline"] = "changed"
        self.assertNotEqual(STORY[1]["zh"]["tagline"], "changed")
        self.assertEqual(a["hero_img"], "images/story/p01-scene.jpg")
        self.assertFalse(a["is_fallback"])

    def test_customized_product_falls_back_to_db_copy(self) -> None:
        from purrfeeder.seed_data import build_products

        seed_p2 = next(p for p in build_products() if p["id"] == 2)
        self.assertFalse(get_product_story(2, "en", seed_p2)["is_fallback"])
        edited = dict(seed_p2, name="静音款（英文同步验证）", description="后台新描述 EN-SYNC",
                      name_en="静音款（英文同步验证）", description_en="后台新描述 EN-SYNC",
                      display_name="静音款（英文同步验证）", display_description="后台新描述 EN-SYNC")
        st = get_product_story(2, "en", edited)
        self.assertTrue(st["is_fallback"])
        self.assertEqual(st["tagline"], "静音款（英文同步验证）")
        self.assertNotIn("Low-noise motor", str(st))

    def test_fallback_story_for_unknown_product(self) -> None:
        fb_en = get_product_story(9999, "en", {
            "id": 9999, "display_name": "New Item", "description": "中文描述",
        })
        self.assertTrue(fb_en["is_fallback"])
        self.assertIsNone(fb_en.get("hero_img"))
        self.assertEqual(fb_en["showcase"], [])
        self.assertNotRegex(str(fb_en), CJK_RE)
        fb_zh = get_product_story(9999, "zh", {"id": 9999, "display_name": "新商品", "description": "中文描述"})
        self.assertTrue(fb_zh["is_fallback"])
        self.assertEqual(fb_zh["tagline"], "新商品")


class ProductStoryPageTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        db_url = test_database_url()
        reset_database(db_url)
        cls.app = create_app({"TESTING": True, "DATABASE_URL": db_url, "SECRET_KEY": "story-secret"})
        cls.client = cls.app.test_client()

    def test_all_29_pages_render_story_and_stock_row(self) -> None:
        for pid in range(1, 30):
            resp = self.client.get(f"/products/{pid}")
            self.assertEqual(resp.status_code, 200, pid)
            html = resp.get_data(as_text=True)
            self.assertIn('id="detailStory"', html, pid)
            story_html = html.split('id="detailStory"')[1].split("</section>")[0]
            self.assertIn("images/story/", story_html, pid)
            self.assertNotIn("detail-cutaway.png", story_html, pid)
            self.assertNotIn("detail-demo.png", story_html, pid)
            # 封面图 + 2 个图文模块 = 至少 3 张 story 图
            self.assertGreaterEqual(story_html.count("<img"), 3, pid)
            self.assertIn("库存", html, pid)
            # 商品 1 保留三张演示图 + 视频入口共 4 个；其余每款 3 张缩略图（主图 + 场景 + 细节）
            self.assertEqual(html.count('class="thumb '), 4 if pid == 1 else 3, pid)

    def test_gallery_uses_story_images_not_placeholders(self) -> None:
        html2 = self.client.get("/products/2").get_data(as_text=True)
        self.assertIn("images/story/p02-scene.jpg", html2)
        self.assertIn("images/story/p02-detail.jpg", html2)
        self.assertNotIn("images/detail-cutaway.png", html2.split('class="thumbs"')[1].split("</div>")[0])
        html1 = self.client.get("/products/1").get_data(as_text=True)
        # 旗舰款保留原有 3 张演示图（第三张为视频入口）
        self.assertIn("detail-hero.png", html1)
        self.assertIn('class="thumb thumb-video"', html1)

    def test_english_pages_have_zero_chinese(self) -> None:
        for pid in (1, 2, 10, 16, 17, 24, 29):
            resp = self.client.get(f"/products/{pid}?lang=en")
            self.assertEqual(resp.status_code, 200, pid)
            residue = chinese_residue(resp.get_data(as_text=True))
            self.assertEqual(residue, [], f"/products/{pid}?lang=en 残留中文: {residue}")

    def test_story_counts_in_database(self) -> None:
        with self.app.app_context():
            from purrfeeder.db import get_db

            conn = get_db()
            total = conn.execute("SELECT COUNT(*) AS n FROM product_images").fetchone()["n"]
            self.assertEqual(total, 87)
            bad = conn.execute(
                """SELECT COUNT(*) AS n FROM product_images
                   WHERE product_id <> 1 AND url IN ('images/detail-cutaway.png', 'images/detail-demo.png')"""
            ).fetchone()["n"]
            self.assertEqual(bad, 0)
            rows = conn.execute(
                "SELECT url FROM product_images WHERE product_id = 2 ORDER BY sort_order"
            ).fetchall()
            self.assertEqual([r["url"] for r in rows], [
                "images/product_1_silent.jpg",
                "images/story/p02-scene.jpg",
                "images/story/p02-detail.jpg",
            ])


if __name__ == "__main__":
    unittest.main(verbosity=2)