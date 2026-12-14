# ADR-0016: Erişim anahtarı yaşam döngüsü (süre, yenileme, iptal)

* **Durum:** Kabul edildi — ADR-0009'u tamamlar
* **Tarih:** 2026-12-14

## Bağlam

v1.1'de anahtarlar hash'lendi, ama **sonsuza kadar** geçerliydi. Telefonu
kaybolan bir aile üyesinin anahtarını iptal etmenin, sızan bir anahtarı
değiştirmenin tek yolu kullanıcıyı silmekti.

## Karar

* `User.token_expires_at`: yeni anahtarlar `SMARTHOME_TOKEN_TTL_DAYS`
  (90 gün) sonra geçersizleşir. `0` süresiz demektir. Demo hesapları
  bilinçli olarak süresizdir.
* `User.issue_token()`: yeni anahtar üretir, eskisini **anında** geçersiz
  kılar (hash değişir), süreyi baştan başlatır. Düz metin yalnızca bu
  yanıtta bir kez döner.
* `User.revoke()`: hesabı devre dışı bırakır ve hash'i tahmin edilemez bir
  değerle ezer; yönetici yeni anahtar verene kadar giriş yapılamaz.
* Kurallar domain'de (`check_active`), saat facade'a enjekte edilir → süre
  sonu testleri anında çalışır.
* Uç noktalar: `/api/me/token` (herkes kendi anahtarı için; yol kullanıcı
  kimliğini istemciden almaz), `/api/users/{id}/token` ve `/revoke` (yönetici).
  Yönetici kendi hesabını iptal edemez (kilitlenme önlemi).
* SQLite: `token_expires_at`, `disabled` sütunları; eski veritabanlarına
  otomatik eklenir.

## Sonuçlar

* ✅ Kayıp cihaz → tek tıkla iptal; sızmış anahtar → yenileme.
* ⚠️ Yenileme, aynı anahtarı kullanan diğer cihazları da çıkış yaptırır
  (tek anahtar / kullanıcı modeli). Cihaz başına anahtar gelecekte eklenebilir.
