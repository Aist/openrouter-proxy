import importlib
import logging
import sys
import types
import unittest


def load_utils():
    config_module = types.ModuleType("config")
    config_module.config = {"openrouter": {"global_rate_delay": 0}}
    config_module.logger = logging.getLogger("test-openrouter-proxy")
    sys.modules["config"] = config_module

    fastapi_module = types.ModuleType("fastapi")
    fastapi_module.Header = lambda value=None: value

    class HTTPException(Exception):
        pass

    fastapi_module.HTTPException = HTTPException
    sys.modules["fastapi"] = fastapi_module
    sys.modules.pop("utils", None)
    return importlib.import_module("utils")


class RateLimitDiagnosticsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.utils = load_utils()

    def test_diagnostics_describe_generic_429_and_retry_headers(self):
        """Fails if generic upstream 429s lose their operator-facing details."""
        diagnostics = self.utils.get_rate_limit_diagnostics(
            b'{"error":{"code":429,"message":"Rate limit exceeded"}}',
            {"Retry-After": "30", "X-RateLimit-Remaining": "0"},
        )

        self.assertEqual(
            diagnostics,
            {
                "reason": "upstream_rate_limit",
                "message": "Rate limit exceeded",
                "retry_after": "30",
                "rate_limit_reset": None,
                "rate_limit_limit": None,
                "rate_limit_remaining": "0",
            },
        )

    def test_diagnostics_identify_model_overload_without_raw_payload(self):
        """Fails if an overloaded model is indistinguishable from a key quota."""
        diagnostics = self.utils.get_rate_limit_diagnostics(
            (
                b'{"error":{"code":429,"metadata":{"raw":'
                b'"google/gemini:free is temporarily rate-limited upstream"}}}'
            ),
            {},
        )

        self.assertEqual(diagnostics["reason"], "model_overloaded")
        self.assertNotIn("raw", diagnostics)

    def test_diagnostics_handle_malformed_metadata(self):
        """Fails if malformed upstream metadata turns a 429 into a proxy 500."""
        diagnostics = self.utils.get_rate_limit_diagnostics(
            b'{"error":{"code":429,"metadata":"unexpected"}}',
            {},
        )

        self.assertEqual(diagnostics["reason"], "upstream_rate_limit")

    def test_error_body_size_filter_rejects_too_small_and_too_large_bodies(self):
        """Fails if malformed or oversized payloads are parsed as rate-limit errors."""
        self.assertFalse(self.utils.is_rate_limit_body_size_valid(b"short"))
        self.assertFalse(self.utils.is_rate_limit_body_size_valid(b"x" * 4001))
        self.assertTrue(self.utils.is_rate_limit_body_size_valid(b"x" * 10))


if __name__ == "__main__":
    unittest.main()
