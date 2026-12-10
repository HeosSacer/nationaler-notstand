import io
import unittest
import urllib.error

from fetch.http import FetchError, get_json


class GetJsonTest(unittest.TestCase):
    def test_returns_parsed_json(self):
        self.assertEqual(get_json("http://x", opener=lambda req, timeout: io.BytesIO(b'{"a": 1}')), {"a": 1})

    def test_retries_then_succeeds(self):
        calls = []

        def opener(req, timeout):
            calls.append(req.full_url)
            if len(calls) < 3:
                raise urllib.error.URLError("down")
            return io.BytesIO(b"[1]")

        self.assertEqual(get_json("http://x", opener=opener, sleep=lambda s: None), [1])
        self.assertEqual(len(calls), 3)

    def test_gives_up_after_retries(self):
        def opener(req, timeout):
            raise urllib.error.URLError("down")

        with self.assertRaises(FetchError):
            get_json("http://x", opener=opener, sleep=lambda s: None)

    def test_bad_json_counts_as_failure(self):
        with self.assertRaises(FetchError):
            get_json("http://x", opener=lambda req, timeout: io.BytesIO(b"<html>"), sleep=lambda s: None)

    def test_sends_extra_headers(self):
        seen = {}

        def opener(req, timeout):
            seen.update(req.headers)
            return io.BytesIO(b"{}")

        get_json("http://x", headers={"x-key": "k"}, opener=opener)
        self.assertEqual(seen["X-key"], "k")  # urllib capitalises header names


if __name__ == "__main__":
    unittest.main()
