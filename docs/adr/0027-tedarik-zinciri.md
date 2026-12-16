# ADR-0027: Tedarik zinciri güvenliği — kilit dosyası, pip-audit, SBOM, Dependabot

* **Durum:** Kabul edildi
* **Tarih:** 2026-12-16

## Bağlam

Kodumuzu ne kadar sağlamlaştırırsak sağlamlaştıralım, çalışma anında
çalışan kodun büyük kısmı bizim değil: FastAPI, Starlette, Pydantic,
uvicorn ve bunların bağımlılıkları (20 paket). Bağımlılıklar `>=` ile
tanımlıydı → iki Docker derlemesi farklı sürümler kurabiliyordu, bir
paketteki bilinen açık fark edilmiyordu, imajda ne olduğu listelenemiyordu.

## Karar

| Önlem | Ne sağlar? |
|---|---|
| `requirements.lock` (pip-compile `--generate-hashes`) | Tekrarlanabilir derleme; her dosya SHA-256 ile doğrulanır |
| Docker: `pip install --require-hashes`, uygulama `--no-deps` | İmaj yalnızca kilitteki, özeti tutan dosyaları kurar |
| CI `supply-chain` işi: `pip-audit` (çalışma + geliştirme) | Bilinen açık (CVE/GHSA) varsa CI kırılır |
| CycloneDX SBOM (`sbom.cdx.json`, CI artefaktı) | "İmajda ne var?" sorusunun makine-okunur cevabı |
| Dependabot (pip, GitHub Actions, Docker) | Güncellemeler haftalık PR olarak gelir, CI'dan geçer |
| `SECURITY.md` | Açık bildirme yolu, tehdit modeli, bilinen sınırlamalar |
| `tests/architecture/test_supply_chain.py` | Kilit ↔ `pyproject.toml` tutarlılığı, hash'siz paket yok, imaj kuralları |

### Neden "yeniden çöz ve karşılaştır" değil?

CI'da kilidi yeniden üretip farkı aramak, PyPI'ye her yeni sürüm çıktığında
CI'ı sebepsiz kırar. Bunun yerine uygunluk testi **anlamsal** tutarlılığı
denetler: `pyproject.toml`'daki her çalışma zamanı bağımlılığı kilitte var mı
ve sabitlenen sürüm kısıtı karşılıyor mu?

## Sonuçlar

* ✅ İlk tarama: kilitteki 20 pakette bilinen açık yok.
* ✅ Temiz sanal ortamda `--require-hashes` kurulumu + `pip check` doğrulandı.
* ⚠️ Kilit dosyası Linux içindir (uvloop vb. platforma özel paketler);
  Windows'ta geliştirme `pip install -e .` ile yapılır.
* ⚠️ GitHub Actions sürüm etiketiyle (`@v4`) sabitli; commit SHA ile
  sabitleme bir sonraki adım (Dependabot SHA'ları da günceller).
