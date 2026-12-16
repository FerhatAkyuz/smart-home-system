# ADR-0018: Varlık takibi ve otomatik alarm

* **Durum:** Kabul edildi
* **Tarih:** 2026-12-16

## Bağlam

v1.2'de alarm yalnızca PIN ile elle kurulabiliyordu. Gerçek hayatta en sık
güvenlik açığı "alarmı kurmayı unutmak"tır. Sistem evde kimin olduğunu
bilmediği için "son kişi çıkınca" veya "biri evdeyken" gibi kurallar da
yazılamıyordu.

## Karar

1. **`Household` aggregate'i** (domain) hane üyelerini ve evde olup
   olmadıklarını tutar. İki olay üretir: `PresenceChanged` (kişi) ve
   `HomeOccupancyChanged` (ev boşaldı / ilk kişi geldi). Aynı durumu tekrar
   bildirmek olay üretmez (geofence sinyalleri sık tekrarlar).
2. Misafirler hane üyesi **değildir**; iptal edilmiş hesaplar haneden çıkar.
   Durum `KeyValueStore`'da tutulur, yeniden başlatmada kaybolmaz.
3. **`AutoArmPolicy`** ayrı bir Observer'dır (Tek Sorumluluk). Güvenlik durum
   makinesine iki *sistem aktörü* geçişi eklendi:
   * `system_arm_away()` — yalnızca `DISARMED` iken; çıkış gecikmesine uyar.
   * `system_disarm()` — yalnızca `ARMED_AWAY` veya "dışarıda" hedefli
     `ARMING` iken.
4. Kurallar `{"presence": "home" | "away"}` koşulunu ve
   `presence.occupancy_changed` olayını kullanabilir.

### Neden PIN'siz?

Kurmak güvenliği **artırır**, bu yüzden PIN istemek anlamsızdır. Kapatmak ise
riskli olduğu için dar tutuldu: alarm çalarken (`PENDING`/`TRIGGERED`) ya da
gece modunda (`ARMED_HOME`) otomasyon hiçbir şey yapmaz — bu durumlarda insan
PIN'i şarttır. Böylece "telefonu çalınan kişi" senaryosunda bile hırsız,
çalan bir alarmı konum sahteleyerek susturamaz.

## Sonuçlar

* ✅ "Alarmı kurmayı unuttum" sorunu ortadan kalkar; politika
  `SMARTHOME_AUTO_ARM=0` ile kapatılabilir.
* ✅ Durum makinesi kuralları (gecikmeler, geçersiz geçişler) aynen geçerlidir;
  yeni geçişler mevcut State nesneleri üzerinden yapılır.
* ⚠️ Konum bildirimi istemciye güvenir. Gerçek kurulumda geofence sinyali
  imzalı bir mobil uygulamadan gelmelidir; bu proje kapsamı dışındadır.
