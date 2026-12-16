# 3. Tasarım Desenleri Kataloğu

Projede **18 GoF deseni** ve **10 kurumsal/mimari desen** kullanılmıştır.
Her desen gerçek bir problemi çözmek için seçilmiştir; aşağıda her biri
için *problem → çözüm → kodda nerede → nasıl test edildi* verilmiştir.

| # | Desen | Kategori | Dosya |
|---|---|---|---|
| 1 | Factory (Registry) | Yaratımsal | `infrastructure/factory.py` |
| 2 | Builder | Yaratımsal | `application/scenes/scene.py` |
| 3 | Prototype | Yaratımsal | `application/scenes/scene.py` |
| 4 | Singleton | Yaratımsal | `infrastructure/config.py` |
| 5 | Adapter | Yapısal | `infrastructure/vendors/*.py` |
| 6 | Composite | Yapısal | `domain/home.py`, `domain/component.py` |
| 7 | Decorator | Yapısal | `application/commands/decorators.py` |
| 8 | Facade | Yapısal | `application/facade.py` |
| 9 | Proxy (Protection) | Yapısal | `application/access/proxy.py` |
| 10 | Observer | Davranışsal | `application/event_bus.py` |
| 11 | Mediator | Davranışsal | `application/event_bus.py` |
| 12 | Command | Davranışsal | `application/commands/` |
| 13 | Strategy | Davranışsal | `application/energy/strategies.py` |
| 14 | State | Davranışsal | `domain/security.py` |
| 15 | Template Method | Davranışsal | `domain/devices/base.py` |
| 16 | Chain of Responsibility | Davranışsal | `application/notifications/chain.py` |
| 17 | Interpreter | Davranışsal | `application/automation/parser.py` |
| 18 | Specification | DDD | `application/automation/specifications.py` |
| 19 | Repository | Kurumsal (PoEAA) | `application/ports.py`, `infrastructure/persistence/` |
| 20 | Identity Map | Kurumsal (PoEAA) | `infrastructure/persistence/sqlite.py` |
| 21 | Domain Events | DDD | `domain/events.py` |
| 22 | Value Object | DDD | `AttributeSpec`, `SceneAction` |
| 23 | Dependency Injection / Composition Root | Mimari | `infrastructure/container.py` |
| 24 | DTO | Kurumsal | `api/schemas.py` |
| 25 | Memento *(v1.2)* | Davranışsal | `SetAttributeCommand` (yan etkili geri alma), `BackupService` |
| 26 | Optimistic Offline Lock *(v1.2)* | Kurumsal (PoEAA) | `Device.version`, `ETag`/`If-Match` |
| 27 | Plugin / Microkernel *(v1.3)* | Mimari | `infrastructure/plugins.py`, `DeviceKind`, `examples/plugins/` |
| 28 | Zamansal Sorgu — olay günlüğünü ters oynatma *(v1.3)* | Mimari (Event Sourcing) | `application/time_travel.py` |

---

## Yaratımsal Desenler

### 1. Factory + Registry

**Problem:** API'ye `{"type": "light", "vendor": "lumi"}` geliyor. Hangi
somut sınıfın (`Light`, `LumiLightAdapter`, ...) örnekleneceğine istemci
karar vermemeli; yeni satıcı eklendiğinde `if/elif` zinciri büyümemeli.

**Çözüm:** `DeviceFactory`, `(tip, satıcı) → sınıf` kayıt defteri tutar.
Yeni satıcı tek satırla eklenir:

```python
factory.register(DeviceType.LIGHT, LumiLightAdapter, vendor="lumi")
device = factory.create("light", "Avize", room_id="salon", vendor="lumi")
```

Fabrika aynı zamanda kalıcılık için `to_record` / `from_record` eşlemesini
üstlenir; SQLite'tan okunan kayıt doğru alt sınıfa dönüşür.
**Test:** `TestFactory`.

### 2. Builder

**Problem:** Bir sahne onlarca cihaz ayarından oluşabilir ve geçerli olması
için tüm cihazların var olması, özniteliklerin yazılabilir olması,
değerlerin aralıkta olması gerekir.

**Çözüm:** `SceneBuilder` akıcı bir API sunar ve doğrulamayı `build()`
anında tek yerde yapar:

```python
scene = (service.builder("Film Gecesi").icon("🎬")
         .dim_lights_in_room("salon", 15)
         .close_blinds("salon")
         .set("plug-tv", "power", True)
         .build())
```

**Test:** `TestSceneBuilder`.

### 3. Prototype

**Problem:** Kullanıcı "Film Gecesi" sahnesine benzeyen "Maç Gecesi" sahnesi
istiyor; sıfırdan kurmak zahmetli.

**Çözüm:** `Scene.clone(new_name)` derin kopya alır ve yeni kimlik atar.
**Test:** `test_prototype_clone`.

### 4. Singleton

**Problem:** Ortam değişkenlerinden okunan ayarlar süreç boyunca tek ve
tutarlı olmalı.

**Çözüm:** `SingletonMeta` metasınıfı, çift kontrollü kilitleme ile
thread-safe tek örnek üretir. Testler için `Settings.reset()` sağlanmıştır
(Singleton'ın bilinen test edilebilirlik sorununa karşı önlem). Uygulama
katmanı `Settings`'e değil, `container.py`'nin enjekte ettiği
`SettingsData` değer nesnesine bağımlıdır.
**Test:** `TestSettingsSingleton`.

---

## Yapısal Desenler

### 5. Adapter

**Problem:** Lumi ampulleri parlaklığı 0–254, rengi RGB demeti olarak ve
`send({"cmd": ...})` ile alır. ThermoCo termostatları Fahrenheit ve büyük
harfli mod sabitleri kullanır. Sistemin geri kalanı bu farkları bilmemeli.

**Çözüm:** *Object Adapter* — adaptör bir `Light`/`Thermostat`'tır ve içinde
satıcı SDK nesnesini barındırır; Template Method kancası
`_after_change_hook` içinde her değişikliği satıcı protokolüne çevirir.

```mermaid
classDiagram
    class Light {
        +set_attribute(attr, value)
        #_after_change_hook(attr, old, new)
    }
    class LumiLightAdapter {
        -sdk: LumiBulbSDK
        #_after_change_hook(attr, old, new)
        +to_luminance(int) int$
        +to_rgb(str) tuple$
    }
    class LumiBulbSDK {
        +send(payload: dict) dict
    }
    Light <|-- LumiLightAdapter
    LumiLightAdapter o--> LumiBulbSDK : uyarlar
```

**Test:** `TestAdapters`.

### 6. Composite

Projede iki yerde kullanılmıştır:

1. **Ev topolojisi:** `Zone` (Ev / Kat / Oda) kompozit, `Device` yapraktır.
   `total_power_watts()` tek bir lambada da bütün evde de aynı çağrıdır.
2. **Koşul ağacı ve makro komut:** `AndCondition([...])`, `MacroCommand([...])`
   kendi türünden parçaları barındırır.

```mermaid
classDiagram
    class HomeComponent {
        <<abstract>>
        +iter_devices() Iterator~Device~
        +total_power_watts() float
        +device_count() int
    }
    class Zone {
        -children: list~HomeComponent~
        +add(HomeComponent)
        +find(id) HomeComponent
    }
    class Device {
        +power_consumption_watts() float
    }
    HomeComponent <|-- Zone
    HomeComponent <|-- Device
    Zone o--> "*" HomeComponent : children
```

**Test:** `TestComposite`.

### 7. Decorator

**Problem:** Bazı komutlara loglama, bazılarına yeniden deneme eklemek
istiyoruz; her kombinasyon için alt sınıf yazmak sınıf patlamasına yol açar.

**Çözüm:** `LoggingCommand` ve `RetryCommand` bir `Command`'ı sarar ve yine
bir `Command`'dır; iç içe geçebilir:
`LoggingCommand(RetryCommand(SetAttributeCommand(...)))`.
**Test:** `test_logging_decorator`, `test_retry_decorator`.

### 8. Facade

**Problem:** API katmanı 10'dan fazla servisle konuşmak zorunda kalırsa
bağlılık artar ve iş akışı router'lara sızar.

**Çözüm:** `SmartHomeFacade` tek giriş noktasıdır. Router'lar yalnızca
facade metotlarını çağırır (ör. `control_device` içinde komut oluşturma,
dekorasyon, invoker'a verme ve DTO'ya dönüştürme gizlidir).

### 9. Proxy (Protection Proxy)

**Problem:** Yetki denetimi her uç noktada elle yazılırsa unutulabilir.

**Çözüm:** `AuthorizationProxy`, facade ile **aynı arayüzü** sunar; metot
üzerindeki `@requires(Permission.X)` işaretini okuyup çağrıdan önce
denetler. Ayrıca `actor` parametresini kullanıcı adıyla otomatik doldurur.
API katmanı yalnızca proxy'yi görür.

```python
@requires(Permission.MANAGE_SECURITY)
def arm_security(self, mode: str, pin: str) -> dict: ...

home = AuthorizationProxy(facade, user)   # her istek için
home.arm_security("away", "1234")         # misafir ise PermissionDeniedError
```

**Test:** `TestProxy`.

---

## Davranışsal Desenler

### 10–11. Observer & Mediator (EventBus)

**Problem:** Bir hareket sensörü tetiklendiğinde güvenlik sistemi, kural
motoru, bildirim servisi, olay günlüğü ve WebSocket istemcileri haberdar
olmalı; sensör bunların hiçbirini tanımamalı.

**Çözüm:** `EventBus` topic tabanlı yayınla-abone ol sağlar. Bileşenler
birbirine değil veri yoluna bağlıdır (Mediator). Özellikler:

* **Kuyruk tabanlı dağıtım:** İşleyici içinde yayınlanan olay, mevcut
  dağıtım bitince işlenir → öngörülebilir sıra, sınırlı yığın derinliği.
* **Hata izolasyonu:** Bir abonenin istisnası diğerlerini durdurmaz.
* **Kaskad sınırı:** Birbirini tetikleyen kurallar sonsuz döngü yaratamaz.

**Test:** `TestEventBus`.

### 12. Command

**Problem:** Kullanıcı "geri al" diyebilmeli; sahneler ve enerji modları
tek adımda geri alınabilmeli; her işlem denetim kaydına yazılmalı.

**Çözüm:** Her değişiklik bir `Command` nesnesidir (`execute` / `undo`).
`CommandInvoker` undo/redo yığınlarını ve audit kaydını tutar.
`MacroCommand` birden çok komutu atomik çalıştırır; hata olursa
çalışmış olanları **ters sırada geri alır** (telafi edici işlem).

```mermaid
classDiagram
    class Command {
        <<abstract>>
        +execute()
        +undo()
        +description: str
    }
    class SetAttributeCommand {
        -previous
        +execute()
        +undo()
    }
    class MacroCommand {
        -commands: list~Command~
        +best_effort: bool
    }
    class CommandDecorator {
        -inner: Command
    }
    class CommandInvoker {
        -undo_stack
        -redo_stack
        +execute(Command, actor)
        +undo()
        +redo()
        +history()
    }
    Command <|-- SetAttributeCommand
    Command <|-- MacroCommand
    Command <|-- CommandDecorator
    CommandDecorator <|-- LoggingCommand
    CommandDecorator <|-- RetryCommand
    MacroCommand o--> "*" Command
    CommandDecorator o--> Command
    CommandInvoker --> Command
```

**Test:** `TestCommands`, `test_activate_and_undo`, `test_away_is_undoable`.

### 13. Strategy

**Problem:** "Eko", "Dışarıda", "Gece" modları evdeki cihazlara farklı
algoritmalar uygular ve çalışma zamanında değişir.

**Çözüm:** Her mod bir `EnergyStrategy`'dir ve `plan()` ile komut listesi
üretir. `EnergyManager` (context) aktif stratejiyi değiştirir ve planı
geri alınabilir bir `MacroCommand` olarak çalıştırır. Yeni mod eklemek
için yalnızca yeni bir sınıf kaydedilir.
**Test:** `TestEnergy::test_custom_strategy_open_closed`.

### 14. State

**Problem:** Alarm sisteminin aynı olaya tepkisi durumuna bağlıdır
(evdeyken iç hareket normal, dışarıdayken izinsiz giriş). `if mode == ...`
blokları her yeni durumda tüm metotlara dağılır.

**Çözüm:** Her durum ayrı bir sınıftır (`DisarmedState`, `ArmingState`,
`ArmedHomeState`, `ArmedAwayState`, `PendingState`, `TriggeredState`); `SecuritySystem` davranışı mevcut
duruma devreder. Geçersiz geçişler (ör. alarm çalarken kurma) temel
sınıfta reddedilir. Zamana bağlı durumlar (`ArmingState`, `PendingState`)
bitiş zamanını kendileri tutar ve `on_tick` kancasıyla süre dolunca geçiş
yapar; context yalnızca `tick()` çağrısını iletir.

```mermaid
stateDiagram-v2
    [*] --> DISARMED
    DISARMED --> ARMING : arm_home / arm_away (pin)
    ARMING --> ARMED_HOME : çıkış süresi doldu (hedef=evde)
    ARMING --> ARMED_AWAY : çıkış süresi doldu (hedef=dışarıda)
    ARMING --> DISARMED : disarm(pin)
    ARMED_HOME --> ARMED_AWAY : arm_away(pin)
    ARMED_AWAY --> ARMED_HOME : arm_home(pin)
    ARMED_HOME --> PENDING : kapı/pencere açıldı
    ARMED_AWAY --> PENDING : hareket ∨ kapı/pencere
    PENDING --> TRIGGERED : giriş süresi doldu
    PENDING --> DISARMED : disarm(pin) zamanında
    DISARMED --> TRIGGERED : duman (gecikmesiz)
    ARMING --> TRIGGERED : duman
    ARMED_HOME --> TRIGGERED : duman
    ARMED_AWAY --> TRIGGERED : duman
    PENDING --> TRIGGERED : duman
    ARMED_HOME --> DISARMED : disarm(pin)
    ARMED_AWAY --> DISARMED : disarm(pin)
    TRIGGERED --> DISARMED : disarm(pin)
```

**Test:** `TestSecurityStateMachine`.

### 15. Template Method

**Problem:** Her cihazın öznitelik yazma akışı aynıdır (çevrimiçi mi? →
öznitelik var mı? → yazılabilir mi? → tip/aralık → cihaza özgü kural →
yaz → olay kaydet → yan etki), yalnızca bazı adımlar cihaza özgüdür.

**Çözüm:** `Device.set_attribute` iskeleti sabitler; alt sınıflar
`_validate_hook` (ör. kamera kapalıyken kayıt yapılamaz) ve
`_after_change_hook` (ör. parlaklık 0 → ışık kapanır, termostat
histerezisi, adaptörlerin SDK çağrıları) kancalarını ezer.
**Test:** `test_devices.py`.

### 16. Chain of Responsibility

**Problem:** Bildirimin nereye gideceği önem derecesine, saate ve
yapılandırmaya bağlıdır; gönderen bunu bilmemeli.

**Çözüm:** `Inbox → QuietHoursFilter → Push(≥WARNING) → E-posta(≥WARNING) → SMS(CRITICAL)`.
Her halka işler ve iletir ya da zinciri durdurur (sessiz saatte INFO).
**Test:** `TestNotificationChain`.

### 17. Interpreter

**Problem:** Kullanıcılar kuralları JSON olarak yazar; bunun çalıştırılabilir
bir nesne ağacına dönüşmesi gerekir.

**Çözüm:** `parser.py`, küçük bir kural dilinin gramerini
(`all`, `any`, `not`, `device`, `time_between`, `security_mode`) özyinelemeli
olarak yorumlar ve Specification ağacı üretir. `to_dict()` ile ağaç geri
JSON'a çevrilir (gidiş-dönüş testi: `test_round_trip_parse`).

---

## Kurumsal / DDD Desenleri

### 17b. Kural doğrulama ve döngü analizi (v1.1)

`RuleValidator` (`automation/validation.py`) kuralı kaydetmeden önce
koşul ağacını (Composite) dolaşarak referansları doğrular; ardından
kurallar arasında "A'nın yazdığı öznitelik B'yi tetikler" kenarlarından
yönlü bir grafik kurar ve **DFS (beyaz/gri/siyah boyama)** ile döngü arar.
Sahne eylemleri, sahnenin yazdığı özniteliklere açılır. EventBus'taki
kaskad sınırı artık yalnızca son savunma hattıdır (fail fast).

### 18. Specification

İş kuralları `is_satisfied_by(ctx)` ile değerlendirilen, `&`, `|`, `~` ile
birleşebilen nesnelerdir:

```python
rule_condition = (AttributeCondition("temp-salon", "temperature", ">", 26)
                  & ~SecurityModeCondition("armed_away")) \
                 | TimeWindowCondition("22:00", "06:00")
```

### 19–20. Repository & Identity Map

Uygulama katmanı yalnızca `DeviceRepository` gibi koleksiyon benzeri
arayüzleri görür. SQLite uygulaması, aynı kimlikli cihaz için bellekte tek
nesne tutar (Identity Map); okumalar veritabanına gitmez, yazmalar
write-through yapılır.
**Test:** `TestSQLite::test_repositories_persist_across_connections`.

### 21. Domain Events

Domain nesneleri olay **kaydeder** (`_record`), uygulama servisi kaydı
tamamladıktan sonra **yayınlar** (`pull_events` → `bus.publish_all`). Böylece
domain, EventBus'a bağımlı olmaz.

### 22. Value Object

`AttributeSpec` (değişmez tip/aralık sözleşmesi), `SceneAction`,
`SettingsData` — kimliği olmayan, eşitliği değerine göre belirlenen,
değişmez nesneler.

### 23. Dependency Injection / Composition Root

Hiçbir sınıf kendi bağımlılığını oluşturmaz. `build_container()` tüm nesne
grafiğini tek yerde kurar; testler saat, repository ve simülatör tohumunu
değiştirerek aynı fonksiyonu kullanır.

### 25. Memento (v1.2)

Hypothesis özellik testleri, geri almanın yalnızca hedef özniteliği
saklamasının yetmediğini gösterdi (cihaz kancaları yan etki üretir).
`SetAttributeCommand` artık çalışmadan önce/sonra cihazın yazılabilir
durumunun anlık görüntüsünü alır; geri alma bu görüntüye sabit nokta
yöntemiyle döner. `BackupService` aynı fikri tüm ev ölçeğinde uygular.

### 26. Optimistic Offline Lock (v1.2)

Her cihaz bir sürüm taşır; istemci gördüğü sürümü `If-Match` ile gönderir,
arada değişiklik olduysa 412 döner. Kötümser kilidin aksine kimse beklemez.

### 24. DTO

`api/schemas.py`'deki Pydantic modelleri yalnızca **şekil** doğrular; iş
kuralları domain'de kalır. Böylece REST dışı istemciler de aynı korumayı alır.

### 27. Plugin / Microkernel (v1.3)

**Problem:** Factory + Registry yeni satıcı adaptörü eklemeyi kolaylaştırıyordu
ama yeni bir *cihaz türü* için hâlâ çekirdekteki kapalı `DeviceType` Enum'u
değişmeliydi.
**Çözüm:** Çekirdek küçük bir mikroçekirdek gibi davranır; türler dışarıdan
eklenir. `DeviceKind` üyesiz bir taban Enum'dur, eklentiler kendi alt
sınıflarını tanımlar ve Python entry point'leriyle (`smarthome.plugins`)
keşfedilir. Eklentiye yalnızca dar bir `PluginRegistrar` arayüzü verilir;
kayıt atomiktir, sürüm sözleşmesi (`SMARTHOME_PLUGIN_API`) zorunludur.
**Test:** `tests/unit/test_plugins.py` (bozuk eklenti fikstürleri),
`tests/integration/test_plugins_api.py`. Ayrıntı: ADR-0026.

### 28. Zamansal Sorgu — olay günlüğünü ters oynatma (v1.3)

**Problem:** "Dün gece 23:00'te ev nasıldı?" sorusu için ayrı anlık görüntüler
(snapshot) tutmak ek depolama ve ikinci bir doğruluk kaynağı demekti.
**Çözüm:** Olaylar zaten `old_value`/`new_value` taşıdığı için şimdiki durumdan
başlayıp T anından sonraki olaylar sondan başa uygulanır (Event Sourcing'in
"geçici sorgu" fikrinin hafif hâli). Geçmiş budanmışsa sonuç "eksik"
işaretlenir. **Test:** Hypothesis — rastgele komut dizisinde her ara anlık
görüntü birebir geri kurulur. Ayrıntı: ADR-0021.

**Desenlerin yeniden kullanımı (v1.3):** Yeni özellikler mevcut desenlerin
üzerine kuruldu — denetim kaydı *Protection Proxy*'ye çapraz kesen bir
sorumluluk olarak eklendi; otomatik alarm (`AutoArmPolicy`) ve enerji
bütçesi uyarısı *Observer*; bütçe aşımında Eko mod *Strategy*; varlık ve
güneş koşulları *Specification*; `Transition` ve `BudgetStatus` *Value Object*.

