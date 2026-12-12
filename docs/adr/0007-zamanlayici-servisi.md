# ADR-0007: Uygulama içi zamanlayıcı (Scheduler) ve gecikmeli eylemler

* **Durum:** Kabul edildi
* **Tarih:** 2026-12-13

## Bağlam

1. En yaygın ev otomasyonu "hareket olunca ışığı aç, **N dakika hareket
   olmazsa kapat**" kuralıdır; v1.0 kural dili bunu ifade edemiyordu.
2. `ClockTicked` olayı simülatörden geliyordu. Simülasyon kapatıldığında
   (gerçek kullanımda) zaman tetikli kurallar hiç çalışmıyordu. Bu bir
   altyapı bileşeninin (simülatör) uygulama davranışını taşıması demekti.

## Karar

* `application/scheduler.py`: anahtarlı gecikmeli işler + dakikalık saat olayı.
* Aynı anahtarla yeniden kurmak süreyi **sıfırlar** (restart semantiği):
  kural eylemlerinin anahtarı `rule:<id>:<eylem-sırası>` olduğundan her yeni
  hareket kapatma zamanlayıcısını uzatır.
* Kural eylemlerine isteğe bağlı `delay_seconds` alanı eklendi.
* `Container.tick()` → `scheduler.tick()` + `security.tick()`; API sürecindeki
  kalp atışı görevi saniyede bir çağırır.
* Kural silinince ona ait zamanlayıcılar iptal edilir.

## Alternatifler

* `asyncio.call_later`: test etmek için gerçek zaman beklemek gerekir ve
  domain/uygulama katmanını asyncio'ya bağlar.
* APScheduler vb. kütüphane: tek bir ihtiyaç için ağır bağımlılık.

## Sonuçlar

* ✅ Saat enjekte edildiğinden testler zamanı anında ilerletir.
* ✅ Simülatör yalnızca "fiziksel dünya"yı taklit eder (SRP).
* ⚠️ Zamanlayıcılar bellekte tutulur; yeniden başlatmada bekleyen işler kaybolur.
