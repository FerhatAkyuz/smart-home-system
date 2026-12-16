# 1. Yazılım Gereksinimleri Belirtimi (SRS)

> IEEE 830 / ISO/IEC/IEEE 29148 yapısından uyarlanmıştır.

## 1.1 Amaç

Bu belge, **Akıllı Ev Otomasyon Sistemi**'nin işlevsel ve işlevsel olmayan
gereksinimlerini tanımlar. Sistem; bir evdeki ışık, termostat, kilit, priz,
kamera, panjur ve sensörlerin tek bir merkezden izlenmesini, kontrol
edilmesini, kurallarla otomatikleştirilmesini ve güvenliğinin sağlanmasını
amaçlar.

## 1.2 Kapsam

| Kapsam içi | Kapsam dışı |
|---|---|
| Cihaz yönetimi ve kontrolü (10 cihaz tipi) | Gerçek Zigbee / Z-Wave / MQTT donanım sürücüleri |
| Oda / kat hiyerarşisi | Mobil uygulama (yalnızca duyarlı web arayüzü) |
| Sahneler, otomasyon kuralları, zamanlayıcı | Sesli asistan entegrasyonu |
| Alarm / güvenlik sistemi | Gerçek SMS / e-posta sağlayıcısı (simüle edilir) |
| Enerji izleme ve tasarruf modları | Çoklu ev (multi-tenant) desteği |
| Rol tabanlı erişim denetimi (RBAC) | OAuth / SSO |
| REST API + canlı WebSocket akışı + web paneli | |
| Fiziksel ortam simülatörü | |

## 1.3 Paydaşlar ve Aktörler

| Aktör | Açıklama | Rol |
|---|---|---|
| **Ev Sahibi** | Sistemi kuran ve yöneten kişi | `admin` |
| **Aile Üyesi** | Günlük kullanıcı; kilit/kamera dahil kontrol eder, kural yazar | `member` |
| **Misafir** | Sınırlı süreli kullanıcı; yalnızca ışık/priz gibi cihazları kontrol eder | `guest` |
| **Sensörler** | Ortamdan veri gönderen dış sistem (simülatör) | sistem aktörü |
| **Zamanlayıcı** | Her dakika saat olayı üreten dış sistem | sistem aktörü |
| **Bildirim Sağlayıcıları** | Push / e-posta / SMS kanalları | dış sistem |

### Yetki matrisi

| İzin | admin | member | guest |
|---|:-:|:-:|:-:|
| Görüntüleme (`view`) | ✅ | ✅ | ✅ |
| Cihaz kontrolü (`control_devices`) | ✅ | ✅ | ✅ |
| Kilit / kamera kontrolü (`control_security_devices`) | ✅ | ✅ | ❌ |
| Alarm kurma / kapatma (`manage_security`) | ✅ | ✅ | ❌ |
| Sahne / kural yönetimi (`manage_automations`) | ✅ | ✅ | ❌ |
| Cihaz / oda ekleme-silme (`manage_devices`) | ✅ | ❌ | ❌ |
| Kullanıcı yönetimi (`manage_users`) | ✅ | ❌ | ❌ |

## 1.4 Kullanım Senaryoları

```mermaid
flowchart LR
    subgraph Aktörler
        A([👑 Ev Sahibi])
        M([👪 Aile Üyesi])
        G([🧳 Misafir])
        S([📡 Sensör])
        Z([⏰ Zamanlayıcı])
    end
    subgraph Sistem["Akıllı Ev Sistemi"]
        UC1(UC-01 Cihaz kontrol et)
        UC2(UC-02 İşlemi geri al / yinele)
        UC3(UC-03 Sahne uygula)
        UC4(UC-04 Sahne oluştur / kopyala)
        UC5(UC-05 Otomasyon kuralı tanımla)
        UC6(UC-06 Alarmı kur / kapat)
        UC7(UC-07 Enerji modunu değiştir)
        UC8(UC-08 Enerji raporu görüntüle)
        UC9(UC-09 Cihaz / oda ekle)
        UC10(UC-10 Kullanıcı yönet)
        UC11(UC-11 Sensör verisi bildir)
        UC12(UC-12 Kuralı tetikle)
        UC13(UC-13 Bildirim al)
    end
    G --> UC1 & UC3 & UC8
    M --> UC1 & UC2 & UC3 & UC4 & UC5 & UC6 & UC7 & UC8 & UC13
    A --> UC9 & UC10
    A -. kalıtım .-> M
    M -. kalıtım .-> G
    S --> UC11
    Z --> UC12
    UC11 -. include .-> UC12
    UC12 -. extend .-> UC13
```

### UC-01 Cihaz Kontrol Et

| Alan | Açıklama |
|---|---|
| **Aktör** | Misafir, Aile Üyesi, Ev Sahibi |
| **Ön koşul** | Kullanıcı kimliği doğrulanmış, cihaz çevrimiçi |
| **Ana akış** | 1. Kullanıcı cihazı ve özniteliği (ör. `brightness=40`) seçer. 2. Sistem yetkiyi denetler. 3. Sistem değeri doğrular. 4. Komut çalıştırılır ve geçmişe yazılır. 5. `device.state_changed` olayı yayınlanır. 6. Tüm açık paneller anında güncellenir. |
| **Alternatif akış** | 2a. Misafir kilit/kamera kontrol etmeye çalışırsa → `403 PERMISSION_DENIED`. 3a. Değer aralık dışıysa → `422 INVALID_VALUE`. 3b. Öznitelik salt-okunursa → `422 READ_ONLY_ATTRIBUTE`. 1a. Cihaz çevrimdışıysa → `409 DEVICE_OFFLINE`. |
| **Son koşul** | Cihaz durumu güncel, işlem geri alınabilir. |

### UC-06 Alarmı Kur / Kapat

| Alan | Açıklama |
|---|---|
| **Aktör** | Aile Üyesi, Ev Sahibi |
| **Ana akış** | 1. Kullanıcı modu (evde/dışarıda) ve PIN'i girer. 2. PIN doğrulanır. 3. Durum makinesi geçişi yapılır. 4. `security.mode_changed` yayınlanır, bildirim oluşur. |
| **Alternatif akış** | 2a. Hatalı PIN → `403`; 3 hatalı denemede sistem kilitlenir (`423`) ve uyarı bildirimi gider; kilidi yalnızca yönetici açar. 3a. Alarm çalarken kurulmaya çalışılırsa → `409 INVALID_TRANSITION`. |

### UC-12 Kuralı Tetikle (sistem)

| Alan | Açıklama |
|---|---|
| **Aktör** | Sensör, Zamanlayıcı (dolaylı) |
| **Ana akış** | 1. Bir domain olayı yayınlanır. 2. Kural motoru tetikleyicisi eşleşen etkin kuralları bulur. 3. Bekleme süresi dolmuş mu kontrol edilir. 4. Koşul ağacı değerlendirilir. 5. Eylemler sırayla çalıştırılır. 6. `automation.rule_fired` yayınlanır. |
| **Alternatif akış** | 5a. Bir eylem başarısız olursa diğerleri çalışmaya devam eder, hata kural günlüğüne yazılır. |

## 1.5 İşlevsel Gereksinimler

| Kimlik | Gereksinim | Öncelik | Doğrulayan test |
|---|---|---|---|
| FR-01 | Sistem 10 cihaz tipini (ışık, termostat, kilit, priz, kamera, panjur, hareket/sıcaklık/duman/kontak sensörü) desteklemelidir. | Yüksek | `test_devices.py` |
| FR-02 | Her cihaz özniteliği tip, aralık ve seçenek kısıtlarıyla doğrulanmalıdır. | Yüksek | `TestLight::test_invalid_brightness` |
| FR-03 | Sensör değerleri kullanıcı tarafından yazılamamalıdır. | Yüksek | `TestSensors` |
| FR-04 | Çevrimdışı cihazlara komut gönderilememelidir. | Orta | `test_offline_device_rejects_commands` |
| FR-05 | Cihazlar oda ve katlara atanabilmeli; ev hiyerarşik ağaç olarak sunulmalıdır. | Orta | `TestComposite` |
| FR-06 | Kullanıcı son işlemleri geri alabilmeli ve yineleyebilmelidir. | Yüksek | `TestCommands` |
| FR-07 | Birden çok cihaz ayarı tek bir sahne olarak kaydedilip uygulanabilmelidir. | Yüksek | `TestSceneService` |
| FR-08 | Sahne uygulaması tek adımda geri alınabilmelidir. | Orta | `test_activate_and_undo` |
| FR-09 | Mevcut sahneler kopyalanabilmeli, cihazların anlık durumundan sahne yakalanabilmelidir. | Düşük | `test_prototype_clone`, `test_scenes` |
| FR-10 | Kullanıcı "olay + koşul → eylem" biçiminde kural tanımlayabilmelidir. | Yüksek | `TestRuleEngine` |
| FR-11 | Koşullar VE / VEYA / DEĞİL ile birleştirilebilmeli; saat aralığı, cihaz durumu ve güvenlik modu desteklenmelidir. | Yüksek | `TestSpecifications` |
| FR-12 | Kurallar belirli saatte ve haftanın belirli günlerinde tetiklenebilmelidir. | Orta | `test_triggers` |
| FR-13 | Kurallar için tekrar tetiklenme bekleme süresi (cooldown) tanımlanabilmelidir. | Orta | `test_disabled_rule_and_cooldown` |
| FR-14 | Alarm sistemi Devre Dışı / Evde / Dışarıda / Alarm durumlarını desteklemelidir. | Yüksek | `TestSecurityStateMachine` |
| FR-15 | Duman algılanması alarm durumundan bağımsız olarak alarmı tetiklemelidir. | Yüksek | `test_smoke_triggers_even_when_disarmed` |
| FR-16 | 3 hatalı PIN denemesinde sistem kilitlenmelidir. | Orta | `test_wrong_pin_lockout` |
| FR-17 | Bildirimler önem derecesine göre farklı kanallara yönlendirilmeli; sessiz saatlerde düşük öncelikliler dış kanallara gitmemelidir. | Orta | `TestNotificationChain` |
| FR-18 | Anlık güç, oda/tip bazında tüketim, günlük/aylık maliyet tahmini raporlanmalıdır. | Orta | `test_report_and_sampling` |
| FR-19 | Konfor / Eko / Dışarıda / Gece enerji modları seçilebilmelidir. | Orta | `TestEnergy` |
| FR-20 | Rol tabanlı erişim denetimi uygulanmalıdır (bkz. yetki matrisi). | Yüksek | `TestProxy` |
| FR-21 | Üçüncü parti satıcıların (Lumi, ThermoCo) cihazları sisteme uyarlanabilmelidir. | Orta | `TestAdapters` |
| FR-22 | Tüm durum değişiklikleri istemcilere gerçek zamanlı iletilmelidir. | Orta | `test_websocket_streams_events` |
| FR-23 | Veriler isteğe bağlı olarak kalıcı (SQLite) saklanabilmelidir. | Orta | `TestSQLite` |
| FR-24 | Tüm komutlar kimin yaptığıyla birlikte denetim kaydına yazılmalıdır. | Orta | `test_actor_is_injected_into_history` |
| FR-25 *(v1.1)* | Her kullanıcı yalnızca kendi işlemlerini geri alabilmeli; geri alma başkasının daha yeni değişikliğini ezmemelidir. | Yüksek | `test_undo_is_per_user`, `test_undo_conflict_is_detected` |
| FR-26 *(v1.1)* | Alarm sistemi yapılandırılabilir çıkış ve giriş gecikmesi sunmalıdır. | Yüksek | `TestSecurityDelays` |
| FR-27 *(v1.1)* | Kural eylemleri gecikmeli çalışabilmeli; kural yeniden tetiklenince süre sıfırlanmalıdır. | Orta | `TestDelayedRuleActions` |
| FR-28 *(v1.1)* | Geçersiz referanslı veya döngü oluşturan kurallar kaydedilmemelidir. | Orta | `test_rule_validation.py` |
| FR-29 *(v1.1)* | Enerji tüketimi zaman üzerinden ölçülmeli (kWh), cihaz bazında raporlanmalıdır. | Orta | `test_energy_meter.py` |
| FR-30 *(v1.1)* | Olay geçmişi yeniden başlatmada korunmalı ve cihaz/konu/zamana göre sorgulanabilmelidir. | Düşük | `test_event_store.py` |
| FR-31 *(v1.2)* | Sessiz kalan sensörler tespit edilmeli, düşük pil uyarısı verilmelidir. | Yüksek | `test_device_health.py` |
| FR-32 *(v1.2)* | Gecikmeli eylemler yeniden başlatmadan etkilenmemelidir. | Orta | `TestPersistentTimers` |
| FR-33 *(v1.2)* | Kurallar konuma göre gün doğumu/batımında tetiklenebilmelidir. | Orta | `test_sun.py` |
| FR-34 *(v1.2)* | Eşzamanlı düzenlemede kayıp güncelleme önlenmelidir. | Orta | `test_optimistic_locking.py` |
| FR-35 *(v1.2)* | Yapılandırma yedeklenip doğrulanarak geri yüklenebilmelidir. | Orta | `test_backup.py` |
| FR-36 *(v1.2)* | Kurallar JSON bilgisi gerektirmeden görsel olarak oluşturulabilmelidir. | Orta | `tests/e2e/` |
| FR-37 *(v1.3)* | Sistem hane üyelerinin evde olup olmadığını izlemeli; ev boşalınca alarm otomatik kurulmalı, ilk gelende (alarm çalmıyorsa) kapanmalıdır. | Yüksek | `test_presence.py`, `test_presence_api.py` |
| FR-38 *(v1.3)* | Tatil modunda ışıklar her akşam farklı ama tutarlı bir planla yakılıp söndürülmeli, elle yakılan ışıklara dokunulmamalıdır. | Orta | `test_vacation.py`, `test_vacation_api.py` |
| FR-39 *(v1.3)* | Sayısal öznitelikler belirli sürede yumuşak geçişle değiştirilebilmeli; geçiş elle müdahalede iptal olmalı ve yeniden başlatmada sürmelidir. | Orta | `test_transitions.py`, `test_transitions_api.py` |
| FR-40 *(v1.3)* | Evin geçmiş bir andaki durumu (cihazlar, alarm/enerji modu, varlık) sorgulanabilmeli; geçmiş eksikse bu açıkça belirtilmelidir. | Orta | `test_time_travel.py`, `test_time_travel_api.py` |
| FR-41 *(v1.3)* | Her değiştirici işlem, yetkisiz denemeler ve hatalar dahil, kullanıcı ve sonuç bilgisiyle kalıcı olarak kaydedilmeli; gizli değerler maskelenmelidir. | Yüksek | `test_audit.py`, `test_audit_api.py` |
| FR-42 *(v1.3)* | Kullanıcı aylık enerji bütçesi tanımlayabilmeli; ay sonu tahmini bütçeyi aşacaksa gerçek aşımdan önce uyarılmalıdır. | Orta | `test_energy_budget.py`, `test_budget_api.py` |
| FR-43 *(v1.3)* | Yeni cihaz türleri çekirdek kod değiştirilmeden, kurulabilir eklenti paketleriyle eklenebilmeli; bozuk eklenti sistemin açılmasını engellememelidir. | Orta | `test_plugins.py`, `test_plugins_api.py` |

## 1.6 İşlevsel Olmayan Gereksinimler

| Kimlik | Kategori | Gereksinim | Nasıl karşılandı |
|---|---|---|---|
| NFR-01 | **Genişletilebilirlik** | Yeni cihaz tipi / satıcı / enerji modu / eylem tipi eklemek mevcut kodu değiştirmemelidir. | Factory kayıt defteri, Strategy, ActionExecutor kayıt defteri (OCP) |
| NFR-02 | **Test edilebilirlik** | İş mantığı framework'ten bağımsız test edilebilmeli; kapsama ≥ %90. | Hexagonal mimari, DI; **%98** kapsama, 145+ test |
| NFR-03 | **Değiştirilebilirlik** | Kalıcılık teknolojisi tek satırla değiştirilebilmelidir. | Repository portları, composition root |
| NFR-04 | **Güvenlik** | PIN düz metin saklanmamalı; zamanlama saldırısına dayanıklı karşılaştırma yapılmalı. | SHA-256 + `hmac.compare_digest` |
| NFR-04b | **Güvenlik** | Erişim anahtarları düz metin saklanmamalı; kaba kuvvet denemeleri sınırlanmalı. | SHA-256 token hash, `AuthRateLimiter` (429), güvenlik başlıkları + CSP (v1.1) |
| NFR-05 | **Güvenlik** | Yetkisiz işlem sunum katmanında unutulamamalıdır. | API yalnızca `AuthorizationProxy` görür |
| NFR-06 | **Dayanıklılık** | Bir olay işleyicisinin hatası diğerlerini etkilememeli; sonsuz kural döngüsü sistemi kilitlememelidir. | EventBus hata izolasyonu + `max_cascade` |
| NFR-07 | **Dayanıklılık** | Sahnedeki tek bir çevrimdışı cihaz tüm sahneyi bozmamalıdır. | `MacroCommand(best_effort=True)` |
| NFR-08 | **Performans** | Cihaz komutuna yanıt süresi < 50 ms (yerel). | Bellek içi Identity Map, senkron olay kuyruğu; **v1.2'de ölçüldü** (HTTP p95 2–4 ms), kural önbelleği + konu indeksi, `tests/performance` (bkz. 07-performans.md) |
| NFR-09 | **Kullanılabilirlik** | Arayüz Türkçe, mobil uyumlu ve canlı güncellenen olmalıdır; **v1.3:** WCAG 2.1 AA erişilebilirlik, yalnızca klavyeyle tam kullanım. | Duyarlı CSS, WebSocket; axe-core + klavye e2e testleri (ADR-0025) |
| NFR-10 | **Taşınabilirlik** | Tek komutla (Docker veya pip) çalıştırılabilmelidir. | `Dockerfile`, `docker-compose.yml`, `pyproject.toml` |
| NFR-11 | **Gözlemlenebilirlik** | Tüm domain olayları ve komutlar izlenebilmelidir. | EventLog, CommandInvoker audit, `/api/events`; Prometheus `/api/metrics`, `X-Request-ID` (v1.1) |
| NFR-13 *(v1.2)* | **Güvenilirlik** | Ağ hatasında yeniden denenen istekler tekrar çalışmamalıdır. | `Idempotency-Key` middleware |
| NFR-14 *(v1.2)* | **Güvenlik** | Erişim anahtarlarının ömrü sınırlı olmalı, anahtar iptal edilebilmelidir. | Süre sonu, yenileme, iptal (ADR-0016) |
| NFR-15 *(v1.3)* | **Sağlamlık** | Şemaya uyan hiçbir istek 5xx üretmemeli, şemayı ihlal eden istekler 4xx ile reddedilmelidir. | Schemathesis pozitif+negatif mod, `tests/fuzz/` (ADR-0024) |
| NFR-16 *(v1.3)* | **Güvenlik** | Çalışma zamanı bağımlılıkları sabit sürüm ve özetle kilitlenmeli, bilinen açıklar her değişiklikte taranmalı, SBOM üretilmelidir. | `requirements.lock`, `pip-audit`, CycloneDX, Dependabot (ADR-0027) |
| NFR-12 *(v1.1)* | **Sürdürülebilirlik** | Mimari kurallar ve kod kalitesi otomatik denetlenmelidir. | AST mimari testleri, ruff, mypy, pre-commit, CI lint işi |
