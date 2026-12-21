"""食安慧眼回归测试（标准库 unittest，也可直接 pytest 运行）。

运行：
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

_TMP = Path(tempfile.mkdtemp(prefix="shian_test_"))
os.environ["SHIAN_NO_MODEL"] = "1"
os.environ["SECRET_KEY"] = "unit-test-secret-key"
os.environ["SHIAN_ADMIN_PASSWORD"] = "unit-test-admin-pw"
os.environ["SHIAN_STATS_CACHE_TTL"] = "30"
os.environ["DATABASE_URL"] = f"sqlite:///{(_TMP / 'test.db').as_posix()}"

from PIL import Image  # noqa: E402

import app as m  # noqa: E402
import decision  # noqa: E402


def _img_bytes(fmt: str = "JPEG", size=(32, 32), color=(200, 120, 40)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, fmt)
    return buf.getvalue()


class DecisionTests(unittest.TestCase):
    def test_gate_boundary(self):
        classes = ["apple_fresh", "apple_rotten"]
        below = decision.decide(classes, [0.61, 0.39], gate=0.40)
        self.assertEqual(below["state"], "fresh")
        self.assertEqual(below["label"], "apple_fresh")
        self.assertAlmostEqual(below["confidence"], 0.61, places=6)

        at = decision.decide(classes, [0.60, 0.40], gate=0.40)
        self.assertEqual(at["state"], "rotten")
        self.assertEqual(at["label"], "apple_rotten")
        self.assertAlmostEqual(at["confidence"], 0.40, places=6)

    def test_group_probability_over_argmax(self):
        # 单类 argmax 是「香蕉·新鲜」，但变质组概率 0.55 >= 0.40，应判变质
        classes = ["apple_fresh", "apple_rotten", "banana_fresh", "banana_rotten"]
        res = decision.decide(classes, [0.05, 0.30, 0.40, 0.25], gate=0.40)
        self.assertEqual(res["state"], "rotten")
        self.assertEqual(res["label"], "apple_rotten")
        self.assertEqual(res["food"], "apple")
        self.assertEqual(len(res["probs"]), 4)
        self.assertEqual(len(res["all_probs"]), 4)


class AppTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        m.app.config.update(TESTING=True)
        cls.app = m.app
        with m.app.app_context():
            cls.admin = m.User.query.filter_by(username=m.ADMIN_USER).first()
            cls.admin_id = cls.admin.id

    def setUp(self):
        with self.app.app_context():
            m.db.session.query(m.Record).delete()
            m.db.session.query(m.Batch).delete()
            m.db.session.commit()
        m._invalidate_stats_cache()
        with m._INFER_RATE_LOCK:
            m._INFER_RATE_TIMES.clear()
        self.client = self.app.test_client()
        self._login()

    def _login(self):
        with self.client.session_transaction() as sess:
            sess["uid"] = self.admin_id
            sess["username"] = m.ADMIN_USER
            sess["role"] = "管理员"
            sess["_csrf"] = "test-csrf-token"
        self.csrf = {"X-CSRF-Token": "test-csrf-token"}

    def _json_block(self, html: str, block_id: str):
        """从页面 HTML 中取出 <script type="application/json" id="..."> 数据块并解析。"""
        match = re.search(r'<script type="application/json" id="%s">(.*?)</script>' % block_id, html, re.S)
        self.assertIsNotNone(match, f"missing JSON block {block_id}")
        return json.loads(match.group(1))

    def _make_batch(self, code="BT-TEST-01", supplier="测试供应商", food="apple", arrival=None):
        with self.app.app_context():
            b = m.Batch(code=code, supplier=supplier, food=food,
                        arrival_date=arrival or date(2026, 12, 1), quantity=0, note="")
            m.db.session.add(b)
            m.db.session.commit()
            return b.id

    def _make_record(self, batch_id, food="apple", label="apple_rotten", confidence=0.9,
                     status="不合格", created_at=None, operator="tester"):
        with self.app.app_context():
            r = m.Record(batch_id=batch_id, food=food, label=label, confidence=confidence,
                         status=status, operator=operator, image_path="uploads/x.jpg",
                         created_at=created_at or datetime(2026, 12, 10, 9, 0))
            m.db.session.add(r)
            m.db.session.commit()
            m._invalidate_stats_cache()  # 与线上写入路径一致：新记录入库后清空看板缓存
            return r.id


class CsrfTests(AppTestCase):
    def test_post_without_csrf_is_rejected(self):
        r = self.client.post("/logout", data={})
        self.assertEqual(r.status_code, 403)

    def test_api_post_without_csrf_returns_json_403(self):
        self.client.post("/logout", data={})  # 清掉会话也不影响：本用例只看无令牌被拒
        self._login()
        r = self.client.post("/api/try", data={}, headers={"X-CSRF-Token": "wrong-token"})
        self.assertEqual(r.status_code, 403)
        self.assertTrue(r.is_json)

    def test_post_with_csrf_passes(self):
        r = self.client.post("/logout", data={"_csrf": "test-csrf-token"})
        self.assertEqual(r.status_code, 302)

    def test_login_form_contains_csrf(self):
        fresh = self.app.test_client()  # 未登录的访客才能看到登录页
        r = fresh.get("/login")
        html = r.data.decode("utf-8")
        self.assertIn('name="csrf-token"', html)
        self.assertIn('name="_csrf"', html)


class UploadValidationTests(AppTestCase):
    def test_non_image_rejected_400(self):
        r = self.client.post("/api/try", data={"image": (io.BytesIO(b"not an image"), "a.jpg")},
                             headers=self.csrf, content_type="multipart/form-data")
        self.assertEqual(r.status_code, 400)
        self.assertIn("无法解析图片", r.get_json()["error"])

    def test_gif_rejected_by_helper(self):
        with self.assertRaises(ValueError) as ctx:
            m._load_upload_stream(io.BytesIO(_img_bytes("GIF")))
        self.assertIn("仅支持", str(ctx.exception))

    def test_valid_jpeg_passes_helper(self):
        img = m._load_upload_stream(io.BytesIO(_img_bytes("JPEG")))
        self.assertEqual(img.mode, "RGB")
        self.assertEqual(img.size, (32, 32))

    def test_valid_image_returns_503_without_model(self):
        old = m.ENGINE
        m.ENGINE = None
        try:
            r = self.client.post("/api/try", data={"image": (io.BytesIO(_img_bytes()), "a.jpg")},
                                 headers=self.csrf, content_type="multipart/form-data")
            self.assertEqual(r.status_code, 503)
            self.assertIn("模型未加载", r.get_json()["error"])
        finally:
            m.ENGINE = old

    def test_media_traversal_blocked(self):
        self.assertEqual(self.client.get("/media/../app.py").status_code, 404)
        self.assertEqual(self.client.get("/media/uploads/../../app.py").status_code, 404)

    def test_media_serves_upload_file(self):
        p = m.UPLOAD_DIR / "unit_test_ok.jpg"
        p.write_bytes(_img_bytes())
        try:
            r = self.client.get("/media/uploads/unit_test_ok.jpg")
            self.assertEqual(r.status_code, 200)
            r.close()  # Windows 下先释放文件句柄才能删除
        finally:
            p.unlink(missing_ok=True)


class RateLimitTests(AppTestCase):
    def test_infer_guard_blocks_after_limit(self):
        old = m.INFER_RATE_LIMIT
        m.INFER_RATE_LIMIT = 3
        try:
            with self.app.test_request_context("/api/try", method="POST"):
                self.assertIsNone(m._infer_guard(1))
                self.assertIsNone(m._infer_guard(1))
                self.assertIsNone(m._infer_guard(1))
                blocked = m._infer_guard(1)
                self.assertIsNotNone(blocked)
                self.assertEqual(blocked.status_code, 429)
        finally:
            m.INFER_RATE_LIMIT = old


class RecordsTests(AppTestCase):
    def test_filter_records_combined(self):
        bid = self._make_batch()
        r1 = self._make_record(bid, food="apple", status="不合格", created_at=datetime(2026, 12, 10, 9, 0))
        r2 = self._make_record(bid, food="apple", status="合格", created_at=datetime(2026, 12, 11, 9, 0))
        r3 = self._make_record(bid, food="apple", status="不合格", created_at=datetime(2026, 12, 20, 9, 0))
        r4 = self._make_record(bid, food="tomato", status="不合格", created_at=datetime(2026, 12, 10, 9, 0))
        with self.app.test_request_context("/records?food=apple&status=不合格&start=2026-12-01&end=2026-12-15"):
            rows = m.filter_records(m.Record.query).all()
            # r2 状态是合格、r3 日期超出范围、r4 食材不是苹果，都应被筛掉
            self.assertEqual({r.id for r in rows}, {r1})

    def test_records_pagination_and_export_filter(self):
        bid = self._make_batch()
        for i in range(16):
            self._make_record(bid, status="合格", created_at=datetime(2026, 12, 10, 9, 0) + timedelta(minutes=i))
        r = self.client.get("/records")
        self.assertEqual(r.status_code, 200)
        html = r.data.decode("utf-8")
        self.assertIn('id="recordsBody"', html)
        data1 = self._json_block(html, "recordsData")
        self.assertEqual(data1["page"], 1)
        self.assertEqual(data1["pages"], 2)
        self.assertEqual(len(data1["rows"]), 15)
        r2 = self.client.get("/records?page=2")
        self.assertEqual(r2.status_code, 200)
        data2 = self._json_block(r2.data.decode("utf-8"), "recordsData")
        self.assertEqual(data2["page"], 2)
        self.assertEqual(len(data2["rows"]), 1)
        csv_resp = self.client.get("/records.csv?status=合格")
        self.assertEqual(csv_resp.status_code, 200)
        self.assertEqual(csv_resp.data.decode("utf-8-sig").count("\n"), 17)

    def _json_block(self, html: str, block_id: str):
        m = re.search(r'<script type="application/json" id="%s">(.*?)</script>' % block_id, html, re.S)
        self.assertIsNotNone(m, f"missing JSON block {block_id}")
        return json.loads(m.group(1))

    def test_review_and_undo(self):
        bid = self._make_batch()
        rid = self._make_record(bid, label="apple_rotten", confidence=0.5, status="待复核")
        r = self.client.post(f"/records/{rid}/review",
                             data={"_csrf": "test-csrf-token", "reviewed_label": "apple_fresh"})
        self.assertEqual(r.status_code, 302)
        with self.app.app_context():
            rec = m.db.session.get(m.Record, rid)
            self.assertEqual(rec.status, "合格")
            self.assertEqual(rec.reviewed_label, "apple_fresh")
            self.assertEqual(rec.reviewer, m.ADMIN_USER)
        r = self.client.post(f"/records/{rid}/review",
                             data={"_csrf": "test-csrf-token", "action": "undo"})
        self.assertEqual(r.status_code, 302)
        with self.app.app_context():
            rec = m.db.session.get(m.Record, rid)
            self.assertIsNone(rec.reviewed_label)
            self.assertIsNone(rec.reviewer)
            self.assertEqual(rec.status, "待复核")  # 0.5 < 阈值 0.6，撤销后回到待复核

    def test_review_rejects_arbitrary_label(self):
        bid = self._make_batch()
        rid = self._make_record(bid, status="待复核", confidence=0.5)
        self.client.post(f"/records/{rid}/review",
                         data={"_csrf": "test-csrf-token", "reviewed_label": "hack_rotten"})
        with self.app.app_context():
            rec = m.db.session.get(m.Record, rid)
            self.assertIsNone(rec.reviewed_label)


class StatsTests(AppTestCase):
    def test_stats_cache_and_invalidation(self):
        bid = self._make_batch()
        self._make_record(bid, status="合格")
        d1 = self.client.get("/api/stats").get_json()
        self.assertEqual(d1["summary"]["total"], 1)
        self._make_record(bid, status="不合格")
        # 写入后缓存已清空，应立即看到 2 条
        d2 = self.client.get("/api/stats").get_json()
        self.assertEqual(d2["summary"]["total"], 2)
        self.assertEqual(d2["summary"]["不合格"], 1)


class PageTests(AppTestCase):
    def test_stats_and_model_load_echarts_but_others_do_not(self):
        self.assertNotIn(b"echarts.min.js", self.client.get("/records").data)
        self.assertIn(b"echarts.min.js", self.client.get("/stats").data)
        self.assertIn(b"echarts.min.js", self.client.get("/model").data)

    def test_security_headers(self):
        r = self.client.get("/records")
        self.assertEqual(r.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(r.headers.get("X-Frame-Options"), "SAMEORIGIN")
        self.assertIn("strict-origin-when-cross-origin", r.headers.get("Referrer-Policy", ""))

    def test_api_404_json(self):
        r = self.client.get("/api/does-not-exist")
        self.assertEqual(r.status_code, 404)
        self.assertTrue(r.is_json)

    def test_compression_gzip_html_and_static(self):
        import gzip as _gzip
        r = self.client.get("/records", headers={"Accept-Encoding": "gzip"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers.get("Content-Encoding"), "gzip")
        self.assertIn(b"<!doctype html>", _gzip.decompress(r.data))
        self.assertIn("Accept-Encoding", r.headers.get("Vary", ""))

        raw = (m.BASE / "static" / "style.css").read_bytes()
        rs = self.client.get("/static/style.css", headers={"Accept-Encoding": "gzip"})
        try:
            self.assertEqual(rs.status_code, 200)
            self.assertEqual(rs.headers.get("Content-Encoding"), "gzip")
            self.assertEqual(_gzip.decompress(rs.data), raw)
        finally:
            rs.close()

        plain = self.client.get("/records")
        self.assertIsNone(plain.headers.get("Content-Encoding"))

    def test_base_scripts_externalized(self):
        html = self.client.get("/records").data.decode("utf-8")
        self.assertIn("base.js?v=", html)
        self.assertIn("csrf.js?v=", html)
        self.assertIn("theme-init.js?v=", html)
        self.assertIn('name="export-url"', html)
        rb = self.client.get("/static/base.js")
        try:
            self.assertEqual(rb.status_code, 200)
        finally:
            rb.close()

    def test_batches_page(self):
        self._make_batch()
        r = self.client.get("/batches")
        self.assertEqual(r.status_code, 200)
        html = r.data.decode("utf-8")
        data = self._json_block(html, "batchesData")
        self.assertEqual(data["total"], 1)
        self.assertEqual(data["rows"][0]["code"], "BT-TEST-01")
        self.assertIn('id="batchesBody"></tbody>', html)


def tearDownModule():
    """整个测试模块跑完后统一删除临时数据库目录（避免每个测试类提前删掉共享库）。"""
    shutil.rmtree(_TMP, ignore_errors=True)


class RolePermissionTests(unittest.TestCase):
    """角色登录、注册限定检验员、页面与接口的角色权限。"""

    @classmethod
    def setUpClass(cls):
        m.app.config.update(TESTING=True)
        cls.app = m.app
        with m.app.app_context():
            cls.admin = m.User.query.filter_by(username=m.ADMIN_USER).first()

    def setUp(self):
        self.client = self.app.test_client()
        # 清理可能残留的检验员账号
        with self.app.app_context():
            m.db.session.query(m.User).filter(m.User.username == "inspector01").delete()
            m.db.session.commit()
        with self.app.app_context():
            m.db.session.add(m.User(username="inspector01",
                                    password_hash=m.generate_password_hash("123456"),
                                    role="检验员"))
            m.db.session.commit()

    def _fresh_client_with_csrf(self):
        c = self.app.test_client()
        with c.session_transaction() as sess:
            sess["_csrf"] = "role-test-csrf"
        return c

    def test_login_page_has_role_selector_and_register_note(self):
        html = self.client.get("/login").data.decode("utf-8")
        self.assertIn('name="role"', html)
        self.assertIn('value="管理员"', html)
        self.assertIn('value="检验员"', html)
        reg = self.client.get("/register").data.decode("utf-8")
        self.assertIn("auth-role-note", reg)
        self.assertIn("检验员", reg)

    def test_login_without_role_rejected(self):
        c = self._fresh_client_with_csrf()
        r = c.post("/login", data={"_csrf": "role-test-csrf", "username": "admin", "password": "unit-test-admin-pw"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("请选择登录角色", r.data.decode("utf-8"))

    def test_admin_login_redirects_to_stats(self):
        c = self._fresh_client_with_csrf()
        r = c.post("/login", data={"_csrf": "role-test-csrf", "username": "admin",
                                  "password": "unit-test-admin-pw", "role": "管理员"})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers["Location"].endswith("/stats"))
        with c.session_transaction() as sess:
            self.assertEqual(sess["role"], "管理员")

    def test_inspector_login_redirects_to_upload(self):
        c = self._fresh_client_with_csrf()
        r = c.post("/login", data={"_csrf": "role-test-csrf", "username": "inspector01",
                                  "password": "123456", "role": "检验员"})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers["Location"].endswith("/"))
        with c.session_transaction() as sess:
            self.assertEqual(sess["role"], "检验员")

    def test_login_role_mismatch_rejected(self):
        c = self._fresh_client_with_csrf()
        r = c.post("/login", data={"_csrf": "role-test-csrf", "username": "inspector01",
                                  "password": "123456", "role": "管理员"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("对应角色", r.data.decode("utf-8"))
        r2 = c.post("/login", data={"_csrf": "role-test-csrf", "username": "admin",
                                   "password": "unit-test-admin-pw", "role": "检验员"})
        self.assertEqual(r2.status_code, 200)
        self.assertIn("对应角色", r2.data.decode("utf-8"))

    def test_inspector_next_to_admin_page_falls_back_home(self):
        c = self._fresh_client_with_csrf()
        r = c.post("/login?next=/stats", data={"_csrf": "role-test-csrf", "username": "inspector01",
                                               "password": "123456", "role": "检验员"})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers["Location"].endswith("/"))

    def test_register_forces_inspector_even_if_remote_admin(self):
        c = self._fresh_client_with_csrf()
        fake = {"user": {"role": "ADMIN"}}
        with mock.patch.object(m, "_recall_auth", return_value=(200, fake)) as patch_auth:
            r = c.post("/register", data={
                "_csrf": "role-test-csrf", "email": "newbie@example.com",
                "code": "123456", "password": "123456", "password2": "123456",
            })
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers["Location"].endswith("/"))
        self.assertTrue(patch_auth.called)
        with self.app.app_context():
            u = m.User.query.filter_by(username="newbie@example.com").first()
            self.assertIsNotNone(u)
            self.assertEqual(u.role, "检验员")
            m.db.session.delete(u)
            m.db.session.commit()
        with c.session_transaction() as sess:
            self.assertEqual(sess["role"], "检验员")

    def _login_session(self, role):
        c = self.app.test_client()
        with c.session_transaction() as sess:
            sess["uid"] = self.admin.id if role == "管理员" else self.admin.id + 100
            sess["username"] = "admin" if role == "管理员" else "inspector01"
            sess["role"] = role
            sess["_csrf"] = "role-test-csrf"
        return c

    def test_inspector_blocked_from_admin_pages_and_apis(self):
        c = self._login_session("检验员")
        for path in ("/stats", "/records.csv", "/suppliers", "/categories", "/accounts"):
            r = c.get(path)
            self.assertEqual(r.status_code, 403, path)
        r = c.get("/api/stats")
        self.assertEqual(r.status_code, 403)
        self.assertTrue(r.is_json)
        r = c.post("/batch/new", data={"_csrf": "role-test-csrf", "code": "BT-X-01",
                                       "supplier": "测试", "food": "apple",
                                       "arrival_date": "2026-12-21"})
        self.assertEqual(r.status_code, 403)

    def test_inspector_keeps_detection_and_records_pages(self):
        c = self._login_session("检验员")
        for path in ("/", "/try", "/gallery", "/records", "/batches", "/model"):
            self.assertEqual(c.get(path).status_code, 200, path)
        html = c.get("/batches").data.decode("utf-8")
        self.assertNotIn('id="batchForm"', html)
        self.assertIn("role-tip", html)
        records_html = c.get("/records").data.decode("utf-8")
        self.assertNotIn("export-button", records_html)
        home_html = c.get("/").data.decode("utf-8")
        self.assertNotIn('id="homeBatchForm"', home_html)
        # 导航隐藏管理功能入口
        self.assertNotIn('href="/suppliers"', home_html)
        self.assertNotIn('href="/stats"', home_html)

    def test_admin_can_access_manage_pages(self):
        c = self._login_session("管理员")
        for path in ("/stats", "/suppliers", "/categories", "/accounts"):
            self.assertEqual(c.get(path).status_code, 200, path)
        self.assertEqual(c.get("/api/stats").status_code, 200)


class TableJsonTests(AppTestCase):
    """列表数据 JSON 与前端渲染容器（台账 / 批次 / 供应商 / 分类 / 账号）。"""

    def _json_block(self, html: str, block_id: str):
        m = re.search(r'<script type="application/json" id="%s">(.*?)</script>' % block_id, html, re.S)
        self.assertIsNotNone(m, f"missing JSON block {block_id}")
        return json.loads(m.group(1))

    def test_records_json_and_empty_tbody(self):
        bid = self._make_batch()
        rid = self._make_record(bid, food="banana", label="banana_rotten", confidence=0.876, status="不合格")
        html = self.client.get("/records").data.decode("utf-8")
        self.assertIn('id="recordsBody"></tbody>', html)
        data = self._json_block(html, "recordsData")
        self.assertEqual(len(data["rows"]), 1)
        row = data["rows"][0]
        self.assertEqual(row["id"], rid)
        self.assertEqual(row["food_cn"], "香蕉")
        self.assertEqual(row["label_cn"], "香蕉·变质")
        self.assertIn("banana_fresh", row["fresh_label"])

    def test_suppliers_json_and_js_rendering_hooks(self):
        html = self.client.get("/suppliers").data.decode("utf-8")
        self.assertIn('id="suppliersBody"', html)
        self.assertNotIn("{% for", html)
        data = self._json_block(html, "suppliersData")
        self.assertTrue(data["items"])
        self.assertIn("pager", data)
        self.assertTrue(all("delete_url" in x for x in data["items"]))

    def test_categories_json(self):
        html = self.client.get("/categories").data.decode("utf-8")
        self.assertIn('id="categoryGrid"', html)
        data = self._json_block(html, "categoriesData")
        self.assertEqual(data["total"], len(data["items"]))
        self.assertTrue(data["items"])

    def test_accounts_json(self):
        html = self.client.get("/accounts").data.decode("utf-8")
        self.assertIn('id="accountsBody"', html)
        data = self._json_block(html, "accountsData")
        self.assertTrue(any(u["username"] == m.ADMIN_USER and u["is_admin"] for u in data["users"]))

    def test_new_frontend_assets_served(self):
        for name in ("validate.js", "records.js", "batches.js"):
            r = self.client.get(f"/static/{name}")
            try:
                self.assertEqual(r.status_code, 200, name)
            finally:
                r.close()
        html = self.client.get("/records").data.decode("utf-8")
        self.assertIn("validate.js?v=", html)
        self.assertIn("records.js?v=", html)


if __name__ == "__main__":
    unittest.main()