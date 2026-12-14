# ADR-0017: Özellik tabanlı testler (Hypothesis)

* **Durum:** Kabul edildi
* **Tarih:** 2026-12-14

## Bağlam

v1.1'deki 207 testin tamamı **elle seçilmiş örneklere** dayanıyordu.
Örnek tabanlı testler yazarın aklına gelen durumları doğrular; akla gelmeyen
kombinasyonlar (özellikle cihaz kancalarının birbirini tetiklemesi) kaçar.

## Karar

`tests/property/` altında Hypothesis ile **değişmez (invariant)** testleri:

| Özellik | Ne doğrulanır? |
|---|---|
| Aralık sözleşmesi | `AttributeSpec` tam olarak aralığını kabul eder, bool asla sayı değildir |
| De Morgan, çift olumsuzlama | Koşul cebiri (`&`, `|`, `~`) mantık yasalarına uyar |
| JSON gidiş-dönüş | Rastgele koşul ağacı `to_dict → parse` sonrası aynı anlamı taşır (Interpreter) |
| Saat pencereleri | `[s,e)` ve `[e,s)` günü tam ikiye böler (gece yarısı dahil) |
| Açık lamba görünür | Açık lambanın parlaklığı asla %0 değildir |
| Tam geri alma | Rastgele komut dizisi tamamen geri alınınca cihaz başlangıç durumuna döner |
| undo + redo = özdeşlik | Geri al/yinele çifti son durumu değiştirmez |
| Enerji sayacı | Asla azalmaz, (maks. güç × süre) sınırını aşmaz |
| Zamanlayıcı | Her iş tam bir kez ve vade sırasıyla çalışır |
| Güneş | 60°K–60°G arasında gün doğumu < gün batımı, gün uzunluğu 5–19 saat |

## Sonuçlar

* ✅ İlk çalıştırmada **3 gerçek hata** bulundu (bkz. ADR-0003 güncellemesi):
  açık ama %0 lamba; geri almanın cihaz yan etkisini geri almaması;
  geri almanın kendi yan etkisinden doğan sahte çakışma. Hepsi düzeltildi;
  düzeltme 3000 örnekle doğrulandı.
* ✅ Hypothesis başarısız girdiyi en küçük karşı örneğe indirger
  (`ops=[('brightness', 0)]`) → hata ayıklama kolaydır.
* ⚠️ Testler daha uzun sürer; CI'da örnek sayısı 300 ile sınırlandı.
