# ADR-0002: Süreç içi, senkron ve kuyruk tabanlı EventBus

* **Durum:** Kabul edildi
* **Tarih:** 2026-12-13

## Bağlam

Sensör olayları güvenlik sistemi, kural motoru, bildirimler, olay günlüğü
ve WebSocket istemcileri tarafından dinlenmeli. Kurallar yeni olaylar
üretebilir (kaskad). Olası seçenekler: harici mesaj aracısı (MQTT,
RabbitMQ), asyncio tabanlı asenkron veri yolu veya süreç içi senkron
veri yolu.

## Karar

Süreç içi **senkron** bir EventBus kullanıyoruz; ancak yayınlama
**kuyruk tabanlı** (iç içe yayınlanan olaylar mevcut dağıtım bittikten sonra
işlenir). Abone hataları izole edilir, bir yayın zincirinde en fazla
`max_cascade` (500) olay işlenir.

## Gerekçe

* Tek süreçli bir ev sunucusu için harici aracı operasyonel yük getirir.
* Senkron dağıtım testleri deterministik yapar (`await` / zamanlama yok).
* Saf özyinelemeli dağıtım derin yığınlara ve sezgisel olmayan sıralamaya
  yol açar (A işleyicisi bitmeden B olayı işlenir); kuyruk bunu önler.
* Kullanıcı tanımlı kurallar birbirini tetikleyerek döngü oluşturabilir;
  kaskad sınırı sistemi korur.

## Sonuçlar

* ✅ Basit, hızlı, test edilebilir.
* ⚠️ Yavaş bir abone tüm yayını bekletir → Ağ G/Ç yapan aboneler (WebSocket)
  yalnızca `asyncio.Queue`'ya bırakır, gönderimi ayrı görev yapar.
* 🔄 Çok süreçli ölçeklemeye geçilirse `EventBus` arayüzü korunarak MQTT
  adaptörüyle değiştirilebilir.
