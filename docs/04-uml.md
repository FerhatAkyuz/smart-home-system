# 4. UML Diyagramları

Use Case, sınıf, sıralama, aktivite, bileşen, dağıtım, durum makinesi ve
paket diyagramları UML 2 notasyonuna uyacak şekilde `docs/uml/src/` altındaki
betiklerle **koddaki gerçek adlardan** üretilir (SVG + PNG). 4.1–4.3'teki
ayrıntılı sınıf diyagramları [Mermaid](https://mermaid.js.org/) ile yazılmıştır
ve GitHub üzerinde doğrudan görüntülenir.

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

## 4.4 Sıralama Diyagramı — Alarmı Kur ve İzinsiz Giriş

![Sıralama diyagramı: alarm](uml/sira-alarm.png)

Yaşam çizgileri (`:Sınıf`), etkinlik çubukları, eşzamanlı (dolu uç) /
eşzamansız (açık uç) / dönüş (kesikli) mesajlar ve birleşik parçalar
(`alt` PIN doğru/hatalı, `opt` giriş gecikmesi doldu, `par` kural motoru ile
bildirim servisi aynı olayı paralel işler) UML 2 notasyonundadır.

## 4.5 Sıralama Diyagramı — Sahne Uygula ve Geri Al

![Sıralama diyagramı: sahne ve geri al](uml/sira-sahne.png)

`MacroCommand` ve `SetAttributeCommand` nesneleri `«create»` mesajıyla
yaratıldıkları anda başlar. `loop` her alt komut için, `alt` geri alma
çakışması (`UndoConflictError`, HTTP 409) için kullanılmıştır.

## 4.6 Aktivite Diyagramı — Kural Motoru

![Aktivite diyagramı: kural motoru](uml/aktivite-kural.png)

Üç kulvar (EventBus, RuleEngine, ActionExecutor · Scheduler); karar ve
birleşim düğümleri, koruma koşulları `[ ]`, akış sonu (⊗), etkinlik sonu ve
eylem listesi için `«iterative»` genişleme bölgesi.

## 4.7 Bileşen Diyagramı

![Bileşen diyagramı](uml/bilesen.png)

Top-soket (ball-and-socket) gösterimiyle hangi bileşenin hangi arayüzü
**sağladığı** ve hangisine **gerek duyduğu** görülür. Uygulama çekirdeği
yalnızca `application/ports.py` arayüzlerine bağımlıdır (Dependency Inversion).

## 4.8 Dağıtım Diyagramı

![Dağıtım diyagramı](uml/dagitim.png)

Düğümler (`«device»`), iç içe çalışma ortamları (`«executionEnvironment»`:
Docker → Python/uvicorn), yapıtlar (`«artifact»`) ve iletişim yolları.

## 4.9 Durum Makinesi Diyagramı — Güvenlik Sistemi

![Durum makinesi diyagramı](uml/durum-guvenlik.png)

`SecuritySystem` ve altı `SecurityState` alt sınıfı (State deseni). Geçişler
`olay [koruma] / eylem` biçimindedir; `Etkin` bileşik durumundan tek bir
`disarm(pin) [PIN doğru]` geçişi DISARMED'a döner. Zaman aşımlı durumlar
(ARMING 30 sn, PENDING 20 sn) `entry` / `do` iç etkinlikleriyle gösterilmiştir.

## 4.10 Paket Diyagramı — Katmanlar

![Paket diyagramı](uml/paket.png)

Oklardaki sayılar koddan ölçülmüş `from smarthome.<paket>` içe aktarma
sayılarıdır. Tüm bağımlılıklar içe (domain'e) doğrudur.

## Diyagramları yeniden üretmek

```bash
pip install playwright && playwright install chromium
cd docs/uml/src
for f in use_case sinif_1 sinif_2 sinif_3 sinif_4 sira_alarm sira_sahne \
         aktivite_kural bilesen dagitim durum_guvenlik paket; do python $f.py; done
```
