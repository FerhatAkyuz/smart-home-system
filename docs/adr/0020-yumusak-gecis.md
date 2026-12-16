# ADR-0020: Yumuşak geçiş (fade) ve algısal eğri

* **Durum:** Kabul edildi
* **Tarih:** 2026-12-16

## Bağlam

Işıklar yalnızca anında açılıp kapanabiliyordu. Sabah uyandırma ışığı, gece
yavaşça kararan oda veya termostatın kademeli ısınması yapılamıyordu.

## Karar

* `Transition` değiştirilemez bir değer nesnesidir: başlangıç, hedef, başlama
  zamanı, süre ve eğri. Anlık değer **zamandan hesaplanır** (`value_at(now)`);
  servis ara adımları saklamaz. Bu sayede yeniden başlatma sonrası geçiş
  kaldığı yerden değil, *olması gereken* yerden sürer.
* Işıklarda varsayılan eğri **perceptual** (p²): göz düşük parlaklıktaki
  değişime çok duyarlıdır (Weber–Fechner); doğrusal geçiş ilk saniyelerde
  "bir anda yandı" hissi verir.
* **Elle müdahale geçişi iptal eder.** Tespit, olay aboneliğiyle değil her
  tick'te *son yazılan değer ↔ cihazın değeri* karşılaştırmasıyla yapılır:
  EventBus kuyruk tabanlı olduğundan servisin kendi yazdığı değişikliklerin
  olayları yazma bittikten sonra teslim edilir ve "bunu ben mi yazdım?"
  bayrakla ayırt edilemez. (İlk tasarım bu yüzden kendi kendini iptal
  ediyordu.)
* Aynı cihaz/öznitelik için yeni geçiş eskisinin yerini alır.
* Kural eylemi: `{"type": "fade", "device_id", "to", "duration_seconds", "curve"}`;
  kural döngü analizi fade yazımlarını da hesaba katar.

## Sonuçlar

* ✅ Tohum verisinde hafta içi 06:45'te 15 dakikalık uyandırma ışığı.
* ✅ Saniyede en fazla bir yazma; değer değişmiyorsa yazma yok (gereksiz olay yok).
* ⚠️ Çözünürlük 1 sn'dir (kalp atışı). Gerçek lambalar geçişi donanımda
  yapar; sürücü katmanı bunu destekliyorsa tek komutla devredilebilir.
