# smarthome-air-purifier — örnek eklenti

Akıllı Ev Sistemi'nin eklenti mimarisini (ADR-0026) gösteren en küçük paket.
Çekirdekte **hiçbir dosya değiştirmeden** `air_purifier` cihaz türünü ekler.

```bash
pip install -e examples/plugins/smarthome-air-purifier   # entry point ile otomatik bulunur
smarthome                                                # açılışta yüklenir
curl -H "Authorization: Bearer admin-token" localhost:8000/api/plugins
curl -X POST -H "Authorization: Bearer admin-token" -H "Content-Type: application/json" \
     -d '{"type":"air_purifier","name":"Salon Hava Temizleyici","room_id":"salon"}' \
     localhost:8000/api/devices
```

Kurmadan denemek için:

```bash
PYTHONPATH=examples/plugins/smarthome-air-purifier \
SMARTHOME_PLUGINS=smarthome_air_purifier:register smarthome
```

## Eklenti sözleşmesi

| Kural | Neden |
|---|---|
| Modülde `SMARTHOME_PLUGIN_API = 1` | Uyumsuz eklenti sessizce yanlış çalışmasın |
| Tür, `DeviceKind`'dan türeyen bir Enum üyesi | Çekirdek türlerle aynı arayüz (`.value`) |
| Yerleşik türler (`light`…) değiştirilemez | Eklenti çekirdek davranışını gizlice değiştiremez |
| `register` hata verirse hiçbir tür eklenmez | Yarım kalmış eklenti sistemi kirletmez |
