# 🏠 Akıllı Ev Otomasyon Sistemi

> **Yazılım Tasarımı ve Mimarisi** dersi dönem projesi
> Hexagonal mimari · 18 GoF deseni · SOLID · 559 test (fuzz, özellik tabanlı, erişilebilirlik dahil) · %98 kapsama · eklenti mimarisi · WCAG 2.1 AA · canlı web paneli

[![CI](https://github.com/FerhatAkyuz/smart-home-system/actions/workflows/ci.yml/badge.svg)](https://github.com/FerhatAkyuz/smart-home-system/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%20|%203.12%20|%203.13-blue)
![Coverage](https://img.shields.io/badge/coverage-98%25-brightgreen)
![Tests](https://img.shields.io/badge/tests-559-brightgreen)
![WCAG](https://img.shields.io/badge/WCAG%202.1-AA-blue)
![Lint](https://img.shields.io/badge/lint-ruff%20%2B%20mypy-261230)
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
- [v1.3: Evde Yaşayanlar İçin](#-v13-evde-yaşayanlar-için)
- [v1.2: Ölç, Kanıtla, Sertleştir](#-v12-ölç-kanıtla-sertleştir)
- [v1.1: Kendini Eleştiren Sürüm](#-v11-kendini-eleştiren-sürüm)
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
| 🩺 **Cihaz sağlığı** | Son görülme takibi, sessiz kalan sensörü otomatik çevrimdışı işaretleme, düşük/kritik pil uyarıları |
| 🏭 **Satıcı entegrasyonu** | Farklı protokollü "Lumi" ampulleri ve Fahrenheit kullanan "ThermoCo" termostatları adaptörlerle sisteme uyarlanır |
| 🏘️ **Ev topolojisi** | Ev → Kat → Oda → Cihaz ağacı; her seviyede toplam güç ve cihaz sayısı |
| ↶ **Geri al / Yinele** | Kullanıcıya özel geçmiş; sahneler ve enerji modları dahil tek tıkla geri alma; başkasının daha yeni değişikliğini ezmeyen çakışma tespiti |
| 🎬 **Sahneler** | "İyi Geceler", "Film Gecesi"... Oluştur, kopyala, cihazların anlık durumundan yakala |
| ⚙️ **Otomasyon** | **Görsel kural oluşturucu** veya JSON kural dili: *olay / saat / gün doğumu-batımı → VE/VEYA/DEĞİL koşul ağacı → eylemler*; yeniden başlatmaya dayanıklı gecikmeli eylemler, referans doğrulama ve **sonsuz döngü tespiti** |
| 🏠 **Varlık & tatil** | Evde kim var? Son kişi çıkınca alarm otomatik kurulur, ilk gelende kapanır; tatil modunda ışıklar her akşam farklı saatlerde yanıp söner |
| 🛡️ **Güvenlik** | 6 durumlu alarm makinesi (çıkış/giriş gecikmeli), PIN (hash'li), 3 hatalı denemede kilitlenme, dumanda otomatik kapı açma; hash'li API anahtarları, hız sınırı, CSP |
| ⚡ **Enerji** | Gerçek kWh sayacı (güç × zaman entegrali), cihaz bazlı tüketim, ölçüme dayalı ₺ maliyet tahmini, Konfor/Eko/Dışarıda/Gece modları; **aylık bütçe** ve aşımdan önce uyarı |
| 🔔 **Bildirimler** | Önem derecesine göre Uygulama → Push → E-posta → SMS yönlendirme, sessiz saatler |
| 👥 **Yetkilendirme** | Yönetici / Aile Üyesi / Misafir rolleri (misafir kilidi açamaz, alarmı kapatamaz) |
| 🌅 **Yumuşak geçiş** | Işıkları süre içinde algısal eğriyle aç/kapat; hafta içi 06:45 gün doğumu simülasyonlu uyandırma |
| ⏪ **Zamanda yolculuk** | "Dün gece 23:00'te ev nasıldı?" — olaylar ters oynatılarak geçmiş durum ve o andan bu yana değişenler |
| 📋 **Denetim kaydı** | Kim, neyi, hangi sonuçla yaptı — yetkisiz denemeler dahil; kalıcı, CSV dışa aktarım |
| 🧩 **Eklentiler** | Yeni cihaz türleri çekirdeğe dokunmadan pip paketiyle eklenir (örnek: hava temizleyici) |
| 🌐 **API & Arayüz** | 75 işlemli REST API (Swagger), WebSocket ile canlı olay akışı, duyarlı Türkçe web paneli, **klavyeyle tam kullanım (WCAG 2.1 AA)** |
| 💾 **Kalıcılık** | Bellek içi veya SQLite (tek parametre); kalıcı olay geçmişi; **yedekleme / geri yükleme** (ya hep ya hiç) |
| 🔒 **API sağlamlığı** | İyimser kilitleme (`ETag`/`If-Match`), `Idempotency-Key`, süreli ve iptal edilebilir erişim anahtarları |
| 📈 **Gözlemlenebilirlik** | Prometheus `/api/metrics`, `X-Request-ID`, istek süresi, erişim günlüğü |
| 🐳 **Dağıtım** | Docker (hash doğrulamalı bağımlılıklar), docker-compose, GitHub Actions CI, SBOM, Dependabot |

---

## 🏡 v1.3: Evde Yaşayanlar İçin

Üçüncü öz eleştiri turunun soruları: *"Evde yaşayan insanlar için sistem ne
eksik?"* ve *"Görmediğimiz girdiler, kullanıcılar ve bağımlılıklar karşısında
ne kadar sağlam?"*

| # | v1.2'deki sorun | v1.3 çözümü |
|---|---|---|
| 1 | Sistem evde kim olduğunu bilmiyordu | Varlık takibi + son kişi çıkınca otomatik alarm |
| 2 | Tatilde ev boş olduğunu belli ediyordu | Tatil modu (her akşam farklı ışık planı) |
| 3 | Işıklar yalnızca anında açılıp kapanıyordu | Yumuşak geçiş + uyandırma ışığı |
| 4 | "Dün gece ev nasıldı?" cevapsızdı | Zamanda yolculuk (ters oynatma) |
| 5 | Kimin ne yaptığı kalıcı kaydedilmiyordu | Denetim kaydı (yetkisiz denemeler dahil) |
| 6 | Fatura sürpriz oluyordu | Aylık enerji bütçesi ve erken uyarı |
| 7 | API'nin beklenmedik girdilere tepkisi bilinmiyordu | Schemathesis fuzzing → **3 sözleşme ihlali bulundu** |
| 8 | Erişilebilirlik ölçülmemişti | axe-core: 38 ihlal → 0; **menü klavyeyle kullanılamıyordu** → düzeltildi |
| 9 | Yeni cihaz türü çekirdeği değiştirmeyi gerektiriyordu | Eklenti mimarisi (entry points) |
| 10 | Bağımlılıklar sabitlenmemiş, taranmıyordu | Hash'li kilit, pip-audit, SBOM, Dependabot |

![Varlık takibi ve tatil modu](docs/images/varlik-ve-tatil-modu.png)

![Zamanda yolculuk](docs/images/zamanda-yolculuk.png)

Bu turda testlerin yakaladığı hatalar: gece yarısını aşan enerji ölçümü
yanlış güne yazılıyordu; API `"100"` metnini ve `1`'i sayı/boolean sayıyordu;
güneşe bağlı testler CI'ın saat diliminde kırılıyordu. Ayrıntılar:
[CHANGELOG.md](CHANGELOG.md) · [SECURITY.md](SECURITY.md)

---

## 🔬 v1.2: Ölç, Kanıtla, Sertleştir

İkinci öz eleştiri turunda yalnızca eksikler değil, **ölçülmemiş iddialar**
ve **test edilmemiş varsayımlar** da sorgulandı:

| # | v1.1'deki sorun | v1.2 çözümü |
|---|---|---|
| 1 | Pili biten sensör sessizce susuyordu | Cihaz sağlık izleyicisi + pil uyarıları |
| 2 | Gecikmeli eylemler yeniden başlatmada kayboluyordu | Kalıcı zamanlayıcılar |
| 3 | "Akşam" sabit saatle yazılıyordu | Gün doğumu/batımı tetikleyicileri (NOAA hesabı) |
| 4 | Eşzamanlı düzenlemede son yazan kazanıyordu | İyimser kilitleme (ETag / If-Match) |
| 5 | Tekrarlanan istek iki kez çalışıyordu | Idempotency-Key |
| 6 | Kurulum kaybolunca her şey elle giriliyordu | Yedekleme / geri yükleme |
| 7 | Anahtarlar sonsuza kadar geçerliydi | Süre sonu, yenileme, iptal |
| 8 | Kural yazmak JSON gerektiriyordu | Görsel kural oluşturucu |
| 9 | Testler yalnızca örneklere dayanıyordu | Hypothesis → **3 gerçek hata bulundu, düzeltildi** |
| 10 | "< 50 ms" iddiası ölçülmemişti | Ölçüldü; kural motoru **62×** hızlandı |

![Görsel kural oluşturucu](docs/images/kural-olusturucu.png)

Ayrıntılar: [CHANGELOG.md](CHANGELOG.md) · [docs/07-performans.md](docs/07-performans.md)

---

## 🔁 v1.1: Kendini Eleştiren Sürüm

v1.0 bittikten sonra proje kendine *"nasıl daha iyi olur?"* diye soruldu ve
bulunan 10 eksik giderildi. Her biri ayrı commit, test ve (gerekirse) ADR ile:

| # | v1.0'daki sorun | v1.1 çözümü |
|---|---|---|
| 1 | Misafir, yöneticinin işlemini geri alabiliyordu | Kullanıcı bazlı undo + çakışma tespiti |
| 2 | Alarm girişte anında çalıyordu | Çıkış/giriş gecikmesi (ARMING, PENDING) |
| 3 | "Hareket yoksa kapat" yazılamıyordu | Zamanlayıcı + gecikmeli eylemler |
| 4 | Hatalı/döngüsel kurallar kaydedilebiliyordu | Referans doğrulama + DFS döngü analizi |
| 5 | Enerji maliyeti anlık güçle tahmin ediliyordu | Gerçek kWh sayacı |
| 6 | Anahtarlar düz metin saklanıyordu | Hash'li anahtar, hız sınırı, CSP |
| 7 | Olay geçmişi yeniden başlatınca kayboluyordu | EventStore portu + SQLite |
| 8 | Mimari kurallar yalnızca belgedeydi | AST tabanlı mimari uygunluk testleri |
| 9 | Statik analiz yoktu | ruff + mypy + pre-commit + CI |
| 10 | Sistem izlenemiyordu | Prometheus metrikleri, istek kimliği |

Ayrıntılar: [CHANGELOG.md](CHANGELOG.md)

---

## 🚀 Hızlı Başlangıç

### Seçenek 1 — Python

```bash
git clone https://github.com/FerhatAkyuz/smart-home-system.git
cd smart-home-system
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"

python -m smarthome                    # bellek içi, simülasyon açık
python -m smarthome --db data/home.db  # SQLite ile kalıcı
python -m smarthome --no-sim           # simülatör kapalı
```

> **Windows notu:** `Activate.ps1` "running scripts is disabled" hatası verirse önce
> `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` çalıştırın. `smarthome` komutu
> bulunamazsa `python -m smarthome` her zaman çalışır.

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
3. **Alarm:** Güvenlik → PIN `1234` → **Dışarıda Kur** → 30 sn çıkış geri sayımı → **🚪 Ön kapı açıldı** → 20 sn içinde PIN girmezseniz alarm çalar, *Panik* sahnesi tüm ışıkları açar, kamera kayda başlar, SMS bildirimi gider. (Demo için kısaltmak: `SMARTHOME_EXIT_DELAY=5 SMARTHOME_ENTRY_DELAY=10`)
4. **Yangın:** **🔥 Mutfakta duman** → alarm (devre dışıyken bile) + tahliye için ön kapı kilidi otomatik açılır.
5. **Yetki:** Misafir olarak giriş yapıp kapı kilidini açmayı deneyin → `403`.
6. **Kural yaz:** Otomasyon → JSON editöründe örneği kaydedin; Olay Akışı'nda `automation.rule_fired` olaylarını izleyin. Bekleyen gecikmeli eylemler "Bekleyen Zamanlayıcılar" kartında geri sayar.
7. **Döngü tespiti:** "A ışığı değişince B'yi aç" ve "B değişince A'yı aç" kurallarını kaydetmeyi deneyin → `422: Kurallar sonsuz döngü oluşturuyor: A → B → A`.
8. **Çakışma:** Üye olarak bir ışığı %30 yapın, yönetici olarak %60 yapın, üye olarak Geri Al → `409 UNDO_CONFLICT` (yöneticinin değişikliği ezilmez).
9. **Görsel kural:** Otomasyon → 🧩 Görsel → "Salon Hareket → Salon Avize aç, 600 sn sonra kapat" kuralını formla kurun; altta oluşan JSON'u izleyin.
10. **Yedek:** Kullanıcılar → ⬇️ Yedeği indir; dosyayı geri yüklerken önce özet ve onay gelir.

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
| | | **Interpreter** — JSON kural dili | **Optimistic Lock** (v1.2) |
| | | **Memento** — yan etkili geri alma, yedek (v1.2) | |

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
pytest                                            # 559 test (fuzz + e2e dahil)
pytest --cov=smarthome --cov-report=term-missing  # %98 kapsama
make check                                        # ruff + mypy + testler (CI ile aynı)
python benchmarks/run.py --sqlite                 # performans ölçümü
pip install -e ".[e2e]" && playwright install chromium && pytest tests/e2e  # tarayıcı + erişilebilirlik
make fuzz                                         # API sözleşme fuzzing'i (işlem başına 50 örnek)
make audit && make sbom                           # bilinen açık taraması + CycloneDX SBOM
```

| Seviye | Test | Ne doğrulanır? |
|---|---|---|
| Birim | 275 | Domain kuralları, desenler, repository'ler, adaptörler, zamanlayıcı, enerji sayacı ve bütçe, güneş, varlık, tatil planı, yumuşak geçiş, zamanda yolculuk, denetim, eklenti yükleyici |
| Entegrasyon / uçtan uca | 114 | Facade + Proxy + tüm alt sistemler; HTTP, WebSocket, güvenlik, iyimser kilit, idempotency, anahtar yaşam döngüsü, sözleşme katılığı, eklenti cihazı |
| API sözleşme fuzzing'i (Schemathesis) | 122 | 75 işlemde pozitif mod (asla 5xx) ve negatif mod (şemayı ihlal eden girdi reddedilir) |
| Tarayıcı (Playwright) | 16 | Görsel kural oluşturucu; 10 sayfada **sıfır WCAG 2.1 AA ihlali** (axe-core), yalnızca klavyeyle gezinme |
| Mimari uygunluk | 14 | Katman bağımlılık kuralı (AST) + tedarik zinciri kuralları (kilit dosyası, hash, imaj) |
| Özellik tabanlı (Hypothesis) | 12 | De Morgan, JSON gidiş-dönüş, tam geri alma, enerji sayacı, tatil planı değişmezleri... |
| Performans | 6 | NFR-08 (< 50 ms) ve kural motoru ölçeklenmesi için gerileme testleri |

CI test matrisi 3 Python sürümü × 2 saat dilimi (UTC ve UTC+14) ile koşar.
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
│   ├── unit/              # 275 birim testi
│   ├── integration/       # 114 entegrasyon / uçtan uca test
│   ├── fuzz/              # 122 Schemathesis sözleşme testi
│   ├── e2e/               # 16 Playwright testi (kural oluşturucu + erişilebilirlik)
│   ├── architecture/      # 14 mimari ve tedarik zinciri uygunluk testi
│   ├── property/          # 12 Hypothesis özellik testi
│   └── performance/       # 6 performans gerileme testi
├── examples/plugins/      # Örnek eklenti paketi (hava temizleyici)
├── benchmarks/            # Performans ölçüm betiği
├── docs/
│   ├── 01-gereksinimler.md       # SRS: aktörler, kullanım senaryoları, FR/NFR
│   ├── 02-mimari.md              # Hexagonal, C4, akışlar, SOLID
│   ├── 03-tasarim-desenleri.md   # 28 desen kataloğu
│   ├── 04-uml.md                 # Sınıf, durum, sıralama, aktivite, bileşen, dağıtım
│   ├── 05-test-plani.md
│   ├── 06-api.md                 # REST API ve kural dili rehberi
│   ├── 07-performans.md          # Ölçümler, darboğaz analizi
│   └── adr/                      # 27 mimari karar kaydı
├── CHANGELOG.md · SECURITY.md
├── requirements.lock      # hash'li çalışma zamanı kilit dosyası
├── Dockerfile · docker-compose.yml · Makefile · .pre-commit-config.yaml
└── .github/               # CI (lint, test, fuzz, supply-chain, e2e, docker) + Dependabot
```

---

## 📚 Dokümantasyon

| Belge | İçerik |
|---|---|
| [01 · Gereksinimler (SRS)](docs/01-gereksinimler.md) | Kapsam, aktörler, yetki matrisi, kullanım senaryoları, 43 FR + 17 NFR |
| [02 · Mimari](docs/02-mimari.md) | Hexagonal mimari, C4 modeli, önemli akışlar, SOLID, kalite taktikleri |
| [03 · Tasarım Desenleri](docs/03-tasarim-desenleri.md) | Her desen için problem → çözüm → konum → test |
| [04 · UML](docs/04-uml.md) | 8 diyagram türü (Mermaid) |
| [05 · Test Planı](docs/05-test-plani.md) | Strateji, kapsama, senaryo tablosu |
| [06 · API Rehberi](docs/06-api.md) | Uç noktalar, hata kodları, curl örnekleri, kural dili, Prometheus |
| [07 · Performans](docs/07-performans.md) | Gecikme ölçümleri, kural motoru darboğazı ve 62× iyileştirme |
| [ADR'ler](docs/adr/) | 27 mimari karar ve gerekçeleri |
| [SECURITY.md](SECURITY.md) | Açık bildirme, tehdit modeli, tedarik zinciri |
| [CHANGELOG](CHANGELOG.md) | Sürüm geçmişi ve her turun iyileştirmeleri |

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
| `SMARTHOME_EXIT_DELAY` | 30 | Alarm çıkış gecikmesi (sn) |
| `SMARTHOME_ENTRY_DELAY` | 20 | Alarm giriş gecikmesi (sn) |
| `SMARTHOME_SENSOR_TIMEOUT` | 180 | Sessiz sensörün çevrimdışı sayılma süresi (sn) |
| `SMARTHOME_TOKEN_TTL_DAYS` | 90 | Yeni erişim anahtarlarının ömrü (gün, 0 = süresiz) |
| `SMARTHOME_LATITUDE` / `SMARTHOME_LONGITUDE` | 41.0082 / 28.9784 | Gün doğumu/batımı için konum (varsayılan İstanbul) |
| `SMARTHOME_UTC_OFFSET` | (sistem) | Saat dilimi farkı (ör. 3) |
| `SMARTHOME_AUTO_ARM` | 1 | Son kişi çıkınca alarmı kur, ilk gelende kapat |
| `SMARTHOME_PLUGINS` | *(boş)* | Kurulu entry point'lere ek eklentiler (`modül:register,...`) |

> ⚠️ Demo anahtarları yalnızca yerel geliştirme içindir; gerçek kurulumda
> `SMARTHOME_ADMIN_TOKEN` ve `SMARTHOME_PIN` değiştirilmelidir.

---

## 👤 Geliştirici

**Ferhat Akyüz** — [@FerhatAkyuz](https://github.com/FerhatAkyuz)

Lisans: [MIT](LICENSE)
