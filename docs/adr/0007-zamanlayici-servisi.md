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
* ~~⚠️ Zamanlayıcılar bellekte tutulur; yeniden başlatmada bekleyen işler kaybolur.~~
  → **v1.2'de çözüldü:**

## Güncelleme (v1.2) — Kalıcı zamanlayıcılar

Bir fonksiyon nesnesi diske yazılamaz; bu yüzden kalıcı işler **veri** olarak
tanımlanır: `schedule_task(key, delay, kind, payload)`. `kind`, önceden
`register_handler` ile kaydedilmiş bir işleyiciye eşlenir (Command deseninin
serileştirilebilir biçimi). Kural motoru `rule_action` işleyicisini kaydeder.

* Kurulan, yenilenen, iptal edilen ve çalışan işler `KeyValueStore`'a
  (`timers` ad alanı) yansıtılır; SQLite ile kalıcıdır.
* Açılışta `scheduler.restore()` işleri geri yükler; kapalıyken vadesi
  geçenler ilk tick'te çalışır.
* `max_lateness_seconds`'tan (6 saat) fazla gecikmiş işler **atılır**: dünkü
  sabah rutininin bugün öğlen çalışması istenmez.
* Bilinmeyen türdeki kayıtlar (ör. kaldırılmış bir özellik) atlanıp silinir.
* Fonksiyonla kurulan uçucu işler (`schedule`) bilinçli olarak kalıcı değildir.
