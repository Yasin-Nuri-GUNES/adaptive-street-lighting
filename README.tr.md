# Adaptif yol aydınlatması: ilk çalışan prototip

[English](README.md)

Yaklaşan yaya ve araçlar için parlayan, onlar geçince kısılan sokak lambaları.
Bu prototip, donanım ve kamera modeli hazır olmadan bütün sistemi sahte sensör verisiyle çalıştırır.

![Canlı ekran](docs/live-view.png)

## Çalıştırma

Python 3.10 veya üstü yeterli, başka kurulum yok. Windows'ta `start.bat` dosyasına çift tıkla. Terminalden:

```
python -m adaptive_lighting                        # canlı ekran (tarayıcıda)
python -m adaptive_lighting list                   # senaryolar
python -m adaptive_lighting run yaya-ve-arac       # bir senaryo, terminalde
python -m adaptive_lighting run tek-yaya --noise   # sensör hatalarıyla
python -m adaptive_lighting report                 # enerji raporu (HTML ve CSV), reports/ klasörüne
python -m unittest                                 # testler
```

Bütün komutlar `--base-level`, `--lamp-power`, `--length` ve `--spacing` ayarlarını kabul eder. Küçük bir maket için örneğin: `--length 16 --spacing 2`.

## Nasıl çalışır?

```
sensör  ->  takip  ->  kontrol birimi  ->  kademeli geçiş + PWM  ->  lambalar
                                                    |
                                                    +->  enerji karşılaştırması
```

| Durum | Davranış |
|---|---|
| Yaya | En yakın lamba %100, yürüdüğü yöndeki sonraki ikisi %60 ve %30 |
| Araç | 4 saniye içinde ulaşacağı bütün lambalar %100, sonraki ikisi %60 ve %30 |
| Duran biri | En yakın lamba %100, iki yanı %60 ve %30 |
| Birden fazla kişi veya araç | En yüksek parlaklık geçerli olur |
| Geçilen lambalar | Yavaşça kısılır; tam kısılma 4 saniye sürer |
| Boş yol | %10 |
| Kısa süre algılanamayan biri | 1,5 saniye boyunca yoluna devam ettiği varsayılır |
| 1 saniye sensör verisi gelmezse | Güvenli mod: bütün yol %100 |

Bütün değerler `adaptive_lighting/config.py` dosyasında.

## Algılama ekibi için: veri formatı

Sensör saniyede yaklaşık 10 kare gönderir, **yol boşken de göndermeye devam eder**. Sistem boş yolu bozuk sensörden böyle ayırır.

```json
{"timestamp_s": 12.5, "detections": [
  {"id": 7, "kind": "pedestrian", "position_m": 42.0, "direction": 1, "speed_mps": 1.4}
]}
```

| Alan | Anlamı |
|---|---|
| `timestamp_s` | Saniye cinsinden zaman; hangi saat olduğu önemsiz, her karede artmalı |
| `id` | Tam sayı veya metin; aynı kişi ya da araç yoldayken değişmemeli |
| `kind` | `pedestrian` (yaya) veya `vehicle` (araç) |
| `position_m` | Yolun başına uzaklık, metre |
| `direction` | Yolun sonuna doğru `1`, başına doğru `-1`, duruyorsa `0` |
| `speed_mps` | Hız, m/s; negatif olamaz |

Kendi çıktınızı denemek için her satıra bir kare yazın (örnek: `examples/sensor-sample.jsonl`) ve çalıştırın:

```
python -m adaptive_lighting run --replay kayit.jsonl
```

## Donanım ekibi için: gerçek parçaları bağlama

Sadece iki uç değişir, aradaki hiçbir şey değişmez.

```python
import time

from adaptive_lighting.config import SystemConfig
from adaptive_lighting.detection import Detection, ObjectKind, SensorFrame
from adaptive_lighting.simulation import Simulation


class CameraSensor:
    def read(self, now_s):
        # Modelin en yeni sonucunu döndür, yeni sonuç yoksa None.
        walker = Detection(
            id=1, kind=ObjectKind.PEDESTRIAN, position_m=40, direction=1, speed_mps=1.4
        )
        return SensorFrame(now_s, (walker,))


class LedDriver:
    def write(self, duties):
        print(duties)  # Her lamba için bir PWM değeri (0-255); örneğin ESP32'ye gönderilir.


system = Simulation(SystemConfig(), CameraSensor(), lamps=LedDriver())
before = time.monotonic()
while True:
    time.sleep(0.05)
    now = time.monotonic()
    system.step(now - before)
    before = now
```

## Sınırlar

- Enerji değerlerinin hepsi simülasyondan gelir. Lamba gücü (60 W), sensör ve kontrol biriminin tüketimi (lamba başına 1 W) ve gece trafiği varsayımdır; gerçek ölçümlerle değiştirilmeli.
- Yol düz kabul edilir, konum tek eksende ölçülür. Şeritler ve yan sokaklar yok.
- Canlı ekran şimdilik yalnızca simülasyonu gösterir; kayıtları veya gerçek sensör verisini oynatmaz.
