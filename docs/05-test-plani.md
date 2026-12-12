# 5. Test Planı ve Sonuçları

## 5.1 Strateji — Test Piramidi

```
                ▲   Uçtan uca + entegrasyon (HTTP, WS,     37 test   tests/integration/
               ▲▲▲  güvenlik, metrikler, Facade+Proxy)
              ▲▲▲▲▲ Mimari uygunluk (AST)                   9 test   tests/architecture/
            ▲▲▲▲▲▲▲▲ Birim (domain + uygulama + altyapı) 161 test   tests/unit/
```

* **Birim testleri** framework başlatmaz; domain ve uygulama katmanı bellek
  içi repository'lerle test edilir (Hexagonal mimarinin kazanımı).
* **Deterministiklik:** Saat (`clock`) ve simülatör tohumu (`seed`) enjekte
  edilir; zamana bağlı kurallar ve rastgele sensör olayları tekrar
  üretilebilir.
* **Mimari uygunluk testleri** (`tests/architecture`) katman bağımlılık
  kuralını AST analiziyle zorunlu kılar.
* **Uçtan uca testler** FastAPI `TestClient` ile gerçek HTTP ve WebSocket
  trafiği üzerinden çalışır.

## 5.2 Çalıştırma

```bash
pip install -e ".[dev]"
pytest                                   # tüm testler
pytest --cov=smarthome --cov-report=term-missing
pytest tests/unit/test_devices.py -k thermostat -v
```

## 5.3 Kapsama Özeti

| Katman | Kapsama |
|---|---|
| domain | %99 |
| application | %99 |
| infrastructure | %97 |
| api | %98 |
| **Toplam** | **%98** (207 test, ~2 sn) |

Ek kalite kapıları (CI): `ruff check`, `ruff format --check`, `mypy` (hatasız).

## 5.4 Test Senaryoları (seçme)

| ID | Senaryo | Beklenen | Test |
|---|---|---|---|
| T-01 | Işık parlaklığı 101 yapılır | `InvalidValueError` / HTTP 422 | `test_invalid_brightness`, `test_device_endpoints` |
| T-02 | Sensör değeri API'den yazılmaya çalışılır | `ReadOnlyAttributeError` / HTTP 422 | `test_sensor_attributes_are_read_only_but_reportable` |
| T-03 | Çevrimdışı termostata mod gönderilir | HTTP 409 | `test_device_management` |
| T-04 | Parlaklık 30 → 80 → geri al | 30'a döner | `test_undo_restores_exact_previous_value` |
| T-05 | Makroda 2. komut hatalı | 1. komut geri alınır | `test_macro_is_atomic` |
| T-06 | Sahnede bir lamba çevrimdışı | Diğerleri uygulanır, hata raporlanır | `test_offline_device_does_not_break_scene` |
| T-07 | Gece 23:00'te girişte hareket | Giriş ışığı %25 açılır | `test_night_entry_rule_end_to_end` |
| T-08 | Öğlen hareket / alarm dışarıda modunda | Kural çalışmaz | `test_condition_blocks` |
| T-09 | Bekleme süresi içinde ikinci tetiklenme | Kural çalışmaz | `test_disabled_rule_and_cooldown` |
| T-10 | Birbirini tetikleyen sonsuz olay döngüsü | `max_cascade`'de durur | `test_cascade_limit_breaks_infinite_loops` |
| T-11 | Dışarıda modunda salonda hareket | TRIGGERED, panik sahnesi, SMS | `test_security_flow_with_panic_scene` |
| T-12 | Devre dışıyken duman | TRIGGERED, kapı kilidi açılır | `test_notifications_users_dashboard` |
| T-13 | 3 hatalı PIN | Kilitlenme, HTTP 423, yönetici açar | `test_wrong_pin_lockout`, `test_security_flow` |
| T-14 | Misafir kapı kilidini açmaya çalışır | HTTP 403 | `test_guest_can_control_lights_but_not_locks` |
| T-15 | Gece 02:00'de INFO bildirim | Yalnızca uygulama içi kutuya düşer | `test_quiet_hours_stop_chain_for_low_severity` |
| T-16 | Lumi lambası %50 | SDK'ya luminance=127 gider | `test_lumi_translates_to_vendor_protocol` |
| T-17 | ThermoCo hedef 25°C | Buluta 77°F gider | `test_thermoco_converts_units` |
| T-18 | SQLite'a yaz, yeni bağlantıyla oku | Aynı veri, doğru alt sınıf, Identity Map | `test_repositories_persist_across_connections` |
| T-19 | Termostat hedef etrafında salınım | Ölü bant içinde çalışmaz | `test_hysteresis_prevents_flapping` |
| T-20 | WebSocket'e bağlı istemci varken cihaz değişir | Olay anında iletilir | `test_websocket_streams_events` |
| T-21 | Kullanıcı tanımlı enerji stratejisi kaydedilir | Kod değişmeden çalışır (OCP) | `test_custom_strategy_open_closed` |
| T-22 | Misafir "geri al" der, son işlem yöneticinin | 409, yöneticinin işlemi korunur | `test_undo_is_per_user` |
| T-23 | Geri alınacak değer bu arada değişmiş | `UNDO_CONFLICT`, yığın bozulmaz | `test_undo_conflict_is_detected` |
| T-24 | Dışarıda kurulu, kapı açılır, 10 sn içinde PIN | Alarm çalmaz | `test_entry_delay_disarm_in_time_prevents_alarm` |
| T-25 | Girişte hareket, 100 sn sonra yine hareket | Kapatma zamanlayıcısı sıfırlanır | `test_motion_light_turns_off_after_inactivity_and_retrigger_extends` |
| T-26 | A→B→A tetikleyen iki kural | 422, döngü zinciri mesajda | `test_two_rule_cycle_is_rejected` |
| T-27 | 1000 W yük 1 saat | 1.0 kWh ölçülür | `test_integrates_power_over_time` |
| T-28 | 10 hatalı anahtar denemesi | 429 + Retry-After | `test_brute_force_gets_429_with_retry_after` |
| T-29 | v1.0 düz metin anahtarlı SQLite açılır | Otomatik hash göçü | `test_sqlite_v1_plaintext_tokens_are_migrated` |
| T-30 | application'a `import sqlite3` eklenir | Mimari testi CI'ı kırar | `test_application_depends_only_on_domain` |

## 5.5 Sürekli Entegrasyon

Her `push` ve `pull request`'te GitHub Actions; önce lint işi (ruff, mypy),
sonra Python 3.11, 3.12 ve 3.13 üzerinde testleri ve kapsama raporunu çalıştırır
(`.github/workflows/ci.yml`).
