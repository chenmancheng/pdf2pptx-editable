import unittest
from unittest.mock import patch

from app import slide_preview
from fastapi import HTTPException
from preview_store import PreviewStore


class PreviewStoreTests(unittest.TestCase):
    def test_capacity_and_expiration(self):
        store = PreviewStore(capacity=4, ttl=60)
        first = store.add(b"abc", 1)["X-Preview-Id"]
        second = store.add(b"xyz", 2)["X-Preview-Id"]
        self.assertIsNone(store.get(first))
        self.assertEqual(store.get(second), (b"xyz", 2))
        with patch("preview_store.monotonic", return_value=float("inf")):
            self.assertIsNone(store.get(second))
        self.assertEqual(store.add(b"12345", 1), {})

    def test_expired_and_invalid_pages(self):
        with patch("app.previews", PreviewStore()) as store:
            key = store.add(b"data", 2)["X-Preview-Id"]
            for token, page, status in [("expired", 1, 410), (key, 0, 404), (key, 3, 404)]:
                with self.assertRaises(HTTPException) as caught:
                    slide_preview(token, page)
                self.assertEqual(caught.exception.status_code, status)
