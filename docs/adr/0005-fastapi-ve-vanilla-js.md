# ADR-0005: FastAPI + framework'süz (vanilla) JavaScript arayüz

* **Durum:** Kabul edildi
* **Tarih:** 2026-12-13

## Bağlam

REST API, canlı olay akışı ve bir web paneli gerekli. Projenin odağı
yazılım tasarımı; ön yüz derleme zinciri (npm, bundler) değerlendirmeye
katkı sağlamıyor ve kurulumu zorlaştırıyor.

## Karar

* **FastAPI**: tip ipuçlarından otomatik OpenAPI (`/docs`), Pydantic
  doğrulaması, yerleşik WebSocket desteği.
* **Vanilla JS tek sayfa uygulama**: derleme adımı yok, `pip install` ile
  gelen statik dosyalar FastAPI tarafından sunulur.
* Tüm uç noktalar `async def` → simülatör ve API aynı event loop'ta
  çalışır, domain nesnelerine thread'ler arası erişim olmaz.

## Sonuçlar

* ✅ Tek komutla çalışır; Swagger arayüzünden tüm API denenebilir.
* ✅ Arayüz yalnızca sunum yapar; tüm iş kuralları sunucudadır.
* ⚠️ Büyük ölçekli arayüz geliştirmede bileşen tabanlı bir framework
  (React/Vue) daha sürdürülebilir olurdu.
