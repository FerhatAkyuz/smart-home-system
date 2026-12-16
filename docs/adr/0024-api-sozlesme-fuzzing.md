# ADR-0024: API sözleşme fuzzing'i (Schemathesis)

* **Durum:** Kabul edildi
* **Tarih:** 2026-12-16

## Bağlam

Entegrasyon testleri API'yi yazarın aklına gelen girdilerle deniyordu.
OpenAPI şeması (FastAPI'nin ürettiği) ise API'nin **sözleşmesi**dir; şemanın
söylediği ile sunucunun yaptığı arasındaki farklar istemcileri kırar ve
saldırı yüzeyi oluşturur.

## Karar

`tests/fuzz/` altında Schemathesis ile şemadaki **her işlem** için:

| Mod | Üretilen girdi | Kontrol |
|---|---|---|
| Pozitif | Şemaya uyan rastgele | `not_a_server_error` — asla 5xx |
| Negatif | Şemayı bilerek ihlal eden | `not_a_server_error` + `negative_data_rejection` — 4xx ile reddet |

* Her işlem taze bir uygulama örneğiyle test edilir; önceki örneklerin
  tetiklediği hız sınırı veya PIN kilidi sonraki işlemi maskelemez.
* Normal test koşusunda işlem başına 8 örnek (~15 sn); CI'daki ayrı `fuzz`
  işinde 50 örnek (~4000 istek).
* Yalnızca serbest metin yol parametresi olan işlemler negatif modda
  atlanır (ihlal edilecek kısıt yok).

## Bulunan sözleşme ihlalleri

1. **Tarih parametreleri sayı kabul ediyordu.** `?since=1734300000` 200 dönüyordu;
   Pydantic sayıyı Unix zamanı sayıyor, şema ise `date-time` diyor.
   → `IsoDateTime` tipi sayısal girdiyi reddeder.
2. **Boolean alanlar 1/0 ve "true" kabul ediyordu** (`{"home": 1}`).
   → İstek DTO'larında `StrictBool`.

İkisi de 5xx değildi — klasik testlerin asla yakalayamayacağı, ancak
istemcilerin belgelenmemiş davranışa bağımlı hale gelmesine yol açan
gevşekliklerdi. Her biri için ayrıca açık regresyon testi yazıldı.

## Sonuçlar

* ✅ Yeni bir uç nokta eklendiğinde fuzz kapsamına otomatik girer.
* ⚠️ Yanıt şeması uyumu (`response_schema_conformance`) henüz denetlenmiyor:
  uç noktaların çoğu `response_model` tanımlamıyor. Sonraki adım.
