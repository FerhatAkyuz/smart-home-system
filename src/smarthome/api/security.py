"""HTTP katmanı güvenlik önlemleri.

* ``AuthRateLimiter`` — kaba kuvvet (brute force) koruması: bir istemci
  (IP) belirli sürede çok sayıda hatalı anahtar denerse geçici olarak
  ``429 Too Many Requests`` alır. Başarılı girişte sayaç sıfırlanır.
* ``SECURITY_HEADERS`` — tarayıcı tabanlı saldırılara karşı standart
  yanıt başlıkları (clickjacking, MIME sniffing, XSS kapsamı).
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable

from smarthome.domain.exceptions import RateLimitedError


class AuthRateLimiter:
    def __init__(
        self, max_failures: int = 10, window_seconds: float = 60.0, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.max_failures = max_failures
        self.window_seconds = window_seconds
        self._clock = clock
        self._failures: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, key: str, now: float) -> deque[float]:
        q = self._failures[key]
        while q and now - q[0] >= self.window_seconds:
            q.popleft()
        return q

    def check(self, key: str) -> None:
        with self._lock:
            now = self._clock()
            q = self._prune(key, now)
            if len(q) >= self.max_failures:
                retry = int(self.window_seconds - (now - q[0])) + 1
                raise RateLimitedError(f"Çok fazla hatalı giriş denemesi. {retry} sn sonra tekrar deneyin.", retry)

    def failure(self, key: str) -> None:
        with self._lock:
            self._prune(key, self._clock()).append(self._clock())

    def success(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)


SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}

# Panel yalnızca kendi kaynaklarını yükler; satır içi <script> yoktur.
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; connect-src 'self' ws: wss:; frame-ancestors 'none'; base-uri 'self'"
)
# Swagger UI CDN'den yüklendiği için CSP bu yollarda uygulanmaz.
CSP_EXEMPT_PREFIXES = ("/docs", "/redoc", "/openapi.json")
