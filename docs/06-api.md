# 6. REST API Rehberi

Etkileşimli belge: uygulama çalışırken **http://127.0.0.1:8000/docs**
(Swagger UI) — sağ üstteki *Authorize* düğmesine `admin-token` yazın.

## Kimlik Doğrulama

```
Authorization: Bearer <token>     # veya
X-API-Token: <token>              # veya
?token=<token>                    # (WebSocket)
```

| Token | Kullanıcı | Rol |
|---|---|---|
| `admin-token` | Ferhat | admin |
| `member-token` | Aile Üyesi | member |
| `guest-token` | Misafir | guest |

## Gözlemlenebilirlik

* Her yanıtta `X-Request-ID` (istemci gönderdiyse korunur) ve `Server-Timing` başlığı bulunur.
* Erişim günlüğü: `request_id=… method=… path=… status=… duration_ms=…` (`smarthome.access` logger'ı).
* Prometheus örnek yapılandırması:

```yaml
scrape_configs:
  - job_name: smarthome
    metrics_path: /api/metrics
    authorization: { credentials: admin-token }
    static_configs: [{ targets: ["127.0.0.1:8000"] }]
```

## Hata Biçimi

```json
{ "error": { "code": "INVALID_VALUE", "message": "'brightness' en fazla 100 olabilir" } }
```

| HTTP | Kodlar |
|---|---|
| 401 | `AUTHENTICATION_FAILED` |
| 403 | `PERMISSION_DENIED`, `INVALID_PIN` |
| 404 | `DEVICE_NOT_FOUND`, `ROOM_NOT_FOUND`, `RULE_NOT_FOUND`, `SCENE_NOT_FOUND` |
| 409 | `DEVICE_OFFLINE`, `INVALID_TRANSITION`, `NOTHING_TO_UNDO`, `NOTHING_TO_REDO` |
| 422 | `INVALID_VALUE`, `INVALID_ATTRIBUTE`, `READ_ONLY_ATTRIBUTE`, `UNKNOWN_DEVICE_TYPE`, `RULE_PARSE_ERROR` |
| 412 | `VERSION_CONFLICT` — iyimser kilitleme: cihaz siz görüntüledikten sonra değişti |
| 423 | `SECURITY_LOCKED_OUT` |
| 429 | `RATE_LIMITED` — 60 sn içinde 10 hatalı anahtar denemesi; `Retry-After` başlığı döner |

## Uç Noktalar (v1.0: 53 · v1.3 toplam: 75 işlem)

### Cihazlar & Odalar
| Metot | Yol | Açıklama | Yetki |
|---|---|---|---|
| GET | `/api/devices?room_id=&type=` | Cihazları listele | view |
| GET | `/api/devices/catalog` | Desteklenen tip/satıcılar | view |
| GET | `/api/devices/{id}` | Cihaz detayı | view |
| POST | `/api/devices` | Cihaz ekle | manage_devices |
| PATCH | `/api/devices/{id}` | Ad / oda değiştir | manage_devices |
| DELETE | `/api/devices/{id}` | Cihaz sil | manage_devices |
| POST | `/api/devices/{id}/control` | Öznitelik değiştir (geri alınabilir) | control_devices (+ security) |
| POST | `/api/devices/{id}/online` | Bağlantı kopmasını simüle et | manage_devices |
| POST | `/api/simulate/sensor` | Elle sensör olayı | manage_devices |
| GET / POST | `/api/rooms` | Odalar | view / manage_devices |
| DELETE | `/api/rooms/{id}` | Oda sil | manage_devices |
| GET | `/api/home/tree` | Ev ağacı (Composite) | view |

### Sahneler & Otomasyon
| Metot | Yol | Açıklama |
|---|---|---|
| GET / POST | `/api/scenes` | Listele / oluştur |
| POST | `/api/scenes/capture` | Mevcut durumdan sahne |
| POST | `/api/scenes/{id}/activate` | Uygula |
| POST | `/api/scenes/{id}/duplicate` | Kopyala |
| DELETE | `/api/scenes/{id}` | Sil |
| GET / POST | `/api/rules` | Listele / oluştur |
| PUT / DELETE | `/api/rules/{id}` | Güncelle / sil |
| PATCH | `/api/rules/{id}/enabled` | Aç / kapat |
| POST | `/api/rules/{id}/run` | Hemen çalıştır |
| GET | `/api/timers` | Bekleyen gecikmeli eylemler |
| GET | `/api/sun` | Bugünün gün doğumu/batımı, hava karanlık mı |
| DELETE | `/api/timers/{key}` | Zamanlayıcıyı iptal et |
| GET | `/api/rules/log` | Çalışma günlüğü |
| GET | `/api/rules/analysis` | Kural bağımlılık grafiği ve döngü analizi |

### Enerji, Güvenlik, Bildirim, Geçmiş, Kullanıcılar
| Metot | Yol |
|---|---|
| GET | `/api/energy/report`, `/api/energy/history`, `/api/energy/modes` |
| POST | `/api/energy/mode` |
| GET | `/api/security` |
| POST | `/api/security/arm`, `/api/security/disarm`, `/api/security/reset-lockout`, `/api/security/pin` |
| GET / POST | `/api/notifications` |
| POST | `/api/notifications/read` |
| GET | `/api/history`, `/api/events?topic=&device_id=&since=&limit=` (kalıcı olay deposu), `/api/events/stats` |
| POST | `/api/history/undo`, `/api/history/redo` |
| GET / POST | `/api/users` |
| DELETE | `/api/users/{id}` |
| POST | `/api/me/token` — kendi anahtarını yenile (eskisi anında geçersiz) |
| POST | `/api/users/{id}/token` — kullanıcıya yeni anahtar ver (yönetici) |
| POST | `/api/users/{id}/revoke` — hesabı anında iptal et (yönetici) |
| GET | `/api/backup` — yapılandırma yedeği (JSON, yönetici) |
| POST | `/api/backup/restore?dry_run=` — doğrula ve geri yükle (ya hep ya hiç, yönetici) |
| GET | `/api/health`, `/api/me`, `/api/dashboard` |
| GET | `/api/metrics` — Prometheus metin formatı (HTTP RED metrikleri, domain sayaçları, cihaz/enerji/alarm göstergeleri) |
| WS | `/ws?token=...` — canlı domain olayları |

## İyimser Kilitleme (v1.2)

Her cihazın bir `version` alanı vardır; kontrol edilebilir bir öznitelik
değiştikçe artar (ölçümler artırmaz). `GET /api/devices/{id}` yanıtı
`ETag: W/"7"` başlığı döner. Kontrol isteğinde `If-Match: W/"7"` başlığı
veya gövdede `"expected_version": 7` gönderilirse, cihaz bu arada başka
biri tarafından değiştirildiyse istek **412 VERSION_CONFLICT** ile
reddedilir (kayıp güncelleme / *lost update* önlenir). Başlık
gönderilmezse eski davranış (son yazan kazanır) korunur.

## Güvenli Yeniden Deneme — `Idempotency-Key` (v1.2)

Yan etkili isteklere (POST/PUT/PATCH/DELETE) `Idempotency-Key: <benzersiz-anahtar>`
eklenirse, aynı kullanıcının aynı anahtarla tekrar gönderdiği istek **10 dakika
boyunca yeniden çalıştırılmaz**; ilk yanıt `Idempotent-Replayed: true` ile döner.
Ağ kopmasından sonraki otomatik yeniden denemeler sahneyi iki kez uygulamaz,
aç/kapat işlemini geri çevirmez.

| Durum | Yanıt |
|---|---|
| Aynı anahtar, farklı gövde | 422 `IDEMPOTENCY_KEY_REUSED` |
| İlk istek hâlâ işleniyor | 409 `REQUEST_IN_PROGRESS` |
| Geçersiz anahtar biçimi | 422 `INVALID_IDEMPOTENCY_KEY` |
| İlk yanıt 5xx | Saklanmaz; yeniden deneme gerçekten çalışır |

## Örnekler

```bash
H='Authorization: Bearer admin-token'

# Işığı %40 parlaklıkta aç
curl -X POST localhost:8000/api/devices/light-salon/control -H "$H" \
     -H 'Content-Type: application/json' -d '{"attribute":"brightness","value":40}'

# Geri al
curl -X POST localhost:8000/api/history/undo -H "$H"

# Film gecesi sahnesi
curl -X POST localhost:8000/api/scenes/movie-night/activate -H "$H"

# Alarmı dışarıda modunda kur
curl -X POST localhost:8000/api/security/arm -H "$H" \
     -H 'Content-Type: application/json' -d '{"mode":"away","pin":"1234"}'

# Kural ekle: Salon 18°C altına düşerse termostatı 22°C yap
curl -X POST localhost:8000/api/rules -H "$H" -H 'Content-Type: application/json' -d '{
  "name": "Salon soğudu",
  "trigger":   {"event": "sensor.reported", "device_id": "temp-salon", "attribute": "temperature", "below": 18},
  "condition": {"not": {"security_mode": "armed_away"}},
  "actions":   [{"type": "set", "device_id": "thermo-salon", "attribute": "target_temperature", "value": 22}],
  "cooldown_seconds": 600
}'
```

## Kural Dili

| Bölüm | Biçim |
|---|---|
| **Tetikleyici** | `{"event": "<topic>", "device_id"?, "attribute"?, "value"?, "above"?, "below"?}`, `{"time": "HH:MM", "weekdays"?: [0..6]}` veya `{"sun": "sunrise" \| "sunset", "offset_minutes"?: -720..720, "weekdays"?}` (konuma göre hesaplanır) |
| **Koşul** | `{"all": [...]}`, `{"any": [...]}`, `{"not": {...}}`, `{"device": id, "attribute": a, "op": "==|!=|>|>=|<|<=", "value": v}`, `{"time_between": ["22:00", "06:00"]}`, `{"security_mode": "armed_away" \| [...]}`, `{"sun": "dark" \| "light"}`, `{"presence": "home" \| "away"}` *(v1.3)* |
| **Eylem** | `{"type": "set", device_id, attribute, value}`, `{"type": "scene", scene_id}`, `{"type": "energy_mode", mode}`, `{"type": "notify", message, title?, severity?}`, `{"type": "fade", device_id, to, duration_seconds, attribute?, curve?: "linear" \| "perceptual"}` *(v1.3)* — her eyleme isteğe bağlı `"delay_seconds": N` (0–86400) eklenebilir; kural tekrar tetiklenirse süre sıfırlanır |

**Kaydetme anında doğrulama:** Kuraldaki cihaz/öznitelik/sahne/enerji modu
referansları kontrol edilir; `set` eylemlerinin değeri tip ve aralığa göre
doğrulanır. Kurallar birbirini tetikleyerek döngü oluşturuyorsa
(`A yazar → B tetiklenir → B yazar → A tetiklenir`) kayıt `422
RULE_PARSE_ERROR` ile reddedilir ve döngü zinciri mesajda gösterilir.

Olay konuları: `device.state_changed`, `sensor.reported`,
`device.connectivity_changed`, `device.registered`, `device.removed`,
`security.mode_changed`, `security.alarm_triggered`, `scene.activated`,
`automation.rule_fired`, `energy.mode_changed`, `clock.ticked`; v1.3:
`presence.changed`, `presence.occupancy_changed`, `energy.budget_alert`.

## v1.3 Uç Noktaları

| Yöntem | Yol | İzin | Açıklama |
|---|---|---|---|
| GET | `/api/presence` | görüntüle | Hane üyeleri, kim evde, ev dolu mu |
| POST | `/api/presence/me` | hane üyesi | Kendi konumunu bildir: `{"home": false, "source": "geofence"}` |
| POST | `/api/presence/{user_id}` | yönetici | Başka bir üyenin durumunu düzelt |
| GET / PUT | `/api/vacation` | görüntüle / güvenlik yönetimi | Tatil modu ve bu akşamın ışık planı |
| POST / DELETE | `/api/devices/{id}/fade` | cihaz kontrolü | Yumuşak geçiş başlat / durdur: `{"to": 100, "duration_seconds": 900}` |
| GET | `/api/transitions` | görüntüle | Süren geçişler ve ilerlemeleri |
| GET | `/api/time-travel?at=2026-12-15T23:00` | görüntüle | Evin o andaki durumu + o andan bu yana değişenler |
| GET | `/api/audit` | yönetici | Denetim kaydı; `actor`, `action`, `outcome`, `target`, `since` filtreleri |
| GET | `/api/audit/summary`, `/api/audit.csv` | yönetici | Özet sayılar, CSV dışa aktarım |
| GET / PUT | `/api/energy/budget` | görüntüle / otomasyon yönetimi | Aylık bütçe: `{"monthly_budget": 750, "auto_eco": true}` |
| GET | `/api/plugins` | görüntüle | Yüklü eklentiler, durumları, uykudaki cihazlar |

**Katı girdi (v1.3):** İstek gövdelerinde tipler katıdır — `"100"` sayı,
`1` veya `"true"` boolean yerine geçmez (422). Tarih sorgu parametreleri
yalnızca ISO 8601 kabul eder (`?since=2026-12-16T10:00`). Ayrıntı: ADR-0024.

```bash
# Son kişi çıkınca alarm kendiliğinden kurulur
curl -X POST localhost:8000/api/presence/me -H "Authorization: Bearer admin-token" \
     -H "Content-Type: application/json" -d '{"home": false, "source": "geofence"}'

# Dün gece 23:00'te ev nasıldı?
curl "localhost:8000/api/time-travel?at=2026-12-15T23:00" -H "Authorization: Bearer admin-token"
```
