# 2. Yazılım Mimarisi

## 2.1 Mimari Stil: Hexagonal (Ports & Adapters) + Katmanlı + Olay Güdümlü

Sistem, **Hexagonal Mimari** (Alistair Cockburn) üzerine kuruludur. İş
mantığı merkezdedir; veritabanı, web framework'ü, satıcı SDK'ları ve
bildirim sağlayıcıları gibi "teknik detaylar" dış halkadadır ve iç halkaya
**port** adı verilen soyut arayüzler üzerinden bağlanır.

Bileşenler arası iletişim ağırlıklı olarak **olay güdümlüdür**
(Event-Driven): cihazlar olay üretir, güvenlik sistemi / kural motoru /
bildirim servisi / WebSocket yayıncısı bu olayları birbirini tanımadan
dinler.

```mermaid
flowchart TB
    subgraph Dış["Dış Dünya"]
        Browser["🖥️ Web Paneli<br/>(HTML/JS)"]
        Client["📱 REST İstemcisi<br/>(curl, Swagger)"]
        Sensors["📡 Sensörler<br/>(Simülatör)"]
        Vendors["🏭 Satıcı Bulutları<br/>(Lumi, ThermoCo)"]
        Channels["📨 Push / E-posta / SMS"]
        DB[("🗄️ SQLite")]
    end

    subgraph Adapters["Adaptörler (infrastructure + api)"]
        API["FastAPI Router'ları<br/>+ WebSocket"]
        SIM["HomeSimulator"]
        VEN["LumiLightAdapter<br/>ThermoCoThermostatAdapter"]
        NOT["SimulatedChannel"]
        REPO["SQLite / InMemory<br/>Repository'ler"]
    end

    subgraph App["Uygulama Katmanı (application)"]
        FAC["SmartHomeFacade"]
        PROXY["AuthorizationProxy"]
        SVC["DeviceService · SceneService · RuleEngine<br/>EnergyManager · SecurityService · NotificationService"]
        BUS(("EventBus"))
        PORTS{{"Portlar:<br/>Repository · KeyValueStore · EventStore<br/>DeviceFactoryPort · NotificationChannel"}}
    end

    subgraph Domain["Domain Katmanı (domain)"]
        ENT["Device hiyerarşisi · Room · Zone<br/>SecuritySystem (State) · User<br/>Domain Events · Exceptions"]
    end

    Browser & Client --> API --> PROXY --> FAC --> SVC
    Sensors --> SIM --> SVC
    SVC <--> BUS
    SVC --> ENT
    SVC --> PORTS
    REPO -. uygular .-> PORTS
    NOT -. uygular .-> PORTS
    REPO --> DB
    NOT --> Channels
    VEN -. "Device'tır" .-> ENT
    VEN --> Vendors
    BUS --> API
```

### Bağımlılık Kuralı

Bağımlılıklar **yalnızca içe doğru** akar:

```
api  ──►  application  ──►  domain
infrastructure  ──►  application (portları uygular)  ──►  domain
```

* `domain` hiçbir şeye bağımlı değildir (yalnızca Python standart kütüphanesi).
* `application` yalnızca `domain`'e ve kendi tanımladığı **port**lara bağlıdır;
  FastAPI, SQLite, uvicorn gibi hiçbir framework'ü import etmez.
* `infrastructure` portları uygular; **composition root** (`container.py`)
  tüm nesne grafiğini kurar.
* `api` yalnızca `SmartHomeFacade`'ı (proxy aracılığıyla) görür.

Bu kural, testlerde bir framework başlatmadan iş mantığının tamamının
doğrulanmasını sağlar (bkz. `tests/unit`).

> **Kural otomatik denetlenir (v1.1).** `tests/architecture/test_dependency_rules.py`
> tüm kaynak dosyaların import ifadelerini AST ile tarar; `domain`'in dış
> bağımlılığı, `application`'ın `sqlite3`/FastAPI/altyapı import etmesi,
> `api`'nin repository'lere doğrudan erişmesi, router'ların proxy'yi atlaması
> veya katmanlar arası döngü **CI'ı kırar**. Mimari, belgede değil kodda korunur
> (*architecture fitness function*).

## 2.2 Paket Yapısı

```
src/smarthome/
├── domain/                     # İÇ HALKA — saf iş kuralları
│   ├── component.py            #   HomeComponent (Composite arayüzü)
│   ├── devices/
│   │   ├── base.py             #   Device (Template Method), AttributeSpec, Sensor
│   │   ├── actuators.py        #   Light, Thermostat, DoorLock, SmartPlug, Camera, Blinds
│   │   └── sensors.py          #   Motion, Temperature, Smoke, Contact
│   ├── home.py                 #   Room, Zone (Composite), build_home_tree
│   ├── security.py             #   SecuritySystem + durum sınıfları (State)
│   ├── users.py                #   User, Role, Permission (RBAC)
│   ├── events.py               #   Domain olayları
│   └── exceptions.py           #   Hata hiyerarşisi
├── application/                # ORTA HALKA — kullanım senaryoları
│   ├── ports.py                #   Repository, KeyValueStore, EventStore, DeviceFactoryPort, NotificationChannel
│   ├── event_bus.py            #   EventBus (Observer / Mediator)
│   ├── devices.py              #   DeviceService, RoomService
│   ├── commands/               #   Command, Invoker, MacroCommand, Decorator'lar
│   ├── scenes/                 #   Scene, SceneBuilder (Builder, Prototype)
│   ├── energy/                 #   EnergyStrategy'ler, EnergyManager (Strategy)
│   ├── automation/             #   Specification, Trigger, Parser (Interpreter), RuleEngine
│   ├── notifications/          #   Chain of Responsibility
│   ├── security/               #   SecurityService
│   ├── access/                 #   AuthorizationProxy (Proxy)
│   ├── event_log.py            #   Olay geçmişi
│   └── facade.py               #   SmartHomeFacade (Facade)
├── infrastructure/             # DIŞ HALKA — adaptörler
│   ├── config.py               #   Settings (Singleton)
│   ├── factory.py              #   DeviceFactory (Factory + Registry)
│   ├── vendors/                #   Lumi, ThermoCo (Adapter)
│   ├── persistence/            #   memory.py, sqlite.py (Repository, Identity Map)
│   ├── channels.py             #   Bildirim kanalları
│   ├── simulation/             #   HomeSimulator
│   ├── seed.py                 #   Demo veri
│   └── container.py            #   Composition Root (DI)
├── api/                        # DIŞ HALKA — sunum
│   ├── app.py                  #   FastAPI fabrikası, WebSocket, statik dosyalar
│   ├── routers/                #   devices, automation, system
│   ├── schemas.py              #   DTO'lar
│   ├── dependencies.py         #   Kimlik doğrulama
│   ├── errors.py               #   Hata → HTTP eşlemesi
│   └── websocket.py            #   EventBus → WebSocket köprüsü
└── web/static/                 # Tek sayfa panel (HTML/CSS/JS)
```

## 2.3 C4 Modeli

### Seviye 1 — Sistem Bağlamı

```mermaid
flowchart LR
    U1([👑 Ev Sahibi]) --> SYS
    U2([👪 Aile Üyesi]) --> SYS
    U3([🧳 Misafir]) --> SYS
    SYS["🏠 Akıllı Ev Sistemi<br/>Cihazları izler, kontrol eder,<br/>otomatikleştirir ve korur"]
    SYS --> DEV["📡 Akıllı Cihazlar<br/>(sensörler / eyleyiciler)"]
    DEV --> SYS
    SYS --> CLOUD["☁️ Satıcı Bulutları<br/>(Lumi, ThermoCo)"]
    SYS --> NOTIFY["📨 Bildirim Sağlayıcıları<br/>(Push, SMTP, SMS)"]
```

### Seviye 2 — Konteynerler

```mermaid
flowchart LR
    User([Kullanıcı]) -- HTTPS --> SPA
    SPA["Web Paneli<br/>[HTML/CSS/JS]"] -- "REST (JSON)" --> APIC
    SPA -- "WebSocket" --> APIC
    APIC["API Sunucusu<br/>[Python, FastAPI, uvicorn]<br/>İş mantığı + simülatör"] -- "SQL" --> DB[("SQLite<br/>[dosya]")]
    APIC -- "SDK çağrıları" --> V["Satıcı SDK'ları"]
    APIC -- "Bildirim" --> N["Kanallar"]
```

### Seviye 3 — API Sunucusu Bileşenleri

```mermaid
flowchart TB
    R["Router'lar"] --> P["AuthorizationProxy"] --> F["SmartHomeFacade"]
    F --> DS["DeviceService"] & SS["SceneService"] & RS["RuleService"] & EM["EnergyManager"] & SEC["SecurityService"] & NS["NotificationService"]
    F --> INV["CommandInvoker"]
    SS --> INV
    EM --> INV
    INV --> DS
    DS --> BUS(("EventBus"))
    BUS --> RE["RuleEngine"] & SEC & NS & LOG["EventLog"] & WS["WebSocketBroadcaster"]
    RE --> AE["ActionExecutor"] --> DS & SS & EM & NS
    DS --> DR["DeviceRepository"]
    SS & RS --> KV["KeyValueStore"]
    SIM["HomeSimulator"] --> DS
```

## 2.4 Önemli Akışlar

### Bir cihazın kontrol edilmesi

```mermaid
sequenceDiagram
    autonumber
    actor U as Kullanıcı
    participant API as Router
    participant PX as AuthorizationProxy
    participant F as SmartHomeFacade
    participant I as CommandInvoker
    participant C as SetAttributeCommand
    participant DS as DeviceService
    participant D as Light (Domain)
    participant R as DeviceRepository
    participant B as EventBus
    participant WS as WebSocket

    U->>API: POST /api/devices/light-salon/control {brightness: 40}
    API->>PX: control_device("light-salon", "brightness", 40)
    PX->>PX: user.can(CONTROL_DEVICES)?
    PX->>F: control_device(..., actor="Ferhat")
    F->>I: execute(LoggingCommand(SetAttributeCommand))
    I->>C: execute()
    C->>DS: set_attribute(id, "brightness", 40)
    DS->>D: set_attribute("brightness", 40)
    D->>D: Template Method: online? → spec → coerce → hook → write
    D-->>DS: eski değer (70)
    DS->>R: save(device)
    DS->>B: publish(DeviceStateChanged)
    B-)WS: olay (anlık)
    I->>I: undo yığınına ekle + audit kaydı
    F-->>API: device.to_dict()
    API-->>U: 200 OK
```

### Hareket → kural → ışık

```mermaid
sequenceDiagram
    autonumber
    participant SIM as Simülatör
    participant DS as DeviceService
    participant B as EventBus
    participant SEC as SecurityService
    participant RE as RuleEngine
    participant SPEC as Condition Ağacı
    participant AE as ActionExecutor

    SIM->>DS: report("motion-giris", "motion", True)
    DS->>B: publish(SensorReported)
    B->>SEC: _on_sensor → güvenlik durumu (DISARMED: yok say)
    B->>RE: on_event
    RE->>RE: trigger.matches? cooldown?
    RE->>SPEC: is_satisfied_by(ctx)
    SPEC-->>RE: True (22:00-06:00 ∧ ¬armed_away)
    RE->>AE: execute({type:set, light-giris, brightness:25})
    AE->>DS: set_attribute(...)
    DS->>B: publish(DeviceStateChanged)  — kuyruğa eklenir
    RE->>B: publish(RuleFired)           — kuyruğa eklenir
    Note over B: Kuyruk tabanlı dağıtım:<br/>iç içe olaylar mevcut dağıtım bitince işlenir
```

## 2.5 SOLID İlkelerinin Uygulanışı

| İlke | Uygulama |
|---|---|
| **S** — Tek Sorumluluk | `DeviceService` yalnızca "domain işlemi → kaydet → yayınla" akışını yönetir; yetki `AuthorizationProxy`'de, loglama `LoggingCommand`'da, kalıcılık repository'lerdedir. |
| **O** — Açık/Kapalı | Yeni cihaz: `Device` alt sınıfı + `factory.register`. Yeni enerji modu: `EnergyStrategy` alt sınıfı + `manager.register`. Yeni kural eylemi: `executor.register("tip", fn)`. Mevcut kod değişmez (`test_custom_strategy_open_closed`). |
| **L** — Liskov Yerine Geçme | `LumiLightAdapter` her yerde `Light` yerine kullanılabilir; `SQLiteDeviceRepository` ile `InMemoryDeviceRepository` aynı testleri geçer. |
| **I** — Arayüz Ayrımı | `SwitchableMixin` yalnızca açılıp kapanan cihazlara eklenir; sensörlerin `turn_on` metodu yoktur. Portlar küçüktür (`NotificationChannel.send`). |
| **D** — Bağımlılığın Tersine Çevrilmesi | Uygulama katmanı `DeviceRepository` soyutlamasına bağlıdır; SQLite somut sınıfı `container.py`'de enjekte edilir. |

## 2.6 Kalite Nitelikleri ve Taktikler

| Nitelik | Taktik |
|---|---|
| Değiştirilebilirlik | Katmanlama, portlar, kayıt defterleri, DI |
| Test edilebilirlik | Saf domain, enjekte edilebilir saat (`clock`), sabit tohumlu simülatör, bellek içi repo |
| Kullanılabilirlik | Geri al / yinele, canlı güncelleme, açıklayıcı Türkçe hata mesajları |
| Güvenlik | RBAC Proxy, hash'lenmiş PIN, kilitlenme, `hmac.compare_digest` |
| Dayanıklılık | Hata izolasyonu, kaskad sınırı, telafi edici makro komutlar, best-effort sahneler |
| Performans | Identity Map, bellek içi olay kuyruğu, yavaş WebSocket istemcisi koruması |
