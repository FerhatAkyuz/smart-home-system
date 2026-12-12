# ADR-0006: Alarmda giriş ve çıkış gecikmesi

* **Durum:** Kabul edildi
* **Tarih:** 2026-12-13

## Bağlam

v1.0'da alarm kurulduğu anda aktifti; ev sahibi kapıdan çıkarken ya da eve
girerken alarm anında çalıyordu. Gerçek alarm panellerinde bu yüzden
çıkış gecikmesi (exit delay) ve giriş gecikmesi (entry delay) bulunur.

## Karar

* State makinesine iki zaman bağımlı durum eklendi: `ARMING` (çıkış
  gecikmesi) ve `PENDING` (giriş gecikmesi).
* Durum nesneleri bitiş zamanını kendi tutar; `SecuritySystem.tick()`
  çağrısı `on_tick` kancasına iletilir. Zaman, enjekte edilen `clock`
  fonksiyonundan okunur → testler deterministiktir.
* `tick()`, API sürecindeki **kalp atışı** görevi tarafından saniyede bir
  çağrılır (simülasyon kapalı olsa bile).
* Duman her durumda **gecikmesiz** alarm tetikler (can güvenliği).
* Süreler yapılandırılabilir: `SMARTHOME_EXIT_DELAY` (30 sn),
  `SMARTHOME_ENTRY_DELAY` (20 sn); 0 verilirse eski anlık davranış.

## Sonuçlar

* ✅ State deseninin değeri belirginleşti: yeni iki durum, mevcut durum
  sınıflarına yalnızca `ctx._intrusion(...)` çağrısı eklenerek getirildi.
* ✅ `PENDING`'e geçişte "PIN girin" uyarı bildirimi gider.
* ⚠️ Kalp atışı 1 sn çözünürlüklüdür; süre bitişi en fazla 1 sn gecikebilir.
