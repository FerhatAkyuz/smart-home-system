# Güvenlik Politikası

## Desteklenen sürümler

| Sürüm | Güvenlik düzeltmesi |
|---|---|
| 1.3.x | ✅ |
| 1.2.x | ✅ (yalnızca kritik) |
| < 1.2 | ❌ |

## Güvenlik açığı bildirimi

Lütfen açıkları **herkese açık issue olarak açmayın**. GitHub deposunda
**Security → Report a vulnerability** (özel güvenlik bildirimi) üzerinden
bildirin. Bildirimde şunlar yardımcı olur:

* etkilenen sürüm ve uç nokta / bileşen,
* yeniden üretme adımları veya kavram kanıtı,
* olası etki (ör. yetkisiz alarm kapatma, anahtar sızıntısı).

İlk yanıt hedefi 7 gün, düzeltme hedefi kritik açıklar için 30 gündür.

## Tehdit modeli (özet)

| Varlık | Tehdit | Önlem | Kaynak |
|---|---|---|---|
| Erişim anahtarları | Veritabanı sızıntısı | Yalnızca SHA-256 özeti saklanır; süre sonu, yenileme, iptal | ADR-0016 |
| Kimlik doğrulama | Kaba kuvvet | IP başına hız sınırı (429) | ADR-0009 |
| Alarm | PIN tahmini | Art arda 3 hatalı PIN'de kilit (`MAX_FAILED_ATTEMPTS = 3`), yalnızca yönetici açar | `domain/security.py` |
| Alarm | Konum sahteleme ile susturma | Otomasyon çalan alarmı (PENDING/TRIGGERED) kapatamaz | ADR-0018 |
| Yetki | Yetki atlatma | Tüm API çağrıları Protection Proxy'den geçer | `application/access/proxy.py` |
| İz | İnkâr / iz silme | Ayrı tabloda kalıcı denetim kaydı, yetkisiz denemeler dahil | ADR-0022 |
| Eşzamanlılık | Kayıp güncelleme | ETag / If-Match (412) | ADR-0013 |
| Girdi | Belgelenmemiş girdi biçimleri | Katı DTO tipleri + API sözleşme fuzzing'i | ADR-0024 |
| Tarayıcı | XSS, clickjacking | CSP, `X-Frame-Options`, çıktı kaçışı | ADR-0009 |
| Dışa aktarım | CSV/formül enjeksiyonu | `= + - @` ile başlayan hücreler kaçışlanır | `application/audit.py` |
| **Tedarik zinciri** | Ele geçirilmiş / değiştirilmiş paket | Hash'li kilit dosyası, `pip-audit`, SBOM, Dependabot | ADR-0027 |
| Eklentiler | Kötü amaçlı eklenti | Yalnızca güvenilen paketler; sürüm sözleşmesi, dar arayüz | ADR-0026 |

## Tedarik zinciri

* `requirements.lock` — çalışma zamanı bağımlılıklarının tamamı **sabit sürüm
  ve SHA-256 özeti** ile kilitlidir. Docker imajı `pip install --require-hashes`
  ile kurulur: PyPI'deki bir dosya değiştirilirse kurulum başarısız olur.
* CI'daki `supply-chain` işi her push'ta `pip-audit` ile bilinen açıkları
  tarar ve CycloneDX biçiminde **SBOM** (`sbom.cdx.json`) üretir.
* Dependabot pip, GitHub Actions ve Docker temel imajını haftalık izler.
* Kilit dosyasının `pyproject.toml` ile tutarlılığı ve imajın hash doğrulaması
  `tests/architecture/test_supply_chain.py` ile denetlenir.

Yerelde: `make audit`, `make sbom`, `make lock`.

## Bilinen sınırlamalar (demo kapsamı)

* `admin-token`, `member-token`, `guest-token` ve PIN `1234` **demo amaçlı
  herkese açık** değerlerdir. Gerçek kurulumda `SMARTHOME_ADMIN_TOKEN` ve
  `SMARTHOME_PIN` ortam değişkenleriyle değiştirilmeli, tohum verisi
  (`SMARTHOME_SEED=0`) kapatılmalıdır.
* Sunucu TLS sonlandırmaz; internete açılacaksa önüne TLS'li bir ters vekil
  (reverse proxy) konmalıdır.
* Eklentiler uygulamayla aynı süreçte ve yetkide çalışır (kum havuzu yok).
