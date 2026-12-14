# ADR-0014: Idempotency-Key ile güvenli yeniden deneme

* **Durum:** Kabul edildi
* **Tarih:** 2026-12-14

## Bağlam

Ev içi Wi-Fi ve mobil ağlarda yanıt kaybolabilir. İstemci "yanıt gelmedi"
diye isteği tekrar gönderdiğinde sunucu işlemi **iki kez** yapıyordu:
sahne iki kez uygulanıyor, geri alma yığınına iki kayıt düşüyor, bildirim
iki kez gidiyordu. `toggle` gibi işlemlerde sonuç tersine dönebilir.

## Karar

* IETF *Idempotency-Key* taslağı ve Stripe API'sindeki modeli izleyen bir
  HTTP middleware (`api/idempotency.py`): yalnızca istemci başlığı
  gönderdiğinde ve yalnızca yan etkili metotlarda devreye girer.
* Anahtar kapsamı: **kullanıcı (erişim anahtarı özeti) + metot + yol + anahtar**;
  farklı kullanıcılar çakışmaz.
* İstek gövdesinin SHA-256 özeti saklanır; aynı anahtar farklı gövdeyle
  gelirse 422 (istemci hatası, sessizce yanlış yanıt döndürülmez).
* Yanıt 10 dk / 2000 kayıt LRU önbellekte tutulur; 5xx saklanmaz.
* Middleware güvenlik başlıklarının **içinde** çalışır: tekrar oynatılan
  yanıtlar da güvenlik başlıklarını ve `X-Request-ID`'yi alır.
* Bu kaygı bir sunum katmanı sorunudur; domain ve uygulama katmanı değişmedi.

## Sonuçlar

* ✅ İstemciler zaman aşımında güvenle yeniden deneyebilir.
* ⚠️ Önbellek süreç içidir; çok sunuculu dağıtımda paylaşılan depoya taşınmalı.
