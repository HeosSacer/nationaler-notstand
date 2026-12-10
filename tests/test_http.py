import http.client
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

    def test_retries_connection_reset(self):
        calls = []

        def opener(req, timeout):
            calls.append(1)
            if len(calls) == 1:
                raise ConnectionResetError("reset")
            if len(calls) == 2:
                raise http.client.RemoteDisconnected("closed")
            return io.BytesIO(b"{}")

        self.assertEqual(get_json("http://x", opener=opener, sleep=lambda s: None), {})
        self.assertEqual(len(calls), 3)

    def test_client_error_is_not_retried(self):
        calls = []

        def opener(req, timeout):
            calls.append(1)
            raise urllib.error.HTTPError("http://x", 404, "Not Found", {}, None)

        with self.assertRaises(FetchError):
            get_json("http://x", opener=opener, sleep=lambda s: None)
        self.assertEqual(len(calls), 1)

    def test_backoff_doubles(self):
        waits = []

        def opener(req, timeout):
            raise urllib.error.URLError("down")

        with self.assertRaises(FetchError):
            get_json("http://x", opener=opener, sleep=waits.append)
        self.assertEqual(waits, [2.0, 4.0])


if __name__ == "__main__":
    unittest.main()
