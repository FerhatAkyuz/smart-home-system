"""Idempotency-Key desteği — güvenli yeniden deneme.

Sorun: Mobil istemci "Film Gecesi"ni uygular, yanıt gelmeden bağlantı
kopar ve istemci isteği tekrar gönderir. Sunucu sahneyi **iki kez**
uygular: geri alma yığınına iki kayıt düşer, "aç/kapat" gibi işlemler
tersine döner, iki bildirim gider.

Çözüm (Stripe / IETF *Idempotency-Key* taslağı): İstemci her mantıksal
işlem için benzersiz bir ``Idempotency-Key`` başlığı gönderir. Sunucu ilk
yanıtı 24 saat değil, ev ölçeğine uygun 10 dakika saklar; aynı anahtarla
gelen tekrar istek **çalıştırılmadan** aynı yanıtı alır
(``Idempotent-Replayed: true``).

* Anahtar kullanıcıya özeldir (erişim anahtarının özetiyle birleştirilir).
* Aynı anahtar farklı bir gövdeyle kullanılırsa ``422`` (istemci hatası).
* İlk istek hâlâ işlenirken gelen kopya ``409``.
* 5xx yanıtlar saklanmaz (yeniden deneme gerçekten yeniden denesin).
"""

from __future__ import annotations

import hashlib
import re
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field

from fastapi import Request, Response
from fastapi.responses import JSONResponse

KEY_PATTERN = re.compile(r"^[A-Za-z0-9_\-:.]{8,128}$")
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
REPLAY_HEADERS = ("content-type", "etag", "retry-after")


@dataclass
class StoredResponse:
    fingerprint: str
    created: float
    status: int | None = None  # None → hâlâ işleniyor
    body: bytes = b""
    headers: dict[str, str] = field(default_factory=dict)


class IdempotencyStore:
    def __init__(
        self, ttl_seconds: float = 600, max_entries: int = 2000, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.ttl_seconds = ttl_seconds
        self.max_entries = max_entries
        self._clock = clock
        self._items: OrderedDict[str, StoredResponse] = OrderedDict()
        self._lock = threading.Lock()
        self.replays = 0

    def _evict(self) -> None:
        now = self._clock()
        for key in [k for k, v in self._items.items() if now - v.created > self.ttl_seconds]:
            del self._items[key]
        while len(self._items) > self.max_entries:
            self._items.popitem(last=False)

    def begin(self, key: str, fingerprint: str) -> StoredResponse | None:
        """Yeni anahtar → None (işlemeye devam); bilinen anahtar → kayıt."""
        with self._lock:
            self._evict()
            existing = self._items.get(key)
            if existing is not None:
                return existing
            self._items[key] = StoredResponse(fingerprint, self._clock())
            return None

    def complete(self, key: str, status: int, body: bytes, headers: dict[str, str]) -> None:
        with self._lock:
            item = self._items.get(key)
            if item is None:
                return
            if status >= 500:
                del self._items[key]  # sunucu hatası: tekrar denensin
                return
            item.status, item.body, item.headers = status, body, headers

    def abandon(self, key: str) -> None:
        with self._lock:
            self._items.pop(key, None)


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def make_idempotency_middleware(store: IdempotencyStore):
    async def middleware(request: Request, call_next) -> Response:
        raw_key = request.headers.get("idempotency-key")
        if raw_key is None or request.method not in UNSAFE_METHODS or not request.url.path.startswith("/api/"):
            return await call_next(request)
        if not KEY_PATTERN.match(raw_key):
            return _error(422, "INVALID_IDEMPOTENCY_KEY", "Idempotency-Key 8-128 karakter olmalı (harf, rakam, -_:.)")

        auth = request.headers.get("authorization", "") + request.headers.get("x-api-token", "")
        scope = hashlib.sha256(auth.encode()).hexdigest()[:16]
        key = f"{scope}:{request.method}:{request.url.path}:{raw_key}"
        body = await request.body()
        fingerprint = hashlib.sha256(body).hexdigest()

        existing = store.begin(key, fingerprint)
        if existing is not None:
            if existing.fingerprint != fingerprint:
                return _error(
                    422, "IDEMPOTENCY_KEY_REUSED", "Bu Idempotency-Key farklı bir istek gövdesiyle kullanılmış"
                )
            if existing.status is None:
                return _error(409, "REQUEST_IN_PROGRESS", "Aynı anahtarlı istek hâlâ işleniyor")
            store.replays += 1
            replay = Response(content=existing.body, status_code=existing.status, headers=existing.headers)
            replay.headers["Idempotent-Replayed"] = "true"
            return replay

        try:
            response = await call_next(request)
        except Exception:
            store.abandon(key)
            raise
        chunks = [chunk async for chunk in response.body_iterator]
        content = b"".join(c if isinstance(c, bytes) else c.encode() for c in chunks)
        headers = {k: v for k, v in response.headers.items() if k.lower() in REPLAY_HEADERS}
        store.complete(key, response.status_code, content, headers)
        return Response(content=content, status_code=response.status_code, headers=dict(response.headers))

    return middleware
