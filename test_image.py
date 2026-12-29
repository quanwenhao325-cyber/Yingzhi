import base64
import os
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import Mock, patch

import httpx

import media
import research

FAKE_KEY = "not-a-real-image-key"
PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8Xw8AAwMCAO+ip1sAAAAASUVORK5CYII="
)


def ok_response(payload):
    return Mock(json=Mock(return_value=payload), raise_for_status=Mock())


def b64_response(raw=PNG_BYTES):
    return ok_response({"data": [{"b64_json": base64.b64encode(raw).decode()}]})


class ImageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = (
            media.folder,
            media._image_config,
            research.BUDGET_YUAN,
            research.spent_yuan,
            research.reserved_yuan,
            research.usage,
        )
        media.folder = Path(self.tmp.name)
        media._image_config = None
        research.BUDGET_YUAN = 5.0
        research.spent_yuan = 0.0
        research.reserved_yuan = 0.0
        research.usage = Counter()
        self.env = patch.dict(os.environ, {}, clear=False)
        self.env.start()
        for name in list(os.environ):
            if name.startswith("YINGZHI_IMAGE_"):
                del os.environ[name]
        # asset() 真实实现会写 .library 并解码；这里用假实现落一个同名文件，
        # 让缓存命中检查（文件存在）走真实路径。
        self.asset_calls = []

        def fake_asset(raw):
            self.asset_calls.append(raw)
            name = "a" * 32
            (media.folder / (name + ".jpg")).write_bytes(raw)
            return name

        self.asset_patch = patch.object(media, "asset", side_effect=fake_asset)
        self.asset_patch.start()

    def tearDown(self):
        self.asset_patch.stop()
        self.env.stop()
        (
            media.folder,
            media._image_config,
            research.BUDGET_YUAN,
            research.spent_yuan,
            research.reserved_yuan,
            research.usage,
        ) = self.saved
        self.tmp.cleanup()

    def configure_seedream(self, price=0.13):
        return media.configure_image(
            {"provider": "seedream", "key": FAKE_KEY, "model": "", "price_yuan": price}
        )

    def test_seedream_payload_fields_and_prompt_guard(self):
        self.configure_seedream()
        with patch.object(media.httpx, "post", return_value=b64_response()) as post:
            name = media.illustrate("极光在夜空舞动。" * 100)
        self.assertEqual(name, "a" * 32)
        args, kwargs = post.call_args
        self.assertEqual(args[0], media.SEEDREAM_ENDPOINT)
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer " + FAKE_KEY)
        body = kwargs["json"]
        self.assertEqual(body["model"], "doubao-seedream-5-5-261028")
        self.assertEqual(body["size"], "2048x1152")
        width, height = (int(x) for x in body["size"].split("x"))
        self.assertTrue(921600 <= width * height <= 4624220)
        self.assertEqual(width * 9, height * 16)
        self.assertEqual(body["response_format"], "b64_json")
        self.assertEqual(body["output_format"], "jpeg")
        self.assertIs(body["watermark"], True)  # 合规标识默认不关
        for phrase in ("无文字", "无 logo", "16:9", "字幕安全区", "主体清晰"):
            self.assertIn(phrase, body["prompt"])
        self.assertLessEqual(len(body["prompt"]), 300)  # 官方中文建议长度
        self.assertEqual(self.asset_calls, [PNG_BYTES])
        self.assertAlmostEqual(research.spent_yuan, 0.13)
        self.assertEqual(research.usage["images"], 1)
        self.assertEqual(research.reserved_yuan, 0.0)

    def test_watermark_only_off_when_env_explicit(self):
        self.configure_seedream()
        os.environ["YINGZHI_IMAGE_WATERMARK"] = "0"
        with patch.object(media.httpx, "post", return_value=b64_response()) as post:
            media.illustrate("月亮")
        self.assertIs(post.call_args.kwargs["json"]["watermark"], False)

    def test_url_response_downloaded_over_https(self):
        self.configure_seedream()
        resp = ok_response({"data": [{"url": "https://example.com/pic.jpg"}]})
        stream = Mock(status_code=200)
        stream.iter_bytes = Mock(return_value=[PNG_BYTES[:10], PNG_BYTES[10:]])
        ctx = Mock()
        ctx.__enter__ = Mock(return_value=stream)
        ctx.__exit__ = Mock(return_value=False)
        with patch.object(media.httpx, "post", return_value=resp), patch.object(
            media.httpx, "stream", return_value=ctx
        ) as download:
            media.illustrate("月亮")
        self.assertEqual(download.call_args.args[1], "https://example.com/pic.jpg")
        self.assertEqual(self.asset_calls, [PNG_BYTES])

    def test_http_url_and_oversize_download_rejected(self):
        self.configure_seedream()
        resp = ok_response({"data": [{"url": "http://example.com/pic.jpg"}]})
        with patch.object(media.httpx, "post", return_value=resp):
            with self.assertRaisesRegex(ValueError, "HTTPS"):
                media.illustrate("月亮")
        stream = Mock(status_code=200)
        stream.iter_bytes = Mock(return_value=[b"x" * 64])
        ctx = Mock()
        ctx.__enter__ = Mock(return_value=stream)
        ctx.__exit__ = Mock(return_value=False)
        resp = ok_response({"data": [{"url": "https://example.com/big.jpg"}]})
        with patch.object(media.httpx, "post", return_value=resp), patch.object(
            media.httpx, "stream", return_value=ctx
        ), patch.object(media, "_MAX_IMAGE_BYTES", 32):
            with self.assertRaisesRegex(ValueError, "20 MB"):
                media.illustrate("太阳")

    def test_over_budget_rejected_before_request(self):
        self.configure_seedream(price=0.13)
        research.BUDGET_YUAN = 0.10
        with patch.object(media.httpx, "post") as post:
            with self.assertRaisesRegex(ValueError, "预算上限"):
                media.illustrate("极光")
        post.assert_not_called()
        self.assertEqual(research.spent_yuan, 0.0)
        self.assertEqual(research.reserved_yuan, 0.0)

    def test_cache_hit_does_not_pay_twice(self):
        self.configure_seedream()
        with patch.object(media.httpx, "post", return_value=b64_response()) as post:
            first = media.illustrate("极光在夜空舞动")
            second = media.illustrate("极光在夜空舞动")
        self.assertEqual(first, second)
        post.assert_called_once()
        self.assertAlmostEqual(research.spent_yuan, 0.13)
        self.assertEqual(research.usage["images"], 1)

    def test_unconfigured_points_to_settings(self):
        with patch.object(media.httpx, "post") as post:
            with self.assertRaisesRegex(ValueError, "模型设置 → AI 插画"):
                media.illustrate("极光")
        post.assert_not_called()
        self.assertFalse(media.image_status()["configured"])

    def test_generic_openai_compatible_path_unchanged(self):
        os.environ.update(
            YINGZHI_IMAGE_URL="https://images.example.com/v1/images/generations",
            YINGZHI_IMAGE_KEY=FAKE_KEY,
            YINGZHI_IMAGE_MODEL="gpt-image-1",
        )
        with patch.object(media.httpx, "post", return_value=b64_response()) as post:
            media.illustrate("aurora over snow")
        body = post.call_args.kwargs["json"]
        self.assertEqual(
            body,
            {
                "model": "gpt-image-1",
                "prompt": "Create an original, accurate science illustration "
                "without text or logos. aurora over snow",
                "size": "1536x1024",
                "n": 1,
            },
        )

    def test_env_seedream_inferred_from_model_name(self):
        os.environ.update(
            YINGZHI_IMAGE_URL=media.SEEDREAM_ENDPOINT,
            YINGZHI_IMAGE_KEY=FAKE_KEY,
            YINGZHI_IMAGE_MODEL="doubao-seedream-5-5-261028",
            YINGZHI_IMAGE_PRICE_YUAN="0.2",
        )
        status = media.image_status()
        self.assertEqual(status["provider"], "seedream")
        self.assertEqual(status["source"], "env")
        self.assertAlmostEqual(status["price_yuan"], 0.2)
        with patch.object(media.httpx, "post", return_value=b64_response()) as post:
            media.illustrate("极光")
        self.assertEqual(post.call_args.kwargs["json"]["response_format"], "b64_json")
        self.assertAlmostEqual(research.spent_yuan, 0.2)

    def test_configure_validation_and_no_key_leak(self):
        status = self.configure_seedream()
        self.assertTrue(status["configured"])
        self.assertNotIn(FAKE_KEY, str(status))
        # 改单价时 Key 留空沿用已保存的同服务商密钥。
        status = media.configure_image(
            {"provider": "seedream", "key": "", "model": "", "price_yuan": 0.2}
        )
        self.assertAlmostEqual(status["price_yuan"], 0.2)
        with self.assertRaises(ValueError):
            media.configure_image(
                {"provider": "custom", "key": FAKE_KEY,
                 "endpoint": "http://example.com/gen", "price_yuan": 0.13}
            )
        with self.assertRaises(ValueError):
            media.configure_image(
                {"provider": "seedream", "key": "short", "price_yuan": 0.13}
            )
        with self.assertRaises(ValueError):
            media.configure_image(
                {"provider": "seedream", "key": FAKE_KEY, "price_yuan": -1}
            )
        # 换服务商不串用旧密钥：custom 无 Key 应报错而不是沿用 Seedream 的。
        with self.assertRaises(ValueError):
            media.configure_image(
                {"provider": "custom", "key": "",
                 "endpoint": "https://example.com/gen", "price_yuan": 0.13}
            )
        media.configure_image({"provider": "none", "clear": True})
        self.assertFalse(media.image_status()["configured"])

    def test_custom_key_is_bound_to_endpoint(self):
        cfg = dict(provider="custom", endpoint="https://one.example/image", model="test")
        media.configure_image(dict(cfg, key="test-only"))
        media.configure_image(dict(cfg, price=0.07))
        with self.assertRaises(ValueError):
            media.configure_image(dict(cfg, endpoint="https://two.example/image"))

    def test_http_error_readable_and_reservation_released(self):
        self.configure_seedream()
        resp = Mock()
        resp.raise_for_status = Mock(
            side_effect=httpx.HTTPStatusError(
                "raw provider body with secret",
                request=Mock(),
                response=Mock(status_code=401),
            )
        )
        with patch.object(media.httpx, "post", return_value=resp):
            with self.assertRaises(ValueError) as caught:
                media.illustrate("极光")
        message = str(caught.exception)
        self.assertIn("密钥校验失败", message)
        self.assertNotIn(FAKE_KEY, message)
        self.assertNotIn("raw provider body", message)
        self.assertEqual(research.reserved_yuan, 0.0)
        self.assertEqual(research.spent_yuan, 0.0)


if __name__ == "__main__":
    unittest.main()
