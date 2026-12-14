# ADR-0012: Gün doğumu / gün batımı tetikleyicileri

* **Durum:** Kabul edildi
* **Tarih:** 2026-12-14

## Bağlam

"Akşam olunca" kuralları sabit saatle (`22:00–06:00`, `18:00`) yazılıyordu.
İstanbul'da gün Haziran'da 20:39'da, Aralık'ta 17:36'da batıyor: sabit saat
yazın ışığı gün ışığında yakıyor, kışın bir saat karanlıkta bırakıyordu.

## Karar

* `domain/solar.py`: *Sunrise equation* (NOAA basitleştirmesi) yalnızca
  `math` ile; internet/servis gerekmez, ±2 dk doğruluk (timeanddate.com ile
  test edildi), kutup gecesi/gündüzü desteklenir. Saf fonksiyon → domain'de.
* `SunService` (application): konum (`SMARTHOME_LATITUDE/LONGITUDE`, varsayılan
  İstanbul) + saat dilimi (varsayılan sistemin yerel saati) + gün başına önbellek.
* **Tetikleyici saf kalır:** Scheduler her dakikalık `ClockTicked` olayına
  `minutes_from_sunrise/sunset` ekler; `SunTrigger` yalnızca bu sayıyı
  karşılaştırır. Konum bilgisi tetikleyiciye sızmaz, testler deterministiktir.
* Koşul `{"sun": "dark"}` kural bağlamındaki `is_dark` bilgisini kullanır.
* Demo kuralları: "Gece giriş ışığı" artık sabit saat yerine karanlığa bakar;
  "Gün batımı rutini" ve "Gün doğumunda bahçe ışığını kapat" eklendi.

## Alternatifler

* Harici API (sunrise-sunset.org): ağ bağımlılığı, gizlilik, çevrimdışı çalışmaz.
* `astral` kütüphanesi: tek formül için bağımlılık; formülün kendisi ders için öğretici.

## Sonuçlar

* ✅ Kurallar mevsimden bağımsız doğru çalışır.
* ⚠️ Yaz saati uygulayan ülkelerde `SMARTHOME_UTC_OFFSET` sabit verilirse
  geçiş günlerinde 1 saat kayar; varsayılan (sistem saati) bunu önler.
