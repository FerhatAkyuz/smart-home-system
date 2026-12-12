# ADR-0009: Erişim anahtarlarının hash'lenmesi ve HTTP sertleştirme

* **Durum:** Kabul edildi
* **Tarih:** 2026-12-13

## Bağlam

v1.0'da kullanıcı anahtarları veritabanında **düz metin** saklanıyordu;
veritabanı dosyasını okuyan herkes yönetici olabilirdi. Hatalı anahtar
denemelerine sınır yoktu ve yanıtlarda tarayıcı güvenlik başlıkları yoktu.

## Karar

1. **Anahtar hash'leme:** `User.token_hash` = SHA-256(anahtar). Düz metin
   yalnızca oluşturulduğu yanıtta bir kez döner (GitHub kişisel erişim
   anahtarları gibi). Anahtarlar `secrets.token_urlsafe(24)` ile üretilir
   (192 bit) → tuzsuz hızlı hash yeterlidir; düşük entropili parolalar
   için gereken bcrypt/argon2 burada gereksiz maliyettir.
2. **Göç:** v1.0 SQLite dosyalarındaki `token` sütunu açılışta otomatik
   hash'lenip `token_hash` olarak yeniden adlandırılır.
3. **Hız sınırı:** İstemci (IP) başına 60 sn'de 10 hatalı deneme →
   `429 RATE_LIMITED` + `Retry-After`. HTTP ve WebSocket ortak.
4. **Başlıklar:** `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy`,
   `Permissions-Policy` ve panel için sıkı **CSP** (`script-src 'self'`).
   Swagger UI CDN kullandığından `/docs` CSP'den muaftır.
5. Sunucu ağa açılıp varsayılan anahtar/PIN kullanılıyorsa açılışta uyarı.

## Sonuçlar

* ✅ Veritabanı sızıntısı anahtar sızıntısı demek değildir.
* ⚠️ Hız sınırı bellek içidir ve süreç başınadır; çok sunuculu kurulumda
  paylaşılan bir depoya (Redis) taşınmalıdır.
* ⚠️ Demo anahtarları (`admin-token` vb.) bilinçli olarak tahmin
  edilebilirdir; gerçek kurulumda ortam değişkenleriyle değiştirilmelidir.
