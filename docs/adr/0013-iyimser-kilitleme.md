# ADR-0013: Cihazlarda iyimser kilitleme (optimistic locking)

* **Durum:** Kabul edildi
* **Tarih:** 2026-12-14

## Bağlam

Aynı evi birden çok kişi aynı anda yönetiyor. Üye ışığı %30'da görüp
%40'a çekmek isterken yönetici az önce ışığı %90'a almış olabilir;
üyenin isteği yöneticinin değişikliğini fark etmeden ezer (*lost update*).
v1.1'deki undo çakışma tespiti yalnızca *geri almayı* koruyordu.

## Karar

* Her `Device` bir `version` taşır; **yazılabilir** bir öznitelik
  değiştikçe artar. Ölçümler (sıcaklık, priz yükü) artırmaz: aksi halde
  termostat sensör her ölçtüğünde kullanıcının isteği reddedilirdi.
* HTTP standardı izlenir: `GET` → `ETag: W/"<sürüm>"`; kontrol isteği
  `If-Match` başlığı (veya gövdede `expected_version`) taşır; uyuşmazlıkta
  **412 Precondition Failed** (`VERSION_CONFLICT`).
* Denetim `DeviceService.set_attribute` içindedir (okuma ve yazma aynı
  kritik bölümde); `redo` kullanıcının kendi işlemi olduğu için tekrar
  denetlenmez.
* Sürüm SQLite'ta saklanır; v1.1 veritabanlarına sütun otomatik eklenir.
* Başlık isteğe bağlıdır: mevcut istemciler kırılmaz. Panel her zaman
  ekranda gördüğü sürümü gönderir ve çakışmada güncel durumu yükler.

## Alternatifler

* **Kötümser kilit** (cihazı düzenlerken kilitlemek): ev ortamında
  kullanıcıyı bekletir, unutulan kilitler sorun çıkarır.
* **Son yazan kazanır**: v1.1 davranışı; sessiz veri kaybı.

## Sonuçlar

* ✅ Kayıp güncellemeler görünür hale gelir; kullanıcı güncel durumu görür.
* ⚠️ Kural ve sahneler sürüm denetimi yapmaz (otomasyonun amacı zaten en son kararı uygulamaktır).
