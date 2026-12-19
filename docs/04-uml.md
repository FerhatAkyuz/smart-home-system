# 4. UML Diyagramları

4.1–4.8 arasındaki ayrıntılı diyagramlar [Mermaid](https://mermaid.js.org/) ile yazılmıştır ve
GitHub üzerinde doğrudan görüntülenir.

4.0'daki Use Case diyagramı ve dört sınıf diyagramı ise UML notasyonuna tam
uyacak şekilde (çöp adam aktörler, sistem sınırı, çokluklar, ilişki uçları)
`docs/uml/src/` altındaki betiklerle **koddaki gerçek adlardan** üretilir:
`python docs/uml/src/use_case.py`, `python docs/uml/src/sinif_1.py` …

## 4.0 Kullanım Senaryosu (Use Case) Diyagramı

![Use Case diyagramı](uml/use-case.png)

| Öğe | Diyagramda |
|---|---|
| **Sistem sınırı** | "Akıllı Ev Sistemi" dikdörtgeni; içindekiler sistemin sorumluluğundadır |
| **Birincil aktörler** (solda) | Misafir (`guest`), Aile Üyesi (`member`), Ev Sahibi (`admin`) |
| **Aktör kalıtımı** | Aile Üyesi ──▷ Misafir, Ev Sahibi ──▷ Aile Üyesi: alt aktör üst aktörün tüm senaryolarını devralır (yetki matrisiyle birebir) |
| **İkincil / sistem aktörleri** (sağda) | Sensör (simülatör), Zamanlayıcı (saat olayı), Bildirim sağlayıcıları |
| **«include»** (zorunlu alt senaryo) | Cihaz kontrol et → Kimlik ve yetki doğrula; Alarmı kur/kapat → PIN doğrula; Sensör verisi bildir → Kuralları değerlendir; Alarmı tetikle → Bildirim gönder |
| **«extend»** (koşullu genişletme, koşul `{}` içinde) | Alarmı otomatik kur ⇢ Evde/dışarıda bildir `{son kişi çıktıysa}`; Alarmı tetikle ⇢ Sensör verisi bildir `{alarm kurulu}`; Bildirim gönder ⇢ Kuralları değerlendir `{notify eylemi}` |

Okunabilirlik için «include» Kimlik ve yetki doğrula ilişkisi iki senaryo
için çizilmiştir; kodda **tüm** aktör senaryoları `AuthorizationProxy`
üzerinden bu adımı dahil eder.

## 4.0.1 Sınıf Diyagramları (çokluklu, sunum sürümü)

Her diyagram 6–12 sınıflık bir alt sistemi gösterir. Nitelikler ve metotlar
görünürlük işaretleriyle (`+` public, `-` private, `#` protected), soyut
sınıflar ve soyut metotlar *italik*, kalıp (stereotype) adları `«…»` ile
yazılmıştır.

| Gösterim | Anlam | Örnek |
|---|---|---|
| ───▷ | Kalıtım (genelleme) | `Light` ──▷ `Device` |
| ┄┄┄▷ | Arayüz gerçekleme | `SQLiteDeviceRepository` ┄▷ `DeviceRepository` |
| ◆─── | Bileşim (parça bütünsüz yaşamaz) | `SecuritySystem` ◆ `1`—`1` `SecurityState` |
| ◇─── | Toplama (parça bağımsız yaşar) | `Zone` ◇ `1`—`0..*` `HomeComponent` |
| ───> | Yönlü ilişki (gezinilebilirlik) | `AuthorizationProxy` `1`—`1` → `SmartHomeFacade` |
| ┄┄┄> | Bağımlılık («üretir», «yayınlar») | `Device` ┄> `DomainEvent` |

### Ev ve cihaz modeli (Composite, Template Method, Value Object)

![Sınıf diyagramı 1](uml/sinif-1.png)

### Güvenlik durum makinesi, kullanıcılar ve varlık (State)

![Sınıf diyagramı 2](uml/sinif-2.png)

### Bir isteğin yolu: Proxy → Facade → Command → Repository

![Sınıf diyagramı 3](uml/sinif-3.png)

### Otomasyon, enerji ve bildirim (Interpreter, Specification, Strategy, CoR)

![Sınıf diyagramı 4](uml/sinif-4.png)

## 4.1 Sınıf Diyagramı — Domain Katmanı

```mermaid
classDiagram
    direction LR
    class HomeComponent {
        <<abstract>>
        +component_id: str
        +display_name: str
        +iter_devices()* Iterator~Device~
        +total_power_watts() float
        +device_count() int
    }
    class Zone {
        +kind: str
        -children: list~HomeComponent~
        +add(c) Zone
        +remove(c)
        +find(id) HomeComponent
        +devices_of_type(t) list~Device~
        +to_tree() dict
    }
    class Room {
        +id: str
        +name: str
        +floor: str
        +icon: str
        +create(name, floor)$ Room
    }
    class Device {
        <<abstract>>
        +TYPE: DeviceType
        +CAPABILITIES: frozenset
        +ATTRIBUTES: dict~str, AttributeSpec~
        +id: str
        +name: str
        +room_id: str
        +vendor: str
        +online: bool
        +get(attr) Any
        +set_attribute(attr, value) Any
        #_validate_hook(attr, value)
        #_after_change_hook(attr, old, new)
        +set_online(bool)
        +power_consumption_watts() float
        +pull_events() list~DomainEvent~
    }
    class AttributeSpec {
        <<value object>>
        +kind: type
        +writable: bool
        +minimum: float
        +maximum: float
        +choices: tuple
        +coerce(name, value) Any
    }
    class SwitchableMixin {
        +turn_on()
        +turn_off()
        +toggle()
        +is_on: bool
    }
    class Sensor {
        <<abstract>>
        +report(attr, value)
    }
    class Light
    class Thermostat {
        +HYSTERESIS: float
        +is_active: bool
        +hvac_action: str
        +update_current_temperature(t)
    }
    class DoorLock {
        +lock()
        +unlock()
        +update_battery(level)
    }
    class SmartPlug {
        +update_load(watts)
    }
    class Camera
    class Blinds {
        +open()
        +close()
    }
    class MotionSensor
    class TemperatureSensor
    class SmokeDetector
    class ContactSensor

    HomeComponent <|-- Zone
    HomeComponent <|-- Device
    Zone o--> "*" HomeComponent
    Device ..> AttributeSpec
    Device <|-- Light
    Device <|-- Thermostat
    Device <|-- DoorLock
    Device <|-- SmartPlug
    Device <|-- Camera
    Device <|-- Blinds
    Device <|-- Sensor
    SwitchableMixin <|-- Light
    SwitchableMixin <|-- SmartPlug
    SwitchableMixin <|-- Camera
    Sensor <|-- MotionSensor
    Sensor <|-- TemperatureSensor
    Sensor <|-- SmokeDetector
    Sensor <|-- ContactSensor
    Zone ..> Room : build_home_tree()
```

## 4.2 Sınıf Diyagramı — Güvenlik (State) ve Kullanıcılar

```mermaid
classDiagram
    class SecuritySystem {
        -state: SecurityState
        -pin_hash: str
        -failed_attempts: int
        +mode: SecurityMode
        +is_armed: bool
        +arm_home(pin)
        +arm_away(pin)
        +disarm(pin)
        +handle_sensor(type, active, device_id)
        +tick()
        +seconds_remaining() int
        +change_pin(old, new)
        +admin_reset_lockout()
        -_transition(state)
        -_trigger(reason, device_id)
    }
    class SecurityState {
        <<abstract>>
        +mode: SecurityMode
        +arm_home(ctx)
        +arm_away(ctx)
        +disarm(ctx)
        +on_sensor(ctx, type, active, id)*
    }
    SecuritySystem o--> SecurityState
    SecurityState <|-- DisarmedState
    SecurityState <|-- ArmingState
    SecurityState <|-- ArmedHomeState
    SecurityState <|-- ArmedAwayState
    SecurityState <|-- PendingState
    SecurityState <|-- TriggeredState
    class ArmingState {
        +target: SecurityMode
        +deadline: datetime
        +on_tick(ctx, now)
    }
    class PendingState {
        +reason: str
        +deadline: datetime
        +on_tick(ctx, now)
    }

    class User {
        +id: str
        +name: str
        +role: Role
        +token_hash: str
        +create(id, name, role, token)$ tuple
        +verify_token(token) bool
        +can(Permission) bool
    }
    class Role {
        <<enumeration>>
        ADMIN
        MEMBER
        GUEST
    }
    class Permission {
        <<enumeration>>
        VIEW
        CONTROL_DEVICES
        CONTROL_SECURITY_DEVICES
        MANAGE_DEVICES
        MANAGE_AUTOMATIONS
        MANAGE_SECURITY
        MANAGE_USERS
    }
    User --> Role
    Role ..> Permission : ROLE_PERMISSIONS
```

## 4.3 Sınıf Diyagramı — Uygulama Katmanı

```mermaid
classDiagram
    direction TB
    class SmartHomeFacade {
        +control_device(id, attr, value, actor)
        +activate_scene(id, actor)
        +create_rule(data)
        +set_energy_mode(mode, actor)
        +arm_security(mode, pin)
        +undo()
        +redo()
        +dashboard()
    }
    class AuthorizationProxy {
        -target: SmartHomeFacade
        +user: User
        +__getattr__(name)
    }
    class EventBus {
        +subscribe(topic, handler)
        +publish(event)
    }
    class DeviceService
    class CommandInvoker
    class SceneService
    class RuleService
    class RuleEngine
    class ActionExecutor
    class EnergyManager
    class EnergyStrategy {
        <<abstract>>
        +plan(devices, service)* list~Command~
    }
    class SecurityService
    class NotificationService
    class NotificationHandler {
        <<abstract>>
        +set_next(h)
        +handle(n)
        +process(n)* bool
    }
    class DeviceRepository {
        <<port>>
    }
    class KeyValueStore {
        <<port>>
    }
    class NotificationChannel {
        <<port>>
    }

    AuthorizationProxy --> SmartHomeFacade : korur
    SmartHomeFacade --> DeviceService
    SmartHomeFacade --> CommandInvoker
    SmartHomeFacade --> SceneService
    SmartHomeFacade --> RuleService
    SmartHomeFacade --> RuleEngine
    SmartHomeFacade --> EnergyManager
    SmartHomeFacade --> SecurityService
    SmartHomeFacade --> NotificationService
    DeviceService --> DeviceRepository
    DeviceService --> EventBus
    SceneService --> KeyValueStore
    RuleService --> KeyValueStore
    RuleEngine --> RuleService
    RuleEngine --> ActionExecutor
    RuleEngine ..> EventBus : abone
    SecurityService ..> EventBus : abone
    NotificationService ..> EventBus : abone
    EnergyManager o--> "*" EnergyStrategy
    NotificationService --> NotificationHandler
    NotificationHandler --> NotificationChannel
```

## 4.4 Sıralama Diyagramı — İzinsiz Giriş Alarmı

```mermaid
sequenceDiagram
    autonumber
    actor M as Aile Üyesi
    participant F as Facade
    participant SS as SecurityService
    participant SM as SecuritySystem
    participant S as ArmedAwayState
    participant BUS as EventBus
    participant RE as RuleEngine
    participant SC as SceneService
    participant NS as NotificationService
    participant SMS as SMS Kanalı
    participant SIM as Simülatör

    M->>F: arm_security("away", "1234")
    F->>SS: arm("away", pin)
    SS->>SM: arm_away(pin)
    SM->>SM: _verify(pin) ✓
    SM->>S: (geçiş) ArmedAwayState
    SS->>BUS: SecurityModeChanged(disarmed→armed_away)
    BUS->>NS: "Alarm sistemi kurulu" (INFO → yalnızca inbox)

    SIM->>BUS: SensorReported(motion-salon, motion=True)
    BUS->>SS: _on_sensor
    SS->>SM: handle_sensor("motion_sensor", True)
    SM->>S: on_sensor(...)
    S->>SM: _trigger("izinsiz giriş")
    SS->>BUS: SecurityModeChanged(→triggered), AlarmTriggered
    BUS->>RE: AlarmTriggered → kural "Alarm → Panik sahnesi"
    RE->>SC: activate("panic")
    SC-->>BUS: DeviceStateChanged × N (tüm ışıklar, kamera kaydı)
    BUS->>NS: AlarmTriggered (CRITICAL)
    NS->>SMS: send("🚨 ALARM", ...)
```

## 4.5 Sıralama Diyagramı — Sahne Uygula ve Geri Al

```mermaid
sequenceDiagram
    autonumber
    actor U as Kullanıcı
    participant F as Facade
    participant SS as SceneService
    participant B as SceneBuilder
    participant I as CommandInvoker
    participant MC as MacroCommand
    participant C as SetAttributeCommand

    U->>F: create_scene("Film Gecesi", actions)
    F->>SS: builder(name)
    SS-->>F: SceneBuilder
    F->>B: .icon().set()...build()
    B->>B: doğrula (cihaz var mı, yazılabilir mi, aralık)
    B-->>F: Scene
    F->>SS: save(scene)

    U->>F: activate_scene(id)
    F->>SS: activate(id)
    SS->>MC: new MacroCommand([C1, C2, C3], best_effort)
    SS->>I: execute(MC)
    loop her alt komut
        MC->>C: execute() (önceki değer saklanır)
    end
    I->>I: undo yığınına ekle

    U->>F: undo()
    F->>I: undo()
    I->>MC: undo()
    loop ters sırada
        MC->>C: undo()
    end
```

## 4.6 Aktivite Diyagramı — Kural Motoru

```mermaid
flowchart TD
    A([Olay yayınlandı]) --> B{RuleFired mı?}
    B -- Evet --> Z([Yok say])
    B -- Hayır --> C[Tüm kuralları al]
    C --> D{Sıradaki kural}
    D -- Kalmadı --> Y([Bitti])
    D --> E{Etkin mi?}
    E -- Hayır --> D
    E -- Evet --> F{Tetikleyici eşleşiyor mu?}
    F -- Hayır --> D
    F -- Evet --> G{Bekleme süresinde mi?}
    G -- Evet --> D
    G -- Hayır --> H[RuleContext oluştur:<br/>olay, cihaz durumu, güvenlik modu, saat]
    H --> I{Koşul ağacı sağlanıyor mu?}
    I -- Hayır --> D
    I -- Evet --> J[last_fired_at, fire_count güncelle]
    J --> K[Eylemleri sırayla çalıştır]
    K --> L{Eylem hata verdi mi?}
    L -- Evet --> M[Hatayı günlüğe yaz, devam et]
    L -- Hayır --> N
    M --> N[RuleFired yayınla]
    N --> D
```

## 4.7 Bileşen Diyagramı

```mermaid
flowchart LR
    subgraph Sunum
        WEB["web/static<br/>«SPA»"]
        API["api<br/>«FastAPI»"]
    end
    subgraph Uygulama
        FAC["facade"]
        ACC["access"]
        CMD["commands"]
        SCN["scenes"]
        AUT["automation"]
        ENR["energy"]
        SEC["security"]
        NTF["notifications"]
        BUS["event_bus"]
        PRT(["ports"])
    end
    subgraph Domain
        DOM["devices · home · security · users · events"]
    end
    subgraph Altyapı
        PER["persistence"]
        VEN["vendors"]
        FAC2["factory"]
        SIM["simulation"]
        CH["channels"]
        CON["container"]
    end
    WEB -- REST/WS --> API --> ACC --> FAC
    FAC --> CMD & SCN & AUT & ENR & SEC & NTF
    CMD & SCN & AUT & ENR & SEC & NTF --> BUS
    Uygulama --> DOM
    PER & CH & FAC2 -. uygular .-> PRT
    VEN --> DOM
    CON --> FAC
```

## 4.8 Dağıtım Diyagramı

```mermaid
flowchart LR
    subgraph Client["İstemci Cihazı"]
        BR["Tarayıcı<br/>(Chrome / Safari / mobil)"]
    end
    subgraph Host["Ev Sunucusu (Raspberry Pi / PC / Docker)"]
        subgraph Container["Docker konteyneri: smarthome"]
            UV["uvicorn (ASGI)"]
            APP["smarthome uygulaması"]
            SIMU["Simülatör (asyncio görevi)"]
        end
        VOL[("Volume: /data/home.db")]
    end
    BR -- "HTTP :8000 / WebSocket" --> UV --> APP
    APP --- SIMU
    APP -- SQLite --> VOL
```
