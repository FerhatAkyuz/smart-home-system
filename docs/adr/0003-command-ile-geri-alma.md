# ADR-0003: Tüm kullanıcı değişikliklerinin Command olarak yürütülmesi

* **Durum:** Kabul edildi
* **Tarih:** 2026-12-13

## Bağlam

Gereksinimler geri al / yinele (FR-06), sahnelerin tek adımda geri
alınması (FR-08) ve kim-ne-zaman denetim kaydı (FR-24) istiyor.

## Karar

Kullanıcı kaynaklı her durum değişikliği (`control_device`, sahne
aktivasyonu, enerji modu) bir `Command` nesnesine sarılır ve
`CommandInvoker` üzerinden çalıştırılır. Komut, `execute` sırasında
önceki değeri saklar. Çok adımlı işlemler `MacroCommand` ile gruplanır.

Otomasyon kurallarının `set` eylemleri undo yığınına **eklenmez**
(doğrudan `DeviceService`); aksi halde kullanıcının "geri al"ı beklenmedik
şekilde bir kuralın işini geri alırdı.

## Alternatifler

* **Memento (tüm ev durumunun anlık görüntüsü):** Basit ama bellek
  maliyetli; ayrıca eşzamanlı sensör güncellemelerini de geri alırdı.
* **Event Sourcing:** Güçlü ama ders projesi için aşırı karmaşık.

## Sonuçlar

* ✅ Geri alma hassastır (yalnızca kullanıcının değiştirdiği öznitelik).
* ✅ Decorator'larla loglama/yeniden deneme eklenebilir.
* ~~⚠️ Geri alma "son bilinen değere" döner; arada başka biri aynı
  özniteliği değiştirdiyse onun değişikliği ezilir.~~ → **v1.1'de çözüldü:**

## Güncelleme (v1.1) — Kullanıcı bazlı geçmiş ve çakışma tespiti

* Her kullanıcının **ayrı** undo/redo yığını vardır; misafir, yöneticinin
  işlemini geri alamaz.
* Komut, çalıştıktan sonra bıraktığı değeri kaydeder (`snapshot`). Geri
  almadan önce `check_undo()` mevcut değeri karşılaştırır; farklıysa
  `UndoConflictError` (HTTP 409) fırlatılır ve yığın bozulmaz.
* Makro komutlar, alt komutların yan etkilerini (ör. parlaklık > 0 → ışık
  açılır) dahil ederek son durumu kaydeder; kendi yan etkisi çakışma sayılmaz.
