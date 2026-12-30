#!/usr/bin/env python3
"""Offline tests, no network/ADB/account access."""
import io
import json
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError
from email.message import Message
from public_data import fetch, FetchError, parser, request_spec, result_for

class Response:
    def __init__(self, body, headers=None, status=200):
        self.body = io.BytesIO(body)
        self.headers = headers or {}
        self.status = status
    def read(self, cap):
        return self.body.read(cap)
    def __enter__(self):
        return self
    def __exit__(self, *_):
        return False

class Transport:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.requests = []
    def open(self, request, timeout):
        self.requests.append((request.full_url, dict(request.header_items()), timeout))
        result = self.outcomes.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

def http_error(url, code, headers=None):
    msg = Message()
    for key, value in (headers or {}).items():
        msg[key] = value
    return HTTPError(url, code, "synthetic", msg, None)

class PublicDataTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.cache = Path(self.temp.name)
        self.url = "https://api.atlasacademy.io/info"
        self.data = b'{"CN":{"hash":"example","timestamp":1}}'
    def tearDown(self):
        self.temp.cleanup()
    def get(self, transport, now=100, **kw):
        return fetch(self.url, 10, 65536, self.cache, opener=transport, now=now, **kw)
    def test_cache_and_304(self):
        t = Transport([Response(self.data, {"ETag": '"one"'}), http_error(self.url, 304)])
        first, _ = self.get(t)
        cached, _ = self.get(t, 105)
        validated, value = self.get(t, 120)
        assert first["http_status"] == 200 and cached["cache"] == "fresh-cache"
        self.assertEqual(validated["http_status"], 304)
        self.assertEqual(value["CN"]["hash"], "example")
        self.assertEqual(len(t.requests), 2)
        self.assertEqual(t.requests[1][1]["If-none-match"], '"one"')
    def test_version_tag_invalidates_cache(self):
        t = Transport([Response(self.data), Response(b'{"CN":{"hash":"next"}}')])
        self.get(t, tag="one")
        meta, data = self.get(t, tag="two")
        self.assertEqual(meta["cache"], "network")
        self.assertEqual(data["CN"]["hash"], "next")
        self.assertEqual(len(t.requests), 2)
    def test_offline_and_stale(self):
        t = Transport([Response(self.data)])
        self.get(t)
        meta, _ = self.get(t, 120, offline=True)
        self.assertEqual(meta["cache"], "stale-cache")
        self.assertEqual(len(t.requests), 1)
    def test_rate_limit_no_retry_and_stale_opt_in(self):
        t = Transport([Response(self.data), http_error(self.url, 429, {"Retry-After": "60"}),
                       http_error(self.url, 403)])
        self.get(t)
        with self.assertRaisesRegex(FetchError, "429"):
            self.get(t, 120)
        meta, _ = self.get(t, 120, allow_stale=True)
        self.assertEqual(meta["cache"], "stale-cache")
        self.assertEqual(meta["http_status"], 403)
        self.assertEqual(len(t.requests), 3)
    def test_size_and_html_rejected(self):
        t = Transport([Response(b"x"*65537), Response(b"<html>challenge</html>")])
        with self.assertRaisesRegex(FetchError, "bounded size"):
            self.get(t)
        with self.assertRaises(FetchError):
            self.get(t)
        self.assertEqual(list(self.cache.glob("*.json")), [])
    def test_public_api_error_not_cached(self):
        t = Transport([Response(b'{"error":{"code":"bad"}}')])
        with self.assertRaises(FetchError):
            self.get(t)
        self.assertEqual(list(self.cache.glob("*.json")), [])
    def test_other_origin_rejected(self):
        t = Transport([])
        with self.assertRaisesRegex(FetchError, "declared public"):
            fetch("http://127.0.0.1/private", 5, 500, self.cache, opener=t)
        self.assertEqual(t.requests, [])
    def test_cn_rows_separate_and_fields(self):
        a = parser().parse_args(["atlas-search", "CN", "servant", "坂田金时"])
        url, _, _ = request_spec(a)
        self.assertIn("/basic/CN/servant/search", url)
        data = [{"collectionNo":115,"id":402300,"name":"坂田金时","className":"rider","face":"url"},
                {"collectionNo":51,"id":700600,"name":"坂田金时","className":"berserker"}]
        result = result_for(a,data)
        self.assertEqual([x["id"] for x in result],[402300,700600])
        self.assertNotIn("face", result[0])
        a=parser().parse_args(["--field","skills.0.functions","atlas-unit","CN","servant","51"])
        self.assertEqual(result_for(a,{"skills":[{"functions":[{"funcType":"damage"}]}]}),
                         {"skills.0.functions":[{"funcType":"damage"}]})
    def test_mapping_ambiguity(self):
        a = parser().parse_args(["chaldea-map","servant","同名"])
        result = result_for(a, {"one":{"CN":"同名"},"two":{"CN":"同名"}})
        self.assertTrue(result["ambiguous"])
        self.assertEqual(result["count"],2)
    def test_cache_bad_hash_does_not_reuse(self):
        t=Transport([Response(self.data),Response(self.data)])
        self.get(t)
        path=next(self.cache.glob("*.json"))
        item=json.loads(path.read_text());item["sha256"]="wrong";path.write_text(json.dumps(item))
        meta,_=self.get(t,105)
        self.assertEqual(meta["cache"],"network")
        self.assertEqual(len(t.requests),2)

if __name__ == "__main__":
    unittest.main()

