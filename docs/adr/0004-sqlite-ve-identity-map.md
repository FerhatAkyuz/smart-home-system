# ADR-0004: SQLite + Identity Map ile kalıcılık

* **Durum:** Kabul edildi
* **Tarih:** 2026-12-13

## Bağlam

Sistem bir ev sunucusunda (Raspberry Pi vb.) tek süreç olarak çalışacak.
Cihaz durumları saniyede birkaç kez değişir ve sık okunur. Kurallar ve
sahneler şemasız JSON yapılarıdır.

## Karar

* İsteğe bağlı kalıcılık için **SQLite** (`--db ev.db`); verilmezse bellek içi.
* Cihazlar için **Identity Map**: başlangıçta tüm cihazlar yüklenir, okumalar
  bellekten yapılır, yazmalar write-through ile veritabanına gider.
* Kurallar ve sahneler `kv(namespace, key, value JSON)` tablosunda.
* ORM kullanılmaz; repository'ler düz SQL yazar.

## Gerekçe

* SQLite kurulum gerektirmez, tek dosyadır, yedeklemesi kolaydır.
* Identity Map, aynı cihazın iki farklı nesne kopyasının tutarsızlaşmasını
  önler ve okuma performansını artırır.
* ORM eklemek, küçük şema için öğrenme ve bağımlılık maliyeti getirir.

## Sonuçlar

* ✅ `docker run -v data:/data` ile kalıcı kurulum.
* ⚠️ Çok süreçli dağıtımda Identity Map önbellek tutarlılığı sorun olur
  (kapsam dışı; gerekirse PostgreSQL adaptörü yazılır).
