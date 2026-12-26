# Adaptif yol aydınlatması: ilk çalışan prototip

[English](README.en.md)

Yaklaşan yaya ve araçlar için parlayan, onlar geçince kısılan sokak lambaları.
Bu prototip, donanım ve kamera modeli hazır olmadan bütün sistemi sahte sensör verisiyle çalıştırır.

![Canlı ekran](docs/live-view.png)

## Çalıştırma

1. Python 3.10 veya üstünü kur (3.13 ile denendi). Başka hiçbir paket gerekmez.
2. Bu sayfadaki **Code → Download ZIP** ile projeyi indirip aç ya da `git clone` kullan.
3. Windows'ta `start.bat` dosyasına çift tıkla. Canlı ekran tarayıcıda açılır.

Terminalden, proje klasöründe:

```
python -m adaptive_lighting                        # canlı ekran (tarayıcıda)
python -m adaptive_lighting list                   # senaryolar
python -m adaptive_lighting run yaya-ve-arac       # bir senaryo, terminalde
python -m adaptive_lighting run tek-yaya --noise   # sensör hatalarıyla
python -m adaptive_lighting report                 # enerji raporu (HTML ve CSV), reports/ klasörüne
python -m unittest                                 # testler
```

Bütün komutlar `--base-level`, `--lamp-power`, `--length` ve `--spacing` ayarlarını kabul eder. Küçük bir maket için örneğin: `--length 16 --spacing 2`.

## Canlı ekran

- Hazır bir senaryo seç ya da **Serbest mod**da yola kendin yaya ve araç gönder.
- **Ölçüm hatası ekle**: sensör konumu ve hızı biraz yanlış ölçer, bazen birini kaçırır.
- **Sensörün bağlantısını kes**: sistem güvenli moda geçer ve bütün yolu aydınlatır.
- Yol boşken kalacak parlaklığı değiştir, tasarrufa etkisini anında gör.

## Senaryolar

| Ad | Ne olur? |
|---|---|
| `tek-yaya` | Bir yaya yolu baştan sona yürür |
| `hizli-arac` | 70 km/sa hızla bir araç geçer |
| `karsilikli-yayalar` | İki yaya zıt yönlerden gelip birbirinin yanından geçer |
| `yaya-ve-arac` | Yaya yürürken iki yönden araç geçer |
| `duran-yaya` | Yaya yolda 30 saniye bekler |
| `geri-donen-yaya` | Yaya yarı yolda geri döner |
| `yogun-aksam` | 3 yaya ve 5 araç kısa aralıklarla girer |
| `sensor-arizasi` | Sensör 30 saniye susar |
| `bos-yol` | Kimse geçmez |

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

## Enerji sonucu

![Enerji raporu](docs/energy-report.png)

12 saatlik gece simülasyonunda adaptif sistem, sabit aydınlatmaya göre **%68,8 daha az enerji** harcadı. Aynı gecede birinin lambanın altından geçtiği 8.880 anın hepsinde lamba tam yanıyordu. Bu sonuç gerçek ölçüm değildir, aşağıdaki varsayımlara dayanır.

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
python -m adaptive_lighting live --replay kayit.jsonl   # canlı ekranda
python -m adaptive_lighting run --replay kayit.jsonl    # terminalde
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

## Proje yapısı

| Dosya | Görevi |
|---|---|
| `detection.py` | Sensör ile kontrol birimi arasındaki veri formatı |
| `sensors.py` | Sahte sensör, kayıt alma ve kayıt oynatma |
| `tracking.py` | Yoldakileri kareler arasında takip eder |
| `controller.py` | Her lambanın parlaklığına karar verir |
| `lamps.py` | Kademeli geçiş ve PWM değerleri |
| `energy.py`, `report.py` | Enerji karşılaştırması ve rapor |
| `world.py`, `scenarios.py`, `simulation.py` | Sahte yol ve senaryolar |
| `live.py`, `server.py`, `web/` | Canlı ekran |
| `cli.py`, `config.py` | Komutlar ve ayarlar |

Hepsi `adaptive_lighting/` klasöründe, testleri `tests/` klasöründe.

## Sınırlar

- Enerji değerlerinin hepsi simülasyondan gelir. Lamba gücü (60 W), sensör ve kontrol biriminin tüketimi (lamba başına 1 W) ve gece trafiği varsayımdır; gerçek ölçümlerle değiştirilmeli.
- Yol düz kabul edilir, konum tek eksende ölçülür. Şeritler ve yan sokaklar yok.
- Canlı ekran simülasyonu ve kayıtları gösterir; anlık gerçek sensör verisine henüz bağlı değil.
