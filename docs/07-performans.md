# 7. Performans Ölçümleri

> NFR-08: "Bir cihaz komutunun yanıt süresi (yerel) 50 ms'nin altında olmalıdır."
> v1.1'e kadar bu iddia **hiç ölçülmemişti**. v1.2'de ölçüldü, bir darboğaz
> bulundu, giderildi ve sınırlar sürekli testlere dönüştürüldü.

Çalıştırma: `python benchmarks/run.py [--sqlite] [--n 500]`
Ortam: 2 vCPU bulut sanal makinesi, Python 3.13, 300 ölçüm.

## Sonuçlar (ms)

| Ölçüm | Kalıcılık | p50 | p95 | p99 |
|---|---|---:|---:|---:|
| HTTP cihaz komutu (kimlik + proxy + komut + olay + kurallar + yanıt) | bellek | 1,74 | 2,33 | 3,52 |
| HTTP cihaz komutu | SQLite | 3,22 | 4,02 | 5,61 |
| Facade cihaz komutu | bellek | 0,018 | 0,025 | 0,063 |
| Facade cihaz komutu | SQLite | 1,19 | 1,93 | 3,64 |
| HTTP cihaz listesi (24 cihaz) | bellek | 1,60 | 1,96 | 2,69 |
| EventBus ham yayın (5 abone) | — | ~1,9 milyon olay/sn |||

**NFR-08 karşılanıyor:** HTTP komutunun p99'u bile hedefin 9 katı altında.

## Bulunan darboğaz: kural motoru

Sensör olayı başına maliyet, kural sayısına göre:

| Kural sayısı | v1.1 p50 | v1.1 p99 | v1.2 p50 | v1.2 p99 | İyileşme (p50) |
|---:|---:|---:|---:|---:|---:|
| 8 | 0,105 | 0,141 | 0,009 | 0,029 | 12× |
| 100 | 1,267 | 1,376 | 0,029 | 0,053 | 44× |
| 500 | 7,087 | 33,394 | 0,114 | 0,143 | **62×** |

**Neden:** `RuleEngine.on_event`, *her* olayda `RuleService.list()` çağırıyor,
bu da tüm kuralları `KeyValueStore`'dan okuyup JSON'dan nesne ağacına
yeniden ayrıştırıyordu (Interpreter). Simülatör her 2 saniyede onlarca sensör
olayı ürettiği için maliyet kural sayısıyla doğrusal büyüyordu; 500 kuralda
p99 33 ms'ye çıkıyordu.

**Çözüm:**
1. `RuleService` ayrıştırılmış kuralları önbelleğe alır; yazma işlemleri
   (oluştur, güncelle, etkinleştir, sil, yedekten dön) önbelleği günceller.
2. Kurallar **tetikleyici konusuna göre indekslenir** (`Trigger.topic`):
   bir `sensor.reported` olayı yalnızca o konuyu dinleyen kuralları
   değerlendirir; saat tetikleyicileri `clock.ticked` altında toplanır.
3. `get()` değiştirilebilir bir **kopya** döndürür: doğrulaması başarısız
   olan bir değişiklik (ör. döngü) önbelleği bozamaz (testle doğrulandı).

## Sürekli doğrulama

`tests/performance/test_nfr08.py` her CI çalıştırmasında:

* HTTP komut p95 < 50 ms (NFR-08),
* SQLite facade komutu p95 < 25 ms,
* 500 kuralla sensör olayı p95 < 5 ms ve medyan < 1 ms
  (önbellek/indeks bozulursa ~60 kat yavaşlama bu testi kırar).

Eşikler ölçülen değerlerin 20–40 katı pay bırakır; amaç yavaş CI
makinelerinde rastgele kırılmak değil, **gerilemeyi** yakalamaktır.
