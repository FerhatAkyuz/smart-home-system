# 5. Test Planı ve Sonuçları

## 5.1 Strateji — Test Piramidi

```
                  ▲    Tarayıcı (Playwright + axe-core)        16 test   tests/e2e/
                 ▲▲▲   Performans gerileme                      6 test   tests/performance/
                ▲▲▲▲   API sözleşme fuzzing'i (Schemathesis)  122 test   tests/fuzz/
               ▲▲▲▲▲   Uçtan uca + entegrasyon                114 test   tests/integration/
              ▲▲▲▲▲▲   Özellik tabanlı (Hypothesis)            12 test   tests/property/
             ▲▲▲▲▲▲▲   Mimari + tedarik zinciri uygunluk       14 test   tests/architecture/
           ▲▲▲▲▲▲▲▲▲▲  Birim                                  275 test   tests/unit/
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
* **Sözleşme fuzzing'i (v1.3)** OpenAPI şemasındaki her işleme şemaya uyan
  ve şemayı bilerek ihlal eden girdiler gönderir (ADR-0024).
* **Erişilebilirlik (v1.3)** her sayfada axe-core ile WCAG 2.1 AA taraması ve
  yalnızca klavyeyle gezinme senaryoları (ADR-0025).
* **Saat dilimi bağımsızlığı (v1.3):** CI matrisi testleri UTC ve UTC+14'te
  koşar; güneşe bağlı testler konumun saat dilimini açıkça sabitler.

## 5.2 Çalıştırma

```bash
pip install -e ".[dev]"
pytest                                   # tüm testler
pytest --cov=smarthome --cov-report=term-missing
pytest tests/unit/test_devices.py -k thermostat -v
SMARTHOME_FUZZ_EXAMPLES=50 pytest tests/fuzz -o addopts=""   # = make fuzz
TZ=Pacific/Kiritimati pytest                                 # saat dilimi bağımsızlığı
```

## 5.3 Kapsama Özeti

| Katman | Kapsama |
|---|---|
| domain | %99 |
| application | %99 |
| infrastructure | %97 |
| api | %98 |
| **Toplam** | **%98** (559 test; 548 geçti, 11 negatif-mod fuzz testi şeması ihlal edilemediği için atlandı) |

Ek kalite kapıları (CI): `ruff check`, `ruff format --check`, `mypy` (hatasız), ayrı e2e işi (Playwright + axe-core), ayrı fuzz işi, `supply-chain` işi (pip-audit + SBOM).

**Özellik tabanlı testlerin bulduğu hatalar (v1.2):** açık ama %0 lamba; geri almanın cihaz kancası yan etkisini geri almaması; geri almanın kendi yan etkisinden doğan sahte çakışma. Ayrıntı: ADR-0017.

**v1.3'te testlerin bulduğu hatalar:**

| Test türü | Bulunan hata |
|---|---|
| Birim (bütçe) | Gece yarısını aşan enerji ölçüm aralığının tamamı yeni güne yazılıyordu |
| Fuzz (negatif mod) | Tarih parametreleri Unix zamanı sayısını, boolean alanlar `1`/`"true"`'yu, sayısal alanlar `"100"` metnini kabul ediyordu |
| axe-core + klavye | 38 WCAG ihlali; menü klavyeyle hiç kullanılamıyordu |
| Entegrasyon (eklenti) | Türü bilinmeyen SQLite cihazı açılışı çökertiyordu |
| Elle tarayıcı denemesi | Bütçe kutusu `step=10` yüzünden 750 gibi tutarları reddediyordu |
| CI (UTC) | Güneşe bağlı testler makinenin saat dilimine bağımlıydı |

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
| T-31 | Sensör 180 sn sessiz kalır | Çevrimdışı + sağlık uyarısı | `test_silent_sensor_goes_offline_and_recovers_on_report` |
| T-32 | "2 dk sonra kapat" beklerken sunucu kapanır | Açılışta zamanlayıcı geri yüklenir, ışık kapanır | `test_rule_timer_survives_restart_with_sqlite` |
| T-33 | 14 Aralık İstanbul gün batımı | 17:36 (±2 dk) | `test_matches_reference_times` |
| T-34 | Eski ETag ile kontrol | 412 VERSION_CONFLICT, değer korunur | `test_etag_and_if_match_flow` |
| T-35 | Aynı Idempotency-Key ile sahne iki kez | Bir kez çalışır, ikinci yanıt tekrar oynatılır | `test_retried_scene_activation_runs_once` |
| T-36 | Hatalı yedek geri yüklenir | 422, mevcut ev değişmez | `test_invalid_backup_is_rejected_and_home_is_untouched` |
| T-37 | Süresi dolmuş anahtar | 401 | `test_new_tokens_expire` |
| T-38 | Rastgele komut dizisi tamamen geri alınır | Cihaz başlangıç durumuna döner (Hypothesis) | `test_undoing_everything_restores_initial_state` |
| T-39 | 500 kuralla sensör olayı | p95 < 5 ms | `test_rule_engine_scales_with_relevant_rules_not_all_rules` |
| T-40 | Görsel oluşturucuyla kural kaydı (tarayıcı) | Sunucudaki kural beklenen JSON | `test_builder_creates_sensor_rule_with_conditions_and_delay` |
| T-41 | Son kişi evden çıkar | Alarm PIN'siz ARMED_AWAY'e geçer (çıkış gecikmesine uyarak) | `test_everyone_leaving_arms_alarm_and_arrival_disarms` |
| T-42 | Alarm çalarken biri eve gelir | Alarm susmaz, PIN gerekir | `test_arrival_does_not_silence_a_ringing_alarm` |
| T-43 | Tatil planı: rastgele gün/pencere | Pencere dışına taşmaz, çakışmaz, ev asla tamamen karanlık değil (Hypothesis) | `test_vacation_plan_is_inside_window_and_never_overlaps` |
| T-44 | Tatil modunda elle yakılan ışık | Plan bitince söndürülmez | `test_manual_light_is_never_switched_off` |
| T-45 | Uyandırma kuralı 06:45 | Yatak odası ışığı %1'den 15 dk'da %100'e çıkar | `test_seeded_wake_up_rule_fades_bedroom_light` |
| T-46 | Geçiş sırasında kullanıcı ışığı kısar | Geçiş iptal edilir, kullanıcının değeri korunur | `test_manual_change_cancels` |
| T-47 | Rastgele komut dizisinde her ara an | Zamanda yolculuk o anı birebir kurar (Hypothesis) | `test_property_every_past_snapshot_is_recovered` |
| T-48 | Budanmış geçmişe yolculuk | Sonuç `complete: false` + açıklama | `test_incomplete_when_history_was_pruned` |
| T-49 | Misafir kural silmeye çalışır | 403 ve denetim kaydında hedefiyle birlikte `denied` | `test_actions_are_logged_with_actor_and_outcome` |
| T-50 | PIN içeren işlem denetlenir | Kayıtta PIN `***` | `test_proxy_records_success_denial_and_error` |
| T-51 | Tahmin bütçeyi aşacak | Gerçek aşımdan önce `warning`, ayda bir kez bildirim | `test_alert_once_per_level_and_auto_eco` |
| T-52 | Şemaya uyan rastgele istek (75 işlem) | Asla 5xx | `test_valid_input_never_causes_server_error` |
| T-53 | Şemayı ihlal eden istek | 4xx ile reddedilir | `test_invalid_input_is_rejected` |
| T-54 | 10 sayfada axe-core taraması | Sıfır WCAG 2.1 AA ihlali | `test_every_view_has_no_wcag_violations` |
| T-55 | Yalnızca klavyeyle menüde gezinme | Tab + Enter ile sayfa açılır, odak başlığa geçer | `test_menu_is_reachable_and_usable_with_keyboard_only` |
| T-56 | Yarıda patlayan eklenti | Hiçbir tür kaydedilmez, diğer eklentiler çalışır | `test_registration_is_atomic`, `test_bad_plugins_are_isolated` |
| T-57 | Eklenti kaldırılır, sonra geri kurulur | Cihaz uykuya geçer, sonra durumuyla döner | `test_removed_plugin_leaves_device_dormant_not_crashing` |
| T-58 | Kilit dosyası ↔ pyproject.toml | Her bağımlılık kilitli, hash'li, kısıtı karşılıyor | `test_every_runtime_dependency_is_pinned_and_satisfies_pyproject` |

## 5.5 Sürekli Entegrasyon

Her `push` ve `pull request`'te GitHub Actions (`.github/workflows/ci.yml`):

| İş | Ne yapar? |
|---|---|
| `lint` | ruff check, ruff format --check, mypy |
| `test` | Python 3.11 / 3.12 / 3.13 × UTC, ayrıca 3.13 × UTC+14; kapsama ≥ %90 |
| `fuzz` | İşlem başına 50 örnekle Schemathesis (≈ 4000 istek) |
| `supply-chain` | pip-audit (çalışma + geliştirme), CycloneDX SBOM artefaktı |
| `e2e` | Playwright: kural oluşturucu + erişilebilirlik (axe-core) |
| `docker` | İmaj derleme (hash doğrulamalı kurulum) + sağlık kontrolü |
