# ADR-0022: Kalıcı denetim kaydı (audit trail)

* **Durum:** Kabul edildi
* **Tarih:** 2026-12-16

## Bağlam

Komut geçmişi (`CommandInvoker`) yalnızca geri alınabilir cihaz komutlarını,
bellekte tutuyordu. "Alarmı kim kapattı?", "Kuralı kim sildi?", "Misafir
yetkisi olmayan bir şeyi denedi mi?" soruları cevapsızdı; yeniden başlatmada
geçmiş kayboluyordu.

## Karar

1. **Tek geçiş noktası: `AuthorizationProxy`.** API yalnızca proxy'yi gördüğü
   için (mimari uygunluk testi, kural 5) denetim burada yapılırsa hiçbir işlem kayıttan kaçamaz.
   İzni `VIEW` olmayan her çağrı ve kendi kendine hizmet eden değiştirici
   işlemler (`set_my_presence`, `rotate_own_token`) kaydedilir.
2. **Üç sonuç:** `ok`, `denied` (yetkisiz deneme), `error` (ör. hatalı PIN).
   Ret, çağrı anında kaydedilir; böylece denenen hedef de bilinir.
3. **Gizli parametreler maskelenir** (`pin`, `token`, yedek verisi → `***`).
4. **Ayrı depo:** SQLite'ta `audit_log` tablosu. Olay akışı `VIEW` izniyle
   herkese açıktır; denetim kaydı yalnızca yöneticiye. Budama sınırları da
   ayrıdır (olaylar 50k, denetim 200k). Mevcut `SQLiteEventStore` tablo adıyla
   parametrelendi; ad yalnızca sabit bir listeden seçilir (SQL enjeksiyonu yok).
5. **CSV dışa aktarım**, `= + - @` ile başlayan hücrelerin başına `'` ekler
   (CSV/formül enjeksiyonu).

## Sonuçlar

* ✅ Desen yeniden kullanımı: Protection Proxy artık hem yetki hem denetim
  sorumluluğunu taşıyor — yeni bir katman eklemeden çapraz kesen ilgi
  (cross-cutting concern) çözüldü.
* ✅ Denetim kaydını okumak da denetlenir (gerçek uyum gereksinimlerindeki gibi).
* ⚠️ Simülatör ve kural motoru proxy'den geçmez; onların eylemleri olay
  deposunda `RuleFired` vb. olarak zaten vardır.
