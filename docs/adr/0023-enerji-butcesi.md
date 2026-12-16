# ADR-0023: Aylık enerji bütçesi ve tahmine dayalı uyarı

* **Durum:** Kabul edildi
* **Tarih:** 2026-12-16

## Bağlam

Enerji sayacı (ADR-0008) bugünkü ve toplam kWh'i ölçüyordu ama kullanıcının
asıl sorusu "bu ay faturam ne olacak, hedefimi aşacak mıyım?" idi. Aşım ancak
fatura gelince fark ediliyordu.

## Karar

* Sayaç her günün kWh'ini 400 günlük geçmişe yazar → `month_kwh()`.
* `evaluate_budget()` **saf bir domain fonksiyonu**dur (saat, depo, olay yok):
  harcanan, ay sonu tahmini (geçen süreye göre ortalama), kalan günler için
  günlük izin ve seviye üretir. İlk 6 saatte tahmin yapılmaz (aşırı oynak).
* Seviyeler: `ok` → `warning` (tahmin bütçeyi aşacak *veya* eşik %80 geçildi)
  → `exceeded` (gerçekleşen aştı). Uyarı **gerçek aşımdan önce** gelir.
* Servis dakikada bir kontrol eder; aynı ay içinde her seviye için **bir kez**
  `EnergyBudgetAlert` yayınlar (bildirim yağmuru yok). Olay bildirim
  zincirine (Chain of Responsibility) bağlanır: aşım `critical` → SMS'e kadar.
* `auto_eco` açıksa uyarıda `eco` stratejisi uygulanır — mevcut Strategy
  deseni yeniden kullanılır, yeni bir tasarruf mantığı yazılmaz.

## Bulunan hata

Bütçe testleri, gece yarısını aşan ölçüm aralığının tamamının yeni güne
yazıldığını ortaya çıkardı. Aralık artık gece yarısında bölünüyor.

## Sonuçlar

* ✅ Hypothesis: "OK seviyesinde hem harcama hem tahmin bütçe içindedir",
  "harcama bütçeyi aştıysa seviye her zaman EXCEEDED'dır".
* ⚠️ Tahmin doğrusal ortalamadır; mevsimsellik (kışın ısıtma) hesaba katılmaz.
  Geçmiş ayların günlük profili ile ağırlıklandırma ileride eklenebilir.
