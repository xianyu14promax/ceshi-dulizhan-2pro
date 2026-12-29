"""前台英文模式 0 汉字验收：8 个路由页面，解析 HTML 可见文本并过滤脚本/样式/标题/语言下拉。"""
from __future__ import annotations

import re
import unittest
from html.parser import HTMLParser

from purrfeeder import create_app
from tests.pg_support import reset_database, test_database_url

CJK_RE = re.compile(r"[\u4e00-\u9fff]")
ADDR = {
    "fName": "TestBuyer", "fPhone": "+1 555 010 2233", "fEmail": "testbuyer@example.com",
    "fCountry": "美国", "fState": "CA", "fCity": "San Jose", "fZip": "95112",
    "fAddr": "123 Cat Street",
}


class _VisibleTextParser(HTMLParser):
    """收集可见文本，忽略 script/style/title 以及 id="langSelect" 的整个子树。"""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_stack: list[str] = []
        self._skip_depth = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        tag = tag.lower()
        if self._skip_depth:
            self._skip_depth += 1
            if tag not in ("br", "img", "input", "meta", "link", "hr"):
                self._skip_stack.append(tag)
            else:
                self._skip_depth -= 1
            return
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if tag in ("script", "style", "title") or (tag == "select" and attr_map.get("id") == "langSelect"):
            self._skip_depth = 1
            self._skip_stack = [tag]

    def handle_startendtag(self, tag: str, attrs) -> None:
        if self._skip_depth:
            return
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if tag.lower() in ("select",) and attr_map.get("id") == "langSelect":
            return

    def handle_endtag(self, tag: str) -> None:
        if self._skip_depth:
            self._skip_depth -= 1
            if self._skip_stack:
                self._skip_stack.pop()
            if self._skip_depth <= 0:
                self._skip_depth = 0
                self._skip_stack = []

    def handle_data(self, data: str) -> None:
        if not self._skip_depth:
            self.parts.append(data)


def chinese_residue(html: str) -> list[str]:
    parser = _VisibleTextParser()
    parser.feed(html)
    text = "".join(parser.parts)
    hits = [m.group(0) for m in CJK_RE.finditer(text)]
    if not hits:
        return []
    snippets: list[str] = []
    for m in CJK_RE.finditer(text):
        start = max(0, m.start() - 18)
        end = min(len(text), m.end() + 18)
        snippet = re.sub(r"\s+", " ", text[start:end]).strip()
        if snippet not in snippets:
            snippets.append(snippet)
        if len(snippets) >= 12:
            break
    return snippets


class FrontI18nTestCase(unittest.TestCase):
    def setUp(self) -> None:
        db_url = test_database_url()
        reset_database(db_url)
        self.app = create_app({
            "TESTING": True,
            "DATABASE_URL": db_url,
            "SECRET_KEY": "i18n-secret",
        })
        self.client = self.app.test_client()

    def _assert_en_clean(self, url: str, *, client=None) -> None:
        c = client or self.client
        resp = c.get(url)
        self.assertEqual(resp.status_code, 200, url)
        html = resp.get_data(as_text=True)
        residue = chinese_residue(html)
        self.assertEqual(residue, [], f"{url} 残留中文: {residue}")

    def test_english_pages_have_zero_chinese(self) -> None:
        # 注册并登录一个纯 ASCII 昵称买家
        code_resp = self.client.post("/api/auth/send-code", json={
            "email": "testbuyer@example.com", "purpose": "register",
        })
        self.assertEqual(code_resp.status_code, 200, code_resp.get_data(as_text=True))
        code = code_resp.get_json()["devCode"]
        reg = self.client.post("/api/auth/register", json={
            "name": "TestBuyer", "email": "testbuyer@example.com", "password": "buyer123", "code": code,
        })
        self.assertEqual(reg.status_code, 201, reg.get_data(as_text=True))

        # 已登录访问 /login?lang=en 应 302
        self.assertEqual(self.client.get("/login?lang=en").status_code, 302)

        # 空购物车状态
        self._assert_en_clean("/?lang=en")
        self._assert_en_clean("/products?lang=en")
        self._assert_en_clean("/products/1?lang=en")
        self._assert_en_clean("/products/16?lang=en")
        self._assert_en_clean("/cart?lang=en")
        self._assert_en_clean("/account?lang=en")
        self._assert_en_clean("/policy?lang=en")

        # 加购后非空购物车，并创建一笔待付 PayPal 订单
        add = self.client.post("/api/cart/items", json={"product_id": 2, "variant": "", "qty": 1})
        self.assertEqual(add.status_code, 200, add.get_data(as_text=True))
        self._assert_en_clean("/cart?lang=en")
        order_resp = self.client.post("/api/orders", json={**ADDR, "payment_method": "paypal"})
        self.assertEqual(order_resp.status_code, 201, order_resp.get_data(as_text=True))
        order_no = order_resp.get_json()["orderNo"]

        self._assert_en_clean(f"/cashier?order_no={order_no}&lang=en")
        self._assert_en_clean("/account?lang=en")

        # 支付该单并提交一笔纯 ASCII 原因的售后，确认已支付订单 + 待审核售后状态也不含中文
        pre = self.client.post("/api/pay/prepay", json={"orderNo": order_no, "channel": "paypal"}).get_json()
        pay = self.client.post("/api/pay/notify", json={
            "prepay_id": pre["prepayId"], "order_no": pre["orderNo"], "amount": pre["amount"],
            "channel": pre["channel"], "timestamp": pre["timestamp"], "sign": pre["sign"],
            "trade_no": pre["tradeNo"],
        })
        self.assertEqual(pay.status_code, 200, pay.get_data(as_text=True))
        ret = self.client.post("/api/returns", json={
            "order_no": order_no, "type": "退货", "reason": "Need a return please",
        })
        self.assertEqual(ret.status_code, 201, ret.get_data(as_text=True))
        self._assert_en_clean("/account?lang=en")

        # 未登录新 client 访问 /login?lang=en
        anon = self.app.test_client()
        self._assert_en_clean("/login?lang=en", client=anon)

        # 中文模式仍包含中文
        zh_home = self.client.get("/?lang=zh").get_data(as_text=True)
        zh_policy = self.client.get("/policy?lang=zh").get_data(as_text=True)
        self.assertIsNotNone(CJK_RE.search(zh_home))
        self.assertIsNotNone(CJK_RE.search(zh_policy))


if __name__ == "__main__":
    unittest.main(verbosity=2)