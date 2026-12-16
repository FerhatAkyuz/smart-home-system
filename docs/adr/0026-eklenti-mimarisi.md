# ADR-0026: Eklenti mimarisi (entry points) ve açık uçlu cihaz türü

* **Durum:** Kabul edildi
* **Tarih:** 2026-12-16

## Bağlam

Factory + Registry deseni (`docs/03-tasarim-desenleri.md`) yeni satıcı adaptörü eklemeyi
kolaylaştırıyordu, ama **yeni bir cihaz türü** eklemek hâlâ çekirdeği
değiştirmeyi gerektiriyordu: `DeviceType` kapalı bir `Enum`'du ve fabrika her
türü `DeviceType(x)` ile doğruluyordu. Açık/Kapalı ilkesi yalnızca yarı
uygulanmıştı.

## Karar

1. **Açık uçlu tür:** `DeviceKind(str, Enum)` üyesiz bir tabandır;
   `DeviceType` ondan türer. Eklentiler kendi `DeviceKind` alt sınıflarını
   tanımlar. Çekirdekteki 51 `d.type.value` / `d.type == DeviceType.X`
   kullanımı değişmeden çalışır (Liskov).
2. **Keşif:** Python paketleme standardı entry point'ler
   (`smarthome.plugins` grubu). Geliştirme için `SMARTHOME_PLUGINS`.
3. **Dar arayüz:** eklenti yalnızca `PluginRegistrar.register_device_type`
   görür; depolara, olay yoluna, ayarlara erişim verilmez.
4. **Güvenlik kuralları:**
   * `SMARTHOME_PLUGIN_API` sürüm sözleşmesi — uyumsuz eklenti yüklenmez;
   * atomik kayıt — `register` hata verirse hiçbir tür eklenmez;
   * yerleşik türler ezilemez, aynı tür iki kez kaydedilemez;
   * hata izolasyonu — bozuk eklenti açılışı engellemez, `/api/plugins`'te görünür.
5. **Veri kaybı yok:** eklenti kaldırılınca SQLite'taki cihaz satırı silinmez,
   "uykuda" listelenir; eklenti geri kurulunca durumuyla döner. (Önceden
   bilinmeyen tür açılışı çökertirdi.)
6. Arayüz, bilinmeyen türler için katalogdaki `AttributeSpec`'lerden genel
   bir kart üretir — eklenti yazarı JavaScript yazmak zorunda değildir.

## Örnek

`examples/plugins/smarthome-air-purifier`: 50 satırlık paket, çekirdekte sıfır
değişiklikle `air_purifier` türünü ekler (fan kademesi, PM2.5, filtre ömrü).

## Sonuçlar

* ✅ Yeni tür = yeni paket; çekirdek kod incelemesi gerekmez.
* ✅ Eklentinin öznitelik sınırları çekirdeğin doğrulamasından geçer
  (fan_speed=9 → 422); kurallar, sahneler, zamanda yolculuk otomatik çalışır.
* ⚠️ Eklentiler aynı süreçte, aynı yetkiyle çalışır (kum havuzu yok).
  Yalnızca güvenilen paketler kurulmalıdır; bu, tedarik zinciri
  denetimiyle (ADR-0027) birlikte ele alınır.
