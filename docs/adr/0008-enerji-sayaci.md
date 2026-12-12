# ADR-0008: Gerçek enerji sayacı (güç entegrali)

* **Durum:** Kabul edildi — v1.0'daki "anlık güç × 24" tahmininin yerini alır
* **Tarih:** 2026-12-13

## Bağlam

v1.0 raporu günlük tüketimi anlık güçten türetiyordu. Termostat o an
ısıtıyorsa günlük maliyet ~₺100, beklemedeyse ~₺10 görünüyordu; aynı ev
için sayı saniyeden saniyeye 10 kat değişiyordu. Bu, bir enerji izleme
özelliği için kabul edilemez bir doğruluk hatasıdır.

## Karar

* `EnergyMeter`: her kalp atışında `E += P(t₀)·Δt` (sol Riemann toplamı)
  ile cihaz bazında Wh biriktirir; *bugün* ve *toplam* sayaçları tutar.
* Kalp atışı boşlukları (uyku, duraklama) `max_gap_seconds` (30 sn) ile
  sınırlanır → sahte tüketim üretilmez.
* Gün sonu tahmini, **bugünkü ölçülen ortalama** güce dayanır.
* Sayaç `KeyValueStore`'a 30 sn'de bir yazılır; SQLite ile kalıcıdır.
* Grafik örneklemesi simülatörden kalp atışına taşındı (simülasyon
  kapalıyken de grafik akar).

## Sonuçlar

* ✅ Rapor `measured` bloğu: `today_kwh`, `today_cost`, `total_kwh`,
  `projected_daily_kwh`, cihaz bazlı kWh.
* ⚠️ Çözünürlük 1 sn; çok kısa süreli güç sıçramaları kaçabilir (ev ölçeğinde ihmal edilebilir).
