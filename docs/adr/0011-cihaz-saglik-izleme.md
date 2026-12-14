# ADR-0011: Cihaz sağlık izleyicisi (watchdog)

* **Durum:** Kabul edildi
* **Tarih:** 2026-12-14

## Bağlam

Kablosuz sensörler pil bitince ya da bağlantı kopunca **sessizce** susar.
v1.1'de sistem bunu fark etmiyordu: ölü bir hareket sensörüyle alarm
"kurulu" görünebiliyor, kilidin pili bitmek üzereyken kimse uyarılmıyordu.

## Karar

* `DeviceHealthMonitor`, EventBus'taki cihaz olaylarından **son görülme**
  zamanını çıkarır (Observer); ayrı bir sorgu/polling yoktur.
* Sensörler durum değiştirmeseler de periyodik **nabız** (`DeviceHeartbeat`)
  gönderir (gerçek Zigbee/Z-Wave cihazlarında olduğu gibi). Nabız olayları
  `NOISE` işaretlidir: olay geçmişine ve WebSocket'e yazılmaz.
* `SMARTHOME_SENSOR_TIMEOUT` (180 sn) boyunca sessiz kalan sensör çevrimdışı
  işaretlenir, `DeviceHealthWarning` yayınlanır; veri ya da nabız gelince
  otomatik olarak çevrimiçi olur.
* Pil uyarıları %20 (uyarı) ve %5 (kritik) eşiklerinde, **histerezisle**
  (eşik + 5 puan üstüne çıkana kadar tekrar yok) verilir.
* Eyleyiciler izlenmez: komut gönderildiğinde zaten hata verirler.

## Sonuçlar

* ✅ `GET /api/devices/health`, panelde "Cihaz Sağlığı" kartı, bildirim zinciri üzerinden uyarı.
* ⚠️ Eşik değeri cihaz tipine göre ayarlanamıyor (tek global değer).
