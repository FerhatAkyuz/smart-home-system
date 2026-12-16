# ADR-0019: Tatil modu (varlık simülasyonu)

* **Durum:** Kabul edildi
* **Tarih:** 2026-12-16

## Bağlam

Ev günlerce boş kaldığında ışıkların hep kapalı olması dışarıdan fark edilir.
Zamanlayıcıyla "her akşam 19:00'da salon ışığı" yazmak ise birkaç gün izleyen
birinin kolayca çözeceği bir düzen oluşturur.

## Değerlendirilen seçenekler

1. **Gerçek rastgelelik** (`random.random()` her dakika) — her yeniden
   başlatmada farklı davranır, test edilemez, ışıklar dakika dakika yanıp
   sönebilir (gerçekçi değil).
2. **Geçen haftayı tekrar oynatma** — gerçekçi ama ilk kurulumda geçmiş yok,
   olay deposu bellek modunda kalıcı değil.
3. **Tohumlu, günlük plan** ✅ — `(tarih, cihaz)` özetinden türetilen tohumla
   her ışık için 1-2 yanma aralığı (20-90 dk).

## Karar

Seçenek 3. Planlayıcı `domain/vacation.py` içinde **saf fonksiyon**dur; saat,
cihaz deposu ve gerçek rastgelelikten bağımsızdır. `VacationService` her
`ClockTicked`'de planı sorgular ve yalnızca geçişleri uygular.

Kurallar:

* Pencere gün batımında başlar (konum yoksa 18:30), ayarlanabilir saatte biter.
* Servis yalnızca **kendi yaktığı** ışıkları söndürür (`managed` kümesi, kalıcı).
* `only_when_away` (varsayılan açık): ev doluyken çalışmaz → tatil modu açık
  unutulsa bile eve dönenin ışıkları oynamaz. ADR-0018 ile birlikte çalışır.

## Sonuçlar

* ✅ Aynı gün aynı plan → yeniden başlatmada tutarlı, testte belirlenimci.
* ✅ Hypothesis ile değişmezler: pencere içinde kalma, çakışmama, ev asla
  tamamen karanlık değil (300 rastgele gün/pencere).
* ⚠️ Plan tahmin edilebilir mi? Tohum gizli değildir; ancak saldırganın ev
  sahibinin cihaz kimliklerini ve tarih→tohum algoritmasını bilmesi gerekir.
  Gerçek ürün için tohuma kuruluma özel gizli bir değer eklenebilir.
