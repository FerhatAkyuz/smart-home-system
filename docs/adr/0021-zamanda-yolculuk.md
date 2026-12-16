# ADR-0021: Zamanda yolculuk — ters oynatma (reverse replay)

* **Durum:** Kabul edildi
* **Tarih:** 2026-12-16

## Bağlam

v1.2'deki kalıcı olay deposu "ne oldu?" sorusunu yanıtlıyordu ama "o an ev
*nasıldı*?" sorusunu yanıtlayamıyordu. Örnek: "Dün gece 23:00'te ön kapı kilitli
miydi, hangi ışıklar açıktı, alarm kurulu muydu?"

## Değerlendirilen seçenekler

| Seçenek | Artı | Eksi |
|---|---|---|
| Periyodik anlık görüntü (snapshot) + ileri oynatma | Hızlı sorgu | Ek depolama, snapshot sıklığı ayarı, iki doğruluk kaynağı |
| Tam event sourcing (durum yalnızca olaylardan) | Kuramsal olarak temiz | Tüm depoları yeniden yazmak gerekir; proje kapsamını aşar |
| **Şimdiki durumdan ters oynatma** ✅ | Ek depolama yok, mevcut olaylar yeterli | Sorgu maliyeti O(T'den sonraki olay sayısı) |

## Karar

`DeviceStateChanged` olayı zaten `old_value` taşıyor. Bu nedenle şimdiki
durumdan başlayıp T'den sonraki olayları **sondan başa** uygulamak, T anının
durumunu verir. Alarm/enerji modları (`old_mode`), çevrimiçi bilgisi, hane
varlığı ve sonradan eklenen/silinen cihazlar da hesaba katılır.

**Doğruluk sınırı açıkça raporlanır:** `EventStore.oldest_at()` T'den yeniyse
(budama veya sistem kapalıydı) sonuç `complete: false` ve açıklama ile döner.
Sistem eksik veriyle kendinden emin cevap vermez.

## Doğrulama

Hypothesis testi: rastgele komut dizisinde **her adımdan önce** alınan anlık
görüntü, o ana yolculukla birebir geri kurulur. Light kancalarının yan etkileri
(parlaklık 0 → lamba kapanır) da ayrı olaylar olarak kaydedildiği için doğru
geri sarılır.

## Sonuçlar

* ✅ Yeni depolama yok; mevcut olay deposu (bellek veya SQLite) yeterli.
* ✅ "O andan bu yana değişenler" farkı arayüzde tablo olarak gösterilir.
* ⚠️ Gürültü olayları (`ClockTicked`, `DeviceHeartbeat`) depoya yazılmadığı
  için zaten durumu değiştirmezler; ancak ileride durum değiştiren bir olay
  NOISE işaretlenirse ters oynatma onu göremez (ADR'ye not).
