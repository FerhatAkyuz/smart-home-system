# 🏠 Akıllı Ev Otomasyon Sistemi

> **Yazılım Tasarımı ve Mimarisi** dersi dönem projesi
> Hexagonal mimari · 17 GoF deseni · SOLID · 145 test · %98 kapsama · canlı web paneli

[![CI](https://github.com/FerhatAkyuz/smart-home-system/actions/workflows/ci.yml/badge.svg)](https://github.com/FerhatAkyuz/smart-home-system/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%20|%203.12%20|%203.13-blue)
![Coverage](https://img.shields.io/badge/coverage-98%25-brightgreen)
![License](https://img.shields.io/badge/license-MIT-green)

Bir evdeki ışık, termostat, kapı kilidi, priz, kamera, panjur ve
sensörlerin tek merkezden **izlenmesini, kontrol edilmesini,
kurallarla otomatikleştirilmesini ve korunmasını** sağlayan bir sistem.
Gerçek donanım yerine fiziksel ortamı taklit eden bir **simülatör** ile
birlikte gelir; kurduğunuz anda ev "yaşamaya" başlar.

![Panel](docs/images/panel.png)

---

## İçindekiler

- [Özellikler](#-özellikler)
- [Hızlı Başlangıç](#-hızlı-başlangıç)
- [Mimari](#-mimari)
- [Tasarım Desenleri](#-tasarım-desenleri)
- [Ekran Görüntüleri](#-ekran-görüntüleri)
- [Test](#-test)
- [Proje Yapısı](#-proje-yapısı)
- [Dokümantasyon](#-dokümantasyon)

---

## ✨ Özellikler

| Alan | Neler yapılabilir? |
|---|---|
| 💡 **Cihazlar** | 10 cihaz tipi: ışık (parlaklık/renk), termostat (histerezisli), kapı kilidi, akıllı priz (güç ölçümü), kamera, panjur + hareket/sıcaklık/duman/kapı-pencere sensörleri |
| 🏭 **Satıcı entegrasyonu** | Farklı protokollü "Lumi" ampulleri ve Fahrenheit kullanan "ThermoCo" termostatları adaptörlerle sisteme uyarlanır |
| 🏘️ **Ev topolojisi** | Ev → Kat → Oda → Cihaz ağacı; her seviyede toplam güç ve cihaz sayısı |
| ↶ **Geri al / Yinele** | Her işlem (sahneler ve enerji modları dahil) tek tıkla geri alınabilir; kim-ne-zaman denetim kaydı |
| 🎬 **Sahneler** | "İyi Geceler", "Film Gecesi"... Oluştur, kopyala, cihazların anlık durumundan yakala |
| ⚙️ **Otomasyon** | JSON kural dili: *olay/saat tetikleyici → VE/VEYA/DEĞİL koşul ağacı → eylemler*, bekleme süresi, haftanın günü |
| 🛡️ **Güvenlik** | Devre dışı / Evde / Dışarıda / Alarm durum makinesi, PIN (hash'li), 3 hatalı denemede kilitlenme, dumanda otomatik kapı açma |
| ⚡ **Enerji** | Anlık güç, oda/cihaz bazlı tüketim, günlük/aylık ₺ maliyet tahmini, Konfor/Eko/Dışarıda/Gece modları |
| 🔔 **Bildirimler** | Önem derecesine göre Uygulama → Push → E-posta → SMS yönlendirme, sessiz saatler |
| 👥 **Yetkilendirme** | Yönetici / Aile Üyesi / Misafir rolleri (misafir kilidi açamaz, alarmı kapatamaz) |
| 🌐 **API & Arayüz** | 48 uçlu REST API (Swagger), WebSocket ile canlı olay akışı, duyarlı Türkçe web paneli |
| 💾 **Kalıcılık** | Bellek içi veya SQLite (tek parametre) |
| 🐳 **Dağıtım** | Docker, docker-compose, GitHub Actions CI |

---

## 🚀 Hızlı Başlangıç

### Seçenek 1 — Python

```bash
git clone https://github.com/FerhatAkyuz/smart-home-system.git
cd smart-home-system
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

smarthome                    # bellek içi, simülasyon açık
smarthome --db data/home.db  # SQLite ile kalıcı
smarthome --no-sim           # simülatör kapalı
```

### Seçenek 2 — Docker

```bash
docker compose up --build
```

Ardından:

| Adres | Ne var? |
|---|---|
| http://127.0.0.1:8000 | 🏠 Web paneli |
| http://127.0.0.1:8000/docs | 📘 Etkileşimli API belgesi (Swagger) |

**Demo kullanıcıları** (giriş ekranında tek tıkla):

| Kullanıcı | Token | Rol | Alarm PIN |
|---|---|---|---|
| 👑 Ferhat | `admin-token` | Yönetici | `1234` |
| 👪 Aile Üyesi | `member-token` | Üye | `1234` |
| 🧳 Misafir | `guest-token` | Misafir | — |

### Denemeniz için senaryolar

1. **Geri alma:** Cihazlar'dan salon avizesinin parlaklığını değiştirin → sağ üstte **↶ Geri Al**.
2. **Sahne:** Panel'de **🎬 Film Gecesi** → salon ışıkları %15'e iner, panjur kapanır, TV açılır. Geri Al ile hepsi tek adımda eski haline döner.
3. **Alarm:** Güvenlik → PIN `1234` → **Dışarıda Kur** → **🚪 Ön kapı açıldı**. Alarm çalar, *Panik* sahnesi tüm ışıkları açar, kamera kayda başlar, SMS bildirimi gider.
4. **Yangın:** **🔥 Mutfakta duman** → alarm (devre dışıyken bile) + tahliye için ön kapı kilidi otomatik açılır.
5. **Yetki:** Misafir olarak giriş yapıp kapı kilidini açmayı deneyin → `403`.
6. **Kural yaz:** Otomasyon → JSON editöründe örneği kaydedin; Olay Akışı'nda `automation.rule_fired` olaylarını izleyin.

---

## 🏛 Mimari

**Hexagonal (Ports & Adapters) + olay güdümlü** mimari. İş mantığı
merkezde, framework'ler ve teknik detaylar dışarıda; bağımlılıklar
yalnızca içe doğru akar.

```mermaid
flowchart LR
    subgraph Dış Halka
        WEB[Web Paneli] --> API[FastAPI + WebSocket]
        SIM[Simülatör]
        DB[(SQLite)]
        VEN[Satıcı SDK'ları]
        CH[Push/E-posta/SMS]
    end
    subgraph Uygulama
        PX[AuthorizationProxy] --> FAC[SmartHomeFacade]
        FAC --> SVC[Servisler: Cihaz · Sahne · Kural · Enerji · Güvenlik · Bildirim]
        SVC <--> BUS((EventBus))
        SVC --> PORTS{{Portlar}}
    end
    subgraph Domain
        D[Device · Zone · SecuritySystem · User · Events]
    end
    API --> PX
    SIM --> SVC
    SVC --> D
    PORTS -.-> DB & CH
    VEN -.-> D
    BUS --> API
```

| Katman | Sorumluluk | Bağımlılık |
|---|---|---|
| `domain` | Cihazlar, ev ağacı, alarm durum makinesi, kullanıcılar, olaylar | Hiçbir şey (saf Python) |
| `application` | Kullanım senaryoları, desenler, **portlar** | Yalnızca `domain` |
| `infrastructure` | SQLite, satıcı adaptörleri, simülatör, bildirim kanalları, **DI konteyneri** | `application` portlarını uygular |
| `api` | REST, WebSocket, DTO'lar, hata eşleme | Yalnızca facade (proxy ile) |

Ayrıntılar: [docs/02-mimari.md](docs/02-mimari.md) — C4 modeli, sıralama
akışları, SOLID eşlemesi.

---

## 🧩 Tasarım Desenleri

| Yaratımsal | Yapısal | Davranışsal | Kurumsal / DDD |
|---|---|---|---|
| **Factory** (+Registry) — cihaz üretimi | **Adapter** — Lumi, ThermoCo | **Observer** — EventBus | **Repository** |
| **Builder** — sahne kurma | **Composite** — Ev→Kat→Oda→Cihaz, koşul ağacı | **Mediator** — EventBus | **Identity Map** |
| **Prototype** — sahne kopyalama | **Decorator** — Logging/Retry komutlar | **Command** — undo/redo, makro | **Specification** — kural koşulları |
| **Singleton** — ayarlar | **Facade** — SmartHomeFacade | **Strategy** — enerji modları | **Domain Events** |
| | **Proxy** — yetkilendirme | **State** — alarm sistemi | **Value Object** |
| | | **Template Method** — cihaz yazma akışı | **Dependency Injection** |
| | | **Chain of Responsibility** — bildirimler | **DTO** |
| | | **Interpreter** — JSON kural dili | |

Her desenin *hangi problemi çözdüğü*, *kodda nerede olduğu* ve *nasıl test
edildiği*: [docs/03-tasarim-desenleri.md](docs/03-tasarim-desenleri.md)

Kısa bir örnek — Specification + Composite ile koşul ağacı:

```python
cond = (AttributeCondition("temp-salon", "temperature", ">", 26)
        & ~SecurityModeCondition("armed_away")) | TimeWindowCondition("22:00", "06:00")
```

Kısa bir örnek — Protection Proxy ile bildirimsel yetki:

```python
class SmartHomeFacade:
    @requires(Permission.MANAGE_SECURITY)
    def arm_security(self, mode: str, pin: str) -> dict: ...

home = AuthorizationProxy(facade, misafir)
home.arm_security("away", "1234")   # PermissionDeniedError → HTTP 403
```

---

## 📸 Ekran Görüntüleri

| Cihazlar | Güvenlik (alarm anı) |
|---|---|
| ![Cihazlar](docs/images/cihazlar.png) | ![Güvenlik](docs/images/guvenlik.png) |

| Otomasyon | Enerji |
|---|---|
| ![Otomasyon](docs/images/otomasyon.png) | ![Enerji](docs/images/enerji.png) |

---

## 🧪 Test

```bash
pytest                                            # 145 test, ~1 sn
pytest --cov=smarthome --cov-report=term-missing  # %98 kapsama
```

| Seviye | Test | Ne doğrulanır? |
|---|---|---|
| Birim | 118 | Domain kuralları, desenler, repository'ler, adaptörler, simülatör |
| Entegrasyon | 15 | Facade + Proxy + tüm alt sistemler birlikte (alarm → panik sahnesi → SMS) |
| Uçtan uca | 12 | Gerçek HTTP istekleri ve WebSocket akışı |

Saat ve rastgelelik enjekte edildiği için tüm testler deterministiktir.
Test planı ve gereksinim–test izlenebilirliği: [docs/05-test-plani.md](docs/05-test-plani.md)

---

## 📁 Proje Yapısı

```
smart-home-system/
├── src/smarthome/
│   ├── domain/            # Cihazlar, ev ağacı, güvenlik (State), kullanıcılar, olaylar
│   ├── application/       # Portlar, EventBus, Command, Scene, Strategy, Kural motoru,
│   │                      # Bildirim zinciri, Proxy, Facade
│   ├── infrastructure/    # Factory, Adapter'lar, SQLite, simülatör, DI konteyneri, seed
│   ├── api/               # FastAPI router'ları, WebSocket, DTO'lar, hata eşleme
│   └── web/static/        # Tek sayfa kontrol paneli (HTML/CSS/JS)
├── tests/
│   ├── unit/              # 118 birim testi
│   └── integration/       # 27 entegrasyon / uçtan uca test
├── docs/
│   ├── 01-gereksinimler.md       # SRS: aktörler, kullanım senaryoları, FR/NFR
│   ├── 02-mimari.md              # Hexagonal, C4, akışlar, SOLID
│   ├── 03-tasarim-desenleri.md   # 24 desen kataloğu
│   ├── 04-uml.md                 # Sınıf, durum, sıralama, aktivite, bileşen, dağıtım
│   ├── 05-test-plani.md
│   ├── 06-api.md                 # REST API ve kural dili rehberi
│   └── adr/                      # Mimari karar kayıtları
├── Dockerfile · docker-compose.yml · Makefile
└── .github/workflows/ci.yml
```

---

## 📚 Dokümantasyon

| Belge | İçerik |
|---|---|
| [01 · Gereksinimler (SRS)](docs/01-gereksinimler.md) | Kapsam, aktörler, yetki matrisi, kullanım senaryoları, 24 FR + 11 NFR |
| [02 · Mimari](docs/02-mimari.md) | Hexagonal mimari, C4 modeli, önemli akışlar, SOLID, kalite taktikleri |
| [03 · Tasarım Desenleri](docs/03-tasarim-desenleri.md) | Her desen için problem → çözüm → konum → test |
| [04 · UML](docs/04-uml.md) | 8 diyagram türü (Mermaid) |
| [05 · Test Planı](docs/05-test-plani.md) | Strateji, kapsama, senaryo tablosu |
| [06 · API Rehberi](docs/06-api.md) | Uç noktalar, hata kodları, curl örnekleri, kural dili |
| [ADR'ler](docs/adr/) | 5 mimari karar ve gerekçeleri |

---

## ⚙️ Yapılandırma

| Ortam değişkeni | Varsayılan | Açıklama |
|---|---|---|
| `SMARTHOME_HOME_NAME` | Akıllı Evim | Ev adı |
| `SMARTHOME_DB` | *(boş)* | SQLite yolu; boşsa bellek içi |
| `SMARTHOME_SIMULATION` | 1 | Simülatör açık/kapalı |
| `SMARTHOME_TICK_SECONDS` | 2.0 | Simülasyon adım aralığı |
| `SMARTHOME_TARIFF` | 2.6 | Elektrik birim fiyatı (₺/kWh) |
| `SMARTHOME_PIN` | 1234 | Alarm PIN'i |
| `SMARTHOME_ADMIN_TOKEN` | admin-token | Yönetici erişim anahtarı |
| `SMARTHOME_SEED` | 1 | Demo ev verisi yüklensin mi |

> ⚠️ Demo anahtarları yalnızca yerel geliştirme içindir; gerçek kurulumda
> `SMARTHOME_ADMIN_TOKEN` ve `SMARTHOME_PIN` değiştirilmelidir.

---

## 👤 Geliştirici

**Ferhat Akyüz** — [@FerhatAkyuz](https://github.com/FerhatAkyuz)

Lisans: [MIT](LICENSE)
