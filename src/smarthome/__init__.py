"""Akıllı Ev Otomasyon Sistemi.

Katmanlar (Hexagonal / Ports & Adapters):
    domain          -> İş kuralları, varlıklar, değer nesneleri (framework bağımsız)
    application     -> Kullanım senaryoları, tasarım desenleri, portlar
    infrastructure  -> Kalıcılık, satıcı adaptörleri, simülasyon
    api             -> FastAPI REST + WebSocket sunum katmanı
"""

__version__ = "1.3.0"
