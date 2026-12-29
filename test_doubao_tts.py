import base64
import json
import os
import unittest
from collections import Counter
from unittest.mock import Mock, patch

import httpx
import numpy as np

import research
import speech

FAKE_KEY = "not-a-real-doubao-key"
MP3_BYTES = b"\xff\xfb" + b"\x00" * 64


def ndjson_body(words=True, usage=10):
    lines = [
        {"code": 0, "message": "", "data": base64.b64encode(MP3_BYTES).decode()},
    ]
    if words:
        lines.append(
            {
                "code": 0,
                "message": "",
                "data": None,
                "sentence": {
                    "text": "你好。",
                    "words": [
                        {"word": "你", "startTime": 0.1, "endTime": 0.3},
                        {"word": "好。", "startTime": 0.3, "endTime": 0.6},
                    ],
                },
            }
        )
    lines.append(
        {"code": 20000000, "message": "ok", "data": None, "usage": {"text_words": usage}}
    )
    return "\n".join(json.dumps(x, ensure_ascii=False) for x in lines)


def ok_response(body):
    return Mock(text=body, raise_for_status=Mock())


class DoubaoTests(unittest.TestCase):
    def setUp(self):
        self.saved = (
            speech._doubao_config,
            research.BUDGET_YUAN,
            research.spent_yuan,
            research.reserved_yuan,
            research.usage,
        )
        speech._doubao_config = None
        research.BUDGET_YUAN = 5.0
        research.spent_yuan = 0.0
        research.reserved_yuan = 0.0
        research.usage = Counter()
        self.env = patch.dict(os.environ, {}, clear=False)
        self.env.start()
        for name in list(os.environ):
            if name.startswith("YINGZHI_DOUBAO"):
                del os.environ[name]

    def tearDown(self):
        (
            speech._doubao_config,
            research.BUDGET_YUAN,
            research.spent_yuan,
            research.reserved_yuan,
            research.usage,
        ) = self.saved
        self.env.stop()

    def configure(self, price=3.0):
        return speech.configure_doubao({"key": FAKE_KEY, "price_yuan_per_10k": price})

    def test_status_never_leaks_key(self):
        self.assertFalse(speech.doubao_status()["configured"])
        status = self.configure()
        self.assertTrue(status["configured"])
        self.assertNotIn(FAKE_KEY, json.dumps(status))
        # Key 留空沿用已保存的，只改单价。
        status = speech.configure_doubao({"key": "", "price_yuan_per_10k": 2.5})
        self.assertEqual(status["price_yuan_per_10k"], 2.5)
        self.assertTrue(speech._resolve_doubao_config()["key"])
        speech.configure_doubao({"clear": True})
        self.assertFalse(speech.doubao_status()["configured"])

    def test_env_config(self):
        with patch.dict(os.environ, {"YINGZHI_DOUBAO_TTS_KEY": FAKE_KEY}):
            status = speech.doubao_status()
            self.assertTrue(status["configured"])
            self.assertEqual(status["source"], "env")

    def test_billing_chars(self):
        self.assertEqual(speech.doubao_billing_chars("你好，world!"), 11)
        self.assertEqual(speech.doubao_billing_chars(""), 0)

    def test_payload_shape_and_instruction(self):
        payload = speech._doubao_payload("doubao", "为什么会这样？", 1.15)
        req = payload["req_params"]
        self.assertEqual(req["speaker"], "zh_female_vv_uranus_bigtts")
        self.assertEqual(req["audio_params"]["speech_rate"], 15)
        self.assertTrue(req["audio_params"]["enable_subtitle"])
        additions = json.loads(req["additions"])
        self.assertIn("好奇", additions["context_texts"][0])
        payload = speech._doubao_payload("doubao-male", "温度是42度。", 1)
        self.assertEqual(
            payload["req_params"]["speaker"], "zh_male_m191_uranus_bigtts"
        )
        additions = json.loads(payload["req_params"]["additions"])
        self.assertIn("数字", additions["context_texts"][0])

    def test_parse_ndjson(self):
        raw, marks, usage = speech._doubao_parse(ndjson_body())
        self.assertEqual(raw, MP3_BYTES)
        self.assertEqual(usage, 10)
        self.assertEqual(marks[0], {"offset": 1000000, "text": "你"})
        self.assertEqual(marks[1]["text"], "好。")

    def test_parse_errors(self):
        with self.assertRaises(ValueError):
            speech._doubao_parse('{"code":45000000,"message":"denied","data":null}')
        with self.assertRaises(ValueError):
            speech._doubao_parse('{"code":0,"data":"!!!not-base64!!!"}')
        with self.assertRaises(ValueError):
            speech._doubao_parse("not json")

    def test_synthesize_headers_budget_and_usage(self):
        self.configure()
        with patch.object(
            speech.httpx, "post", return_value=ok_response(ndjson_body())
        ) as post:
            raw, marks = speech._doubao_synthesize("doubao", "你好。", 1)
        self.assertEqual(raw, MP3_BYTES)
        self.assertEqual(len(marks), 2)
        args, kwargs = post.call_args
        self.assertEqual(args[0], speech.DOUBAO_ENDPOINT)
        headers = kwargs["headers"]
        self.assertEqual(headers["X-Api-Key"], FAKE_KEY)
        self.assertEqual(headers["X-Api-Resource-Id"], "seed-tts-2.0")
        self.assertTrue(headers["X-Api-Request-Id"])
        # 估算结算：5 计费字符（你好。=2+2+1）× ¥3/万；用量按服务端 usage 记。
        self.assertAlmostEqual(research.spent_yuan, 5 * 3 / 10000)
        self.assertEqual(research.reserved_yuan, 0)
        self.assertEqual(research.usage["doubao_tts_chars"], 10)

    def test_budget_rejects_without_request(self):
        self.configure()
        research.BUDGET_YUAN = 0.0001
        with patch.object(speech.httpx, "post") as post:
            with self.assertRaises(ValueError):
                speech._doubao_synthesize("doubao", "你好世界，这是一段旁白。", 1)
        post.assert_not_called()
        self.assertEqual(research.spent_yuan, 0)
        self.assertEqual(research.reserved_yuan, 0)

    def test_http_error_releases_budget(self):
        self.configure()
        request = httpx.Request("POST", speech.DOUBAO_ENDPOINT)
        response = httpx.Response(401, request=request)
        error = httpx.HTTPStatusError("401", request=request, response=response)
        bad = Mock(raise_for_status=Mock(side_effect=error))
        with patch.object(speech.httpx, "post", return_value=bad):
            with self.assertRaises(ValueError) as ctx:
                speech._doubao_synthesize("doubao", "你好。", 1)
        self.assertIn("密钥校验失败", str(ctx.exception))
        self.assertEqual(research.spent_yuan, 0)
        self.assertEqual(research.reserved_yuan, 0)

    def test_unconfigured_raises_for_fallback(self):
        with patch.object(speech.httpx, "post") as post:
            with self.assertRaises(ValueError):
                speech._doubao_synthesize("doubao", "你好。", 1)
        post.assert_not_called()

    def test_draft_can_fall_back_to_warm_when_unconfigured(self):
        fake = (np.ones(4410, np.float32) * 0.1, [])
        with patch.object(
            speech, "_cached_take", side_effect=[ValueError("未配置"), fake]
        ) as take:
            events = []
            audio, _ = speech.natural("doubao", "你好。", 1, on_fallback=events.append)
            self.assertEqual(events, [1])
        self.assertTrue(len(audio))
        voices = [c.args[0] for c in take.call_args_list]
        self.assertEqual(voices, ["doubao", "warm"])

    def test_natural_uses_doubao_when_configured(self):
        self.configure()
        fake = (np.ones(4410, np.float32) * 0.1, [])
        with patch.object(speech, "_cached_take", return_value=fake) as take:
            speech.natural("doubao-male", "你好。", 1)
        voices = [c.args[0] for c in take.call_args_list]
        self.assertEqual(voices, ["doubao-male"])


if __name__ == "__main__":
    unittest.main()
