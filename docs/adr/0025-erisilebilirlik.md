# ADR-0025: Erişilebilirlik — WCAG 2.1 AA

* **Durum:** Kabul edildi
* **Tarih:** 2026-12-16

## Bağlam

Akıllı ev, evde yaşayan **herkesin** kullanacağı bir sistemdir: görme
engelli bir aile üyesi ekran okuyucuyla, motor engeli olan biri yalnızca
klavyeyle kullanabilmelidir. Arayüz hiç ölçülmemişti.

## Ölçüm (öncesi)

axe-core (WCAG 2.1 A/AA kuralları), 10 sayfa:

| Kural | Etki | Adet |
|---|---|---|
| `label` — etiketsiz form kontrolü | kritik | 32 |
| `select-name` — adsız açılır liste | kritik | 3 |
| `scrollable-region-focusable` | ciddi | 2 |
| `color-contrast` — kırmızı düğme 3.9:1 | ciddi | 1 |

axe'nin **göremediği** daha ağır sorun: menü bağlantılarında `href` yoktu →
klavye odağı menüye hiç girmiyordu; klavye kullanıcısı panelden başka sayfa
açamıyordu.

## Karar

* Menü: `href="#görünüm"`, `aria-current="page"`, derin bağlantı. Sayfa
  değişince odak başlığa taşınır (ekran okuyucu yeni sayfanın adını okur).
* "İçeriğe atla" bağlantısı; `nav`/`main` landmark'ları.
* Her kontrolün erişilebilir adı cihaz adını içerir ("Salon Avize
  parlaklığı"); kaydırıcılarda `aria-valuetext`.
* Bildirimler `role=status`; alarm ve hata `role=alert` (hemen okunur).
* `:focus-visible` odak halkası; `prefers-reduced-motion` ile animasyonlar kapanır
  (alarm rozetinin yanıp sönmesi vestibüler hassasiyeti olanlar için sorun).
* Renk: iki ayrı token — beyaz metinli kırmızı zemin `#c42b30` (5.6:1),
  koyu zeminde kırmızı metin `#ef6467` (≥4.9:1).

## Doğrulama

`tests/e2e/test_accessibility.py`: 10 sayfada **sıfır** axe ihlali şartı +
yalnızca klavyeyle gezinme, atlama bağlantısı, derin bağlantı ve kontrol
adları senaryoları. CI'daki e2e işinde koşar.

## Sonuçlar

* ✅ 38 ihlal → 0; klavyeyle tam kullanım.
* ⚠️ Otomatik araçlar sorunların bir kısmını bulur; gerçek ekran okuyucuyla
  (NVDA/VoiceOver) elle test önerilir.
