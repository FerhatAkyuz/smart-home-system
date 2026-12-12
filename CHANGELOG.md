# Değişiklik Günlüğü

Biçim [Keep a Changelog](https://keepachangelog.com/tr/1.1.0/), sürümleme
[Semantic Versioning](https://semver.org/lang/tr/) esaslıdır.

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
