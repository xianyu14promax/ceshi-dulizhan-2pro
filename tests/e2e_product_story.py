r"""商品详情长图区（.story）浏览器端到端验收（Playwright + Edge，独立测试库 + 独立端口）。

覆盖：
- 29 个商品详情页（zh）逐个打开：HTTP 200、#detailStory 存在、区内外所有图片加载成功（naturalWidth>0）、
  滚动后 .pf-reveal 全部 is-in、页面无横向溢出、无 console / pageerror，逐页整页截图。
- 图库与长图区联动：缩略图点击切换主图、长图区图片点击打开 lightbox、ESC / 点击关闭。
- FAQ 折叠项可展开。
- 英文页（?lang=en）抽样：长图区可见文本无汉字、无横向溢出、长图区截图。
- 手机宽度 390×844 抽样：无横向溢出、长图区截图。
- 版式回归：英文页按钮/标签/标题不换行错位：检查 .story 内主要标题在 en 下不超出容器。
- 其余页面（首页 / 列表 / 配件列表 / 购物车 / 支持 / 登录）回归：200、无横向溢出、无 console 报错。

Run: .\.venv\Scripts\python.exe tests\e2e_product_story.py
可选环境变量 PF_SHOT_DIR：截图输出目录（默认 期末材料\测试脚本\商品详情页截图）。
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
PORT = 5078
BASE = f"http://127.0.0.1:{PORT}"
DEFAULT_SHOTS = ROOT.parent / "测试脚本" / "商品详情页截图"
SHOT_DIR = Path(os.environ.get("PF_SHOT_DIR") or DEFAULT_SHOTS)
CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def wait_health(timeout: float = 30.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(BASE + "/api/health", timeout=2) as r:
                if r.status == 200:
                    return
        except Exception:
            time.sleep(0.3)
    raise RuntimeError("Flask server did not become healthy")


def visible_text(page) -> str:
    """页面可见文本（按真实渲染：display:none 不计入）。语言下拉里的「简体中文」选项不算页面文案，临时隐藏后再取。"""
    return page.evaluate("""() => {
        const sel = document.getElementById('langSelect');
        const prev = sel ? sel.style.display : null;
        if (sel) sel.style.display = 'none';
        const txt = document.body.innerText || '';
        if (sel) sel.style.display = prev || '';
        return txt;
    }""")


def main() -> int:
    tmp = tempfile.TemporaryDirectory()
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from tests.pg_support import reset_database, test_database_url

    db_url = test_database_url()
    reset_database(db_url)
    env = os.environ.copy()
    env.update({
        "PORT": str(PORT),
        "DATABASE_URL": db_url,
        "HTTP_PROXY": "",
        "HTTPS_PROXY": "",
        "NO_PROXY": "127.0.0.1,localhost",
    })
    env.pop("PURRFEEDER_DATABASE_URL", None)
    env.pop("PURRFEEDER_DATABASE", None)
    log_path = os.path.join(tmp.name, "server.log")
    log = open(log_path, "w", encoding="utf-8")
    server = subprocess.Popen(
        [sys.executable, "app.py"], cwd=str(ROOT), env=env, stdout=log, stderr=subprocess.STDOUT
    )
    page_errors: list[str] = []
    console_errors: list[str] = []
    report: dict = {"zh": [], "en": [], "mobile": [], "regression": [], "issues": []}

    def watch(pg):
        pg.on("console", lambda m: console_errors.append(f"{pg.url}: {m.text}")
              if m.type == "error" and "Failed to load resource" not in m.text else None)
        pg.on("pageerror", lambda exc: page_errors.append(f"{pg.url}: {exc}"))

    def dismiss_cookie(pg, state: dict):
        """每个浏览器上下文第一次点击「仅必要」关掉 Cookie 横幅；之后同上下文不再出现。"""
        btn = pg.locator('button[data-cookie="essential"]')
        if not state.get("done"):
            for _ in range(12):
                if btn.count():
                    try:
                        btn.first.click(timeout=2000)
                    except Exception:
                        pass
                    state["done"] = True
                    # 等「已保存：仅必要 Cookie」提示消失，避免混进截图
                    try:
                        pg.wait_for_function(
                            "() => { const t = document.getElementById('toast'); return !t || !t.classList.contains('show'); }",
                            timeout=4000,
                        )
                    except Exception:
                        pass
                    pg.wait_for_timeout(200)
                    return
                pg.wait_for_timeout(100)
            return
        if btn.count():
            try:
                btn.first.click(timeout=1500)
            except Exception:
                pass
            pg.wait_for_timeout(200)

    def scroll_all(pg):
        """用真实滚轮逐步滚到底，触发 IntersectionObserver 的 .pf-reveal 与懒加载图片。"""
        height = pg.evaluate("() => document.documentElement.scrollHeight")
        y = 0
        while y < height + 400:
            pg.mouse.wheel(0, 400)
            y += 400
            pg.wait_for_timeout(110)
            if y % 2000 == 0:
                height = pg.evaluate("() => document.documentElement.scrollHeight")
        pg.wait_for_timeout(350)
        try:
            pg.wait_for_function(
                """() => {
                    const story = document.querySelector('#detailStory');
                    if (!story) return false;
                    const hidden = story.querySelectorAll('.pf-reveal:not(.is-in)').length;
                    const pending = Array.from(story.querySelectorAll('img')).filter(i => !(i.complete && i.naturalWidth > 0)).length;
                    return hidden === 0 && pending === 0;
                }""",
                timeout=5000,
            )
        except Exception:
            pass
        pg.evaluate("() => window.scrollTo(0, 0)")
        pg.wait_for_timeout(250)

    def audit_story(pg, label: str) -> dict:
        info = pg.evaluate("""() => {
            const story = document.querySelector('#detailStory');
            if (!story) return {ok: false};
            const imgs = Array.from(story.querySelectorAll('img'));
            const broken = imgs.filter(i => !(i.complete && i.naturalWidth > 0))
                               .map(i => i.getAttribute('src'));
            const hidden = Array.from(story.querySelectorAll('.pf-reveal:not(.is-in)')).length;
            const overflow = document.documentElement.scrollWidth - window.innerWidth;
            const rect = story.getBoundingClientRect();
            const clipped = Array.from(story.querySelectorAll('h2,h3,h4,p,span'))
                .filter(el => {
                    const cs = getComputedStyle(el);
                    return cs.overflow === 'hidden' && el.scrollWidth > el.clientWidth + 2;
                })
                .slice(0, 5).map(el => (el.className || el.tagName) + ': ' + el.textContent.trim().slice(0, 30));
            return {
                ok: true, imgCount: imgs.length, broken, hidden, overflow,
                clipped,
                storyHeight: Math.round(rect.height),
                heroH: Math.round((story.querySelector('.story-tagline') || {getBoundingClientRect(){return {height:0}}}).getBoundingClientRect().height),
                showcase: story.querySelectorAll('.story-feature').length,
                faq: story.querySelectorAll('.story-faq-item').length,
            };
        }""")
        if not info.get("ok"):
            report["issues"].append(f"{label}: #detailStory 缺失")
            return info
        if info["imgCount"] < 3:
            report["issues"].append(f"{label}: story 图数量异常 {info['imgCount']}")
        if info["broken"]:
            report["issues"].append(f"{label}: 裂图 {info['broken']}")
        if info["hidden"]:
            report["issues"].append(f"{label}: 滚动后仍有 {info['hidden']} 个 pf-reveal 未显示")
        if info["overflow"] > 1:
            report["issues"].append(f"{label}: 横向溢出 {info['overflow']}px")
        if info["clipped"]:
            report["issues"].append(f"{label}: 文本被裁切 {info['clipped']}")
        return info

    try:
        wait_health()
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=EDGE, headless=True, args=["--no-sandbox"])

            # ---------------- 中文 29 页 ----------------
            ctx = browser.new_context(viewport={"width": 1440, "height": 900})
            page = ctx.new_page()
            cstate = {"done": False}
            watch(page)
            for pid in range(1, 30):
                resp = page.goto(f"{BASE}/products/{pid}", wait_until="load")
                assert resp is not None and resp.status == 200, f"/products/{pid} -> {resp.status if resp else None}"
                dismiss_cookie(page, cstate)
                page.wait_for_selector("#detailStory", timeout=5000)
                scroll_all(page)
                info = audit_story(page, f"zh p{pid:02d}")
                text = page.locator("#detailStory").inner_text()
                if "场景" not in text or "细节" not in text:
                    report["issues"].append(f"zh p{pid:02d}: 长图区缺少 场景/细节 两个图文模块")
                if pid > 1 and ("detail-cutaway" in page.locator("#detailStory").inner_html()):
                    report["issues"].append(f"zh p{pid:02d}: 长图区出现旧占位图")
                info["pid"] = pid
                report["zh"].append(info)
                page.screenshot(path=str(SHOT_DIR / f"zh_{pid:02d}_full.jpg"), full_page=True,
                                type="jpeg", quality=78)
                page.locator("#detailStory").screenshot(path=str(SHOT_DIR / f"zh_{pid:02d}_story.jpg"),
                                                         type="jpeg", quality=80)
                print(f"zh p{pid:02d} ok imgs={info.get('imgCount')} h={info.get('storyHeight')} "
                      f"showcase={info.get('showcase')} faq={info.get('faq')}")

            # ---------------- 交互：缩略图 / lightbox / FAQ（商品 2） ----------------
            page.goto(f"{BASE}/products/2", wait_until="load")
            dismiss_cookie(page, cstate)
            page.wait_for_selector("#detailStory")
            thumbs = page.locator(".thumb")
            if thumbs.count() >= 3:
                thumbs.nth(1).click()
                page.wait_for_timeout(350)
                main_src = page.evaluate("() => document.getElementById('heroImg').src || ''")
                if "p02-scene" not in main_src:
                    report["issues"].append(f"缩略图 2 未切到场景图，主图 src={main_src}")
                thumbs.nth(2).click()
                page.wait_for_timeout(350)
                main_src = page.evaluate("() => document.getElementById('heroImg').src || ''")
                if "p02-detail" not in main_src:
                    report["issues"].append(f"缩略图 3 未切到细节图，主图 src={main_src}")
            else:
                report["issues"].append(f"商品 2 缩略图数量异常 {thumbs.count()}")
            # 滚动触发 reveal 后点击一张长图
            scroll_all(page)
            feature_img = page.locator("#detailStory .story-feature-media img").first
            feature_img.scroll_into_view_if_needed()
            page.wait_for_timeout(300)
            feature_img.click()
            page.wait_for_timeout(300)
            lb = page.locator("#storyLightbox")
            if lb.count() == 0 or "open" not in (lb.get_attribute("class") or ""):
                report["issues"].append("点击长图区图片未打开 lightbox")
            else:
                lb_src = page.evaluate("() => (document.querySelector('.story-lightbox-img') || {}).src || ''")
                if "images/story/" not in lb_src:
                    report["issues"].append(f"lightbox 图片 src 异常 {lb_src}")
                page.screenshot(path=str(SHOT_DIR / "lightbox_open.jpg"), type="jpeg", quality=80)
                page.keyboard.press("Escape")
                page.wait_for_timeout(300)
                if "open" in (lb.get_attribute("class") or ""):
                    report["issues"].append("ESC 未关闭 lightbox")
                # 再次打开并点击关闭
                feature_img.click()
                page.wait_for_timeout(250)
                page.locator(".story-lightbox-close").click()
                page.wait_for_timeout(250)
                if "open" in (lb.get_attribute("class") or ""):
                    report["issues"].append("点击关闭按钮未关闭 lightbox")
            # FAQ 展开
            faq = page.locator("#detailStory .story-faq-item").first
            faq.scroll_into_view_if_needed()
            if not faq.get_attribute("open") is not None:
                faq.locator("summary").click()
                page.wait_for_timeout(250)
            if faq.evaluate("el => !el.open"):
                report["issues"].append("FAQ 折叠项点击未展开")
            faq.scroll_into_view_if_needed()
            page.wait_for_timeout(200)
            page.locator("#detailStory .story-faq").screenshot(path=str(SHOT_DIR / "faq_open.jpg"),
                                                               type="jpeg", quality=80)
            print("interaction checks done")

            # ---------------- 英文页抽样 ----------------
            for pid in (1, 2, 10, 16, 18, 24, 29):
                resp = page.goto(f"{BASE}/products/{pid}?lang=en", wait_until="load")
                assert resp is not None and resp.status == 200
                dismiss_cookie(page, cstate)
                page.wait_for_selector("#detailStory", timeout=5000)
                scroll_all(page)
                info = audit_story(page, f"en p{pid:02d}")
                text = visible_text(page)
                hits = CJK_RE.findall(text)
                if hits:
                    report["issues"].append(f"en p{pid:02d}: 页面可见文本残留汉字 {''.join(hits[:12])}")
                info["pid"] = pid
                info["cjk"] = len(hits)
                report["en"].append(info)
                page.screenshot(path=str(SHOT_DIR / f"en_{pid:02d}_full.jpg"), full_page=True,
                                type="jpeg", quality=78)
                page.locator("#detailStory").screenshot(path=str(SHOT_DIR / f"en_{pid:02d}_story.jpg"),
                                                         type="jpeg", quality=80)
                print(f"en p{pid:02d} ok cjk={len(hits)} imgs={info.get('imgCount')} hidden={info.get('hidden')}")
            ctx.close()

            # ---------------- 手机宽度 ----------------
            mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1,
                                       is_mobile=True, has_touch=True)
            mpage = mctx.new_page()
            mstate = {"done": False}
            watch(mpage)
            for pid in (1, 2, 16, 18, 24, 29):
                resp = mpage.goto(f"{BASE}/products/{pid}", wait_until="load")
                assert resp is not None and resp.status == 200
                dismiss_cookie(mpage, mstate)
                mpage.wait_for_selector("#detailStory", timeout=5000)
                scroll_all(mpage)
                info = audit_story(mpage, f"mobile p{pid:02d}")
                info["pid"] = pid
                report["mobile"].append(info)
                mpage.locator("#detailStory").screenshot(path=str(SHOT_DIR / f"mobile_{pid:02d}_story.jpg"),
                                                          type="jpeg", quality=80)
                print(f"mobile p{pid:02d} ok overflow={info.get('overflow')} hidden={info.get('hidden')}")
            mctx.close()

            # ---------------- 其它页面回归 ----------------
            rctx = browser.new_context(viewport={"width": 1440, "height": 900})
            rpage = rctx.new_page()
            rstate = {"done": False}
            watch(rpage)
            for path in ("/", "/products", "/products?cat=parts", "/products?cat=consumables",
                         "/cart", "/support", "/account", "/login"):
                resp = rpage.goto(BASE + path, wait_until="load")
                dismiss_cookie(rpage, rstate)
                rpage.wait_for_timeout(700)
                overflow = rpage.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
                status = resp.status if resp else None
                broken = rpage.evaluate("""() => Array.from(document.images).filter(i => !(i.complete && i.naturalWidth > 0)).map(i => i.getAttribute('src'))""")
                report["regression"].append({"path": path, "status": status, "overflow": overflow, "broken": broken})
                if status != 200:
                    report["issues"].append(f"回归 {path}: HTTP {status}")
                if overflow > 1:
                    report["issues"].append(f"回归 {path}: 横向溢出 {overflow}px")
                if broken:
                    report["issues"].append(f"回归 {path}: 裂图 {broken[:3]}")
                print(f"regression {path} -> {status} overflow={overflow} broken={len(broken)}")
            # 首页/列表整页截图各一张
            for path, name in (("/", "reg_home.jpg"), ("/products", "reg_products.jpg")):
                rpage.goto(BASE + path, wait_until="load")
                dismiss_cookie(rpage, rstate)
                scroll_all(rpage)
                rpage.screenshot(path=str(SHOT_DIR / name), full_page=True, type="jpeg", quality=76)
            rctx.close()
            browser.close()

        report["console_errors"] = console_errors[-20:]
        report["page_errors"] = page_errors[-20:]
        if console_errors:
            report["issues"].append(f"console errors {len(console_errors)} 条: {console_errors[:3]}")
        if page_errors:
            report["issues"].append(f"page errors {len(page_errors)} 条: {page_errors[:3]}")
        (SHOT_DIR / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print("SHOTS:", SHOT_DIR)
        print("ISSUES:", len(report["issues"]))
        for it in report["issues"]:
            print("  -", it)
        return 1 if report["issues"] else 0
    except Exception:
        print("PAGE ERRORS:", page_errors[-10:])
        print("CONSOLE ERRORS:", console_errors[-10:])
        raise
    finally:
        server.terminate()
        try:
            server.wait(timeout=8)
        except Exception:
            server.kill()
        log.close()
        try:
            reset_database(db_url)
        except Exception as exc:
            print("post-run reset_database failed:", exc)


if __name__ == "__main__":
    raise SystemExit(main())