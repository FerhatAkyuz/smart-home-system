# Değişiklik Günlüğü

Biçim [Keep a Changelog](https://keepachangelog.com/tr/1.1.0/), sürümleme
[Semantic Versioning](https://semver.org/lang/tr/) esaslıdır.

## [1.3.0] — 2026-12-16 · "Evde yaşayanlar için"

Üçüncü öz eleştiri turu. Önceki turlar sistemin *iç kalitesini* artırdı; bu
tur iki soruya odaklandı: **"Evde yaşayan insanlar için sistem ne eksik?"** ve
**"Kodu hiç görmediğimiz girdiler, kullanıcılar ve bağımlılıklar karşısında ne kadar sağlam?"**

| # | Sorun (v1.2) | Çözüm (v1.3) | Belge |
|---|---|---|---|
| 1 | Sistem evde kim olduğunu bilmiyordu; alarmı kurmayı unutmak en sık açıktı | Varlık takibi (`Household`), son kişi çıkınca otomatik alarm, ilk gelende (alarm çalmıyorsa) kapanma; `{"presence": "home"}` koşulu | ADR-0018 |
| 2 | Tatilde ev günlerce karanlık kalıp boş olduğunu belli ediyordu | Tatil modu: her akşam farklı ama tekrar üretilebilir ışık planı, elle yakılan ışığa dokunmaz | ADR-0019 |
| 3 | Işıklar yalnızca anında açılıp kapanıyordu | Yumuşak geçiş (algısal eğri), elle müdahalede iptal, hafta içi 06:45 uyandırma ışığı | ADR-0020 |
| 4 | "Dün gece ev nasıldı?" sorusu cevapsızdı | Zamanda yolculuk: olayları ters oynatarak geçmiş durum; eksik geçmiş açıkça belirtilir | ADR-0021 |
| 5 | Alarmı kimin kapattığı, kimin yetkisiz deneme yaptığı kaydedilmiyordu | Kalıcı denetim kaydı (proxy'de tek geçiş noktası), yetkisiz denemeler, maskeleme, CSV | ADR-0022 |
| 6 | Fatura sürpriz oluyordu | Aylık enerji bütçesi, ay sonu tahmini, aşımdan **önce** uyarı, isteğe bağlı otomatik Eko | ADR-0023 |
| 7 | API'nin hiç düşünülmemiş girdilere tepkisi bilinmiyordu | Schemathesis ile 75 işlemde sözleşme fuzzing'i → **3 sınıf sözleşme ihlali bulundu** | ADR-0024 |
| 8 | Arayüzün erişilebilirliği hiç ölçülmemişti | axe-core: 38 WCAG ihlali → 0; **menü klavyeyle hiç kullanılamıyordu** → düzeltildi | ADR-0025 |
| 9 | Yeni cihaz türü çekirdeği değiştirmeyi gerektiriyordu | Entry point tabanlı eklenti mimarisi, açık uçlu `DeviceKind`, örnek hava temizleyici paketi | ADR-0026 |
| 10 | Bağımlılıklar sabitlenmemiş, açıkları taranmıyordu | Hash'li kilit dosyası, `pip-audit`, CycloneDX SBOM, Dependabot, `SECURITY.md` | ADR-0027 |

### Bu turda bulunan ve düzeltilen hatalar
- **Enerji:** gece yarısını aşan ölçüm aralığının tamamı yeni güne yazılıyordu (bütçe testleri).
- **API sözleşmesi:** tarih parametreleri Unix zamanı sayısı, boolean alanlar `1`/`"true"`,
  sayısal alanlar `"100"` metni kabul ediyordu (Schemathesis negatif mod). İstek DTO'ları katı moda alındı.
- **Erişilebilirlik:** menü bağlantılarında `href` yoktu, klavye kullanıcısı sayfa değiştiremiyordu;
  32 etiketsiz kontrol; kırmızı düğmede 3,9:1 kontrast.
- **Eklentiler:** SQLite'ta türü bilinmeyen cihaz açılışı çökertiyordu → "uykuda" cihaz.
- **Arayüz:** bütçe kutusu `step=10` yüzünden 750 gibi tutarları reddediyordu.
- **Testler:** güneşe bağlı testler makinenin saat dilimine bağımlıydı; CI'da (UTC) kırılıyordu.
  Matrise UTC+14 eklendi.
- **Denetim:** yetkisiz denemede hedef bilgisi kaydedilmiyordu.

### Sayılarla
- Testler: 283 → **559** (birim 275, entegrasyon 114, fuzz 122, tarayıcı 16, mimari 14, özellik 12, performans 6); kapsama %98
- REST işlemleri: 60 → **75**
- ADR: 17 → **27**
- CI işleri: lint, test (3 Python × 2 saat dilimi), **fuzz**, **supply-chain**, e2e (+erişilebilirlik), docker

## [1.2.0] — 2026-12-14 · "Ölç, kanıtla, sertleştir"

İkinci öz eleştiri turu. Bu sefer yalnızca eksikler değil, ölçülmemiş
iddialar ve test edilmemiş varsayımlar da sorgulandı: performans ölçüldü,
özellik tabanlı testler 3 gerçek hata buldu.

| # | Sorun (v1.1) | Çözüm (v1.2) | Belge |
|---|---|---|---|
| 1 | Pili biten sensör sessizce susuyor, sistem fark etmiyordu; kilit pili uyarısı yoktu | `DeviceHealthMonitor`: son görülme, nabız (`DeviceHeartbeat`), sessiz sensör → çevrimdışı, histerezisli pil uyarıları | ADR-0011 |
| 2 | Bekleyen gecikmeli eylemler yeniden başlatmada kayboluyordu (ışık açık kalıyordu) | Veri olarak tanımlı kalıcı işler (`schedule_task`), `restore()`, gecikme toleransı | ADR-0007 |
| 3 | "Akşam" sabit saatle yazılıyor, mevsimle kayıyordu | NOAA gün doğumu/batımı hesabı, `{"sun": "sunset"}` tetikleyicisi, `{"sun": "dark"}` koşulu | ADR-0012 |
| 4 | Eşzamanlı iki kullanıcıda son yazan kazanıyordu (kayıp güncelleme) | Cihaz sürümü, `ETag` / `If-Match`, 412 `VERSION_CONFLICT` | ADR-0013 |
| 5 | Ağ kopunca tekrarlanan istek işlemi iki kez çalıştırıyordu | `Idempotency-Key` middleware | ADR-0014 |
| 6 | Kurulum kaybolunca her şey elle yeniden giriliyordu | Ya-hep-ya-hiç doğrulamalı yedekleme/geri yükleme | ADR-0015 |
| 7 | Anahtarlar sonsuza kadar geçerliydi, iptal edilemiyordu | Süre sonu, yenileme, iptal | ADR-0016 |
| 8 | Kural yazmak JSON bilgisi gerektiriyordu | Görsel kural oluşturucu + Playwright e2e testleri | — |
| 9 | Testler yalnızca elle seçilmiş örneklerdi | Hypothesis ile 11 değişmez testi → **3 gerçek hata bulundu ve düzeltildi** (Memento tabanlı geri alma) | ADR-0017, ADR-0003 |
| 10 | NFR-08 "< 50 ms" hiç ölçülmemişti | Ölçüm betiği; kural motorunda bulunan darboğaz önbellek + konu indeksiyle **62×** hızlandı; gerileme testleri | 07-performans |

### Sayılarla
- Testler: 207 → **283** (birim 200, entegrasyon 55, mimari 9, özellik 11, performans 6, tarayıcı 2), kapsama %98
- REST uç noktaları: 53 → **60**
- ADR: 10 → **17**
- 500 kuralla sensör olayı: p50 7,09 ms → **0,11 ms**

## [1.1.0] — 2026-12-13 · "Kendini eleştiren sürüm"

v1.0 tamamlandıktan sonra proje eleştirel gözle yeniden incelendi:
*"Bu proje nasıl daha iyi olur?"* Bulunan 10 eksik aşağıdaki gibi giderildi.

| # | Sorun (v1.0) | Çözüm (v1.1) | Belge |
|---|---|---|---|
| 1 | Geri alma yığını herkese ortaktı; misafir yöneticinin işlemini geri alabiliyor, geri alma başkasının daha yeni değişikliğini eziyordu | Kullanıcı başına undo/redo yığını + `UndoConflictError` (409) ile çakışma tespiti | ADR-0003 |
| 2 | Alarm kurulduğu an aktifti, girişte anında çalıyordu | `ARMING` (çıkış) ve `PENDING` (giriş) gecikmeli durumlar, canlı geri sayım | ADR-0006 |
| 3 | "N dk hareket yoksa kapat" ifade edilemiyordu; saat olayları simülatöre bağlıydı | `Scheduler`: gecikmeli eylemler (`delay_seconds`, yeniden tetiklenince süre sıfırlanır), uygulama kalp atışı | ADR-0007 |
| 4 | Hayalet cihaza işaret eden kurallar kaydedilebiliyordu; birbirini tetikleyen kurallar yalnızca kaskad sınırıyla duruyordu | `RuleValidator`: referans doğrulama + bağımlılık grafiğinde DFS ile döngü tespiti | 03-desenler §17b |
| 5 | Günlük enerji "anlık güç × 24" ile tahmin ediliyordu (10 kat oynuyordu) | `EnergyMeter`: gücün zaman üzerinden entegrali, cihaz bazlı kWh, kalıcı sayaç | ADR-0008 |
| 6 | Erişim anahtarları veritabanında düz metindi; kaba kuvvete sınır yoktu | SHA-256 token hash + otomatik göç, IP bazlı hız sınırı (429), güvenlik başlıkları + CSP | ADR-0009 |
| 7 | Olay geçmişi bellekteydi, yeniden başlatmada kayboluyordu | `EventStore` portu + indeksli SQLite adaptörü, filtrelenebilir sorgu | ADR-0010 |
| 8 | Bağımlılık kuralı yalnızca belgede yazıyordu | AST tabanlı mimari uygunluk testleri CI'da kuralı zorunlu kılar | 02-mimari |
| 9 | Statik analiz yoktu | ruff (lint + biçim + bandit) + mypy, CI lint işi, pre-commit | — |
| 10 | Sistem dışarıdan izlenemiyordu | Prometheus `/api/metrics`, `X-Request-ID`, `Server-Timing`, erişim günlüğü | 06-api |

### Sayılarla
- Testler: 145 → **207** (mimari uygunluk testleri dahil), kapsama %98
- REST uç noktaları: 48 → **53**
- ADR: 5 → **10**
- Statik analiz: ruff + mypy hatasız

## [1.0.0] — 2026-12-13

İlk sürüm: Hexagonal mimari, 17 GoF deseni, 10 cihaz tipi, sahneler,
otomasyon kuralları, alarm sistemi, enerji modları, RBAC, REST + WebSocket,
web paneli, simülatör, Docker ve CI.
