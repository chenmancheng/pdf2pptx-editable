"""Bounded, process-local storage of downloadable presentations for preview."""
from collections import OrderedDict
from secrets import token_urlsafe
from threading import Lock, Timer
from time import monotonic


class PreviewStore:
    def __init__(self, capacity=160 * 1024**2, ttl=600):
        self.capacity = capacity
        self.ttl = ttl
        self._items = OrderedDict()
        self._lock = Lock()

    def _forget(self, key):
        with self._lock:
            self._items.pop(key, None)

    def add(self, data, pages):
        if len(data) > self.capacity:
            return {}
        key = token_urlsafe(24)
        timer = Timer(self.ttl, self._forget, args=(key,))
        timer.daemon = True
        with self._lock:
            while self._items and (
                len(self._items) >= 8 or
                sum(len(item[0]) for item in self._items.values()) + len(data) > self.capacity
            ):
                self._items.popitem(last=False)[1][3].cancel()
            self._items[key] = (data, pages, monotonic() + self.ttl, timer)
            timer.start()
        return {"X-Preview-Id": key, "X-Pages": str(pages)}

    def get(self, key):
        with self._lock:
            item = self._items.get(key)
            if item and monotonic() < item[2]:
                return item[:2]
            return None
