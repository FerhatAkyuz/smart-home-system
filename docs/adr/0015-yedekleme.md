# ADR-0015: Yedekleme ve geri yükleme

* **Durum:** Kabul edildi
* **Tarih:** 2026-12-14

## Bağlam

Kurulumun tamamı (7 oda, 24 cihaz, sahneler, kurallar) tek bir SQLite
dosyasındaydı. Bilgisayar değişince ya da dosya bozulunca her şey elle
yeniden giriliyordu; başka bir eve aynı yapılandırmayı kurmanın yolu yoktu.

## Karar

* `BackupService`: biçimi ve sürümü belirtilmiş (`smarthome-backup` v1)
  taşınabilir JSON; veritabanından bağımsız (bellek içi ↔ SQLite arasında da çalışır).
* **Ya hep ya hiç:** Geri yükleme önce tüm belgeyi bellekte doğrular:
  cihaz tipleri (Factory), durum değerleri (AttributeSpec), oda/sahne
  referansları, kurallar (aynı `RuleValidator`, yedekteki cihazlara karşı)
  ve kurallar arası döngü. Tek hata → mevcut ev hiç değişmez.
* `dry_run` ile önce özet gösterilir; panel kullanıcıdan onay ister.
* **Güvenlik:** Kullanıcılar ve anahtar özetleri yedeğe girmez (dosya
  paylaşılabilir). Yedekleme yalnızca yöneticiye açıktır.
* Geri yüklemeden sonra geri alma geçmişi ve kural zamanlayıcıları temizlenir
  (artık var olmayan nesnelere işaret ederler).

## Sonuçlar

* ✅ Taşınma, kurtarma ve "şablon ev" senaryoları.
* ⚠️ Enerji sayacı ve olay geçmişi yedeğe dahil değildir (yapılandırma değil, geçmiş).
