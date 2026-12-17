"""食安慧眼回归测试（标准库 unittest，也可直接 pytest 运行）。

运行：
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import io
import os
import shutil
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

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

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(_TMP, ignore_errors=True)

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
        self.assertIn("第 1 / 2 页", html)
        r2 = self.client.get("/records?page=2")
        self.assertEqual(r2.status_code, 200)
        self.assertIn("第 2 / 2 页", r2.data.decode("utf-8"))
        csv_resp = self.client.get("/records.csv?status=合格")
        self.assertEqual(csv_resp.status_code, 200)
        self.assertEqual(csv_resp.data.decode("utf-8-sig").count("\n"), 17)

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
        self.assertIn("BT-TEST-01", r.data.decode("utf-8"))


if __name__ == "__main__":
    unittest.main()