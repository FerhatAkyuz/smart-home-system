# ADR-0010: Kalıcı olay deposu (EventStore portu)

* **Durum:** Kabul edildi
* **Tarih:** 2026-12-13

## Bağlam

Olay geçmişi 500 elemanlı bir bellek arabelleğindeydi. Yeniden başlatmada
"dün gece ön kapı kaç kez açıldı?", "alarm neden çaldı?" gibi soruların
cevabı kayboluyordu. Ayrıca `EventLog` depolama ayrıntısını kendisi
biliyordu (port yoktu).

## Karar

* Uygulama katmanına `EventStore` portu eklendi: `append`, `query(topic_prefix,
  device_id, since, limit)`, `count`, `count_by_topic`.
* İki adaptör: `InMemoryEventStore` (halka arabellek) ve `SQLiteEventStore`
  (indeksli `events` tablosu, 50.000 satır saklama + budama).
* Her iki adaptör **aynı sözleşme testlerinden** geçer (`pytest` parametreli
  fikstür) → Liskov yerine geçebilirliği otomatik doğrulanır.
* Konu öneki `LIKE` yerine `substr` ile eşlenir; `_`/`%` joker sorunları yok.

## Alternatifler

* **Tam Event Sourcing** (durumu olaylardan yeniden kurmak): çok daha güçlü
  ama ders kapsamı için gereksiz karmaşıklık; burada olaylar denetim/geçmiş
  amaçlıdır, gerçeğin kaynağı repository'lerdir.

## Sonuçlar

* ✅ `GET /api/events?device_id=contact-front&since=...` yeniden başlatmadan sonra da çalışır.
* ⚠️ Sensör olayları sık olduğundan saklama sınırı bilinçli tutuldu.
