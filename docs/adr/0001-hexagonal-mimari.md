# ADR-0001: Hexagonal (Ports & Adapters) mimari

* **Durum:** Kabul edildi
* **Tarih:** 2026-12-13

## Bağlam

Akıllı ev sistemi; farklı satıcıların cihazları, değişebilecek kalıcılık
teknolojisi, birden fazla sunum kanalı (web, REST, ileride mobil/sesli
asistan) ile çalışacak. Ders kapsamında da iş mantığının framework'ten
bağımsız test edilebilmesi isteniyor.

## Karar

Kodu dört pakete ayırıyoruz: `domain`, `application`, `infrastructure`,
`api`. Bağımlılıklar yalnızca içe doğru akar. Uygulama katmanı dış dünyaya
`ports.py`'deki soyut arayüzler aracılığıyla erişir; somut adaptörler
`infrastructure/container.py`'de (composition root) enjekte edilir.

## Alternatifler

* **Klasik 3 katman (Controller–Service–DAO):** Daha basit, ancak servisler
  genellikle ORM/framework tiplerine bağımlı hale gelir.
* **Framework merkezli (FastAPI + SQLAlchemy modelleri her yerde):** Hızlı
  başlangıç, ancak domain mantığı framework'e sızar ve birim test zorlaşır.
* **Mikroservisler (cihaz, kural, güvenlik ayrı servisler):** Bağımsız
  ölçeklenme sağlar; ancak tek bir ev sunucusunda çalışan sistem için ağ
  çağrıları, dağıtık hata yönetimi, servisler arası tutarlılık ve işletim
  yükü getirir. Hexagonal yapı, gerekirse bir alt sistemi (ör. kural motoru)
  port sınırından ayırıp servise dönüştürmeye zaten izin verir (YAGNI).

## Sonuçlar

* ✅ 118 birim testi hiçbir framework başlatmadan < 1 sn'de çalışır.
* ✅ SQLite ↔ bellek içi kalıcılık tek parametreyle değişir.
* ✅ Yeni bir sunum kanalı (CLI, gRPC) yalnızca facade'ı kullanarak eklenebilir.
* ⚠️ Küçük bir projede ek soyutlama katmanı ve dosya sayısı artışı.
