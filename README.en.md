# Adaptive street lighting: first working prototype

[Türkçe](README.md)

Street lamps that brighten for approaching pedestrians and vehicles and dim behind them.
This prototype runs the whole system on simulated sensor data, before the hardware or the camera model exists.

![Live view](docs/live-view.png)

## Run

Needs Python 3.10 or newer (tested with 3.13) and nothing else. On Windows, double-click `start.bat`. Otherwise:

```
python -m adaptive_lighting                        # live view in the browser
python -m adaptive_lighting list                   # available scenarios
python -m adaptive_lighting run yaya-ve-arac       # one scenario in the terminal
python -m adaptive_lighting run tek-yaya --noise   # with sensor errors
python -m adaptive_lighting report                 # energy report (HTML and CSV) in reports/
python -m unittest                                 # tests
```

Every command accepts `--base-level`, `--lamp-power`, `--length` and `--spacing`. A small model road, for example: `--length 16 --spacing 2`.

## How it works

```
sensor  ->  tracking  ->  control unit  ->  dimming + PWM  ->  lamps
                                                 |
                                                 +->  energy comparison
```

| Situation | Behaviour |
|---|---|
| Pedestrian | Nearest lamp 100%, the next two in walking direction 60% and 30% |
| Vehicle | Every lamp it reaches within 4 seconds 100%, the next two 60% and 30% |
| Standing | Nearest lamp 100%, both sides 60% and 30% |
| Several objects | The brightest demand wins |
| Behind an object | Lamps dim gradually; a full fade takes 4 seconds |
| Empty road | 10% |
| Object briefly not detected | Assumed to keep moving for 1.5 seconds |
| No sensor data for 1 second | Fail-safe: the whole road at 100% |

All values live in `adaptive_lighting/config.py`.

## Energy result

![Energy report](docs/energy-report.png)

In a simulated 12-hour night the adaptive system used **68.8% less energy** than fixed lighting. In all 8,880 moments when somebody passed below a lamp, that lamp was fully lit. This is not a measurement; it rests on the assumptions listed under Limits.

## Data contract

A sensor sends about 10 frames per second, **also while the road is empty**. That is how the system tells an empty road from a broken sensor.

```json
{"timestamp_s": 12.5, "detections": [
  {"id": 7, "kind": "pedestrian", "position_m": 42.0, "direction": 1, "speed_mps": 1.4}
]}
```

| Field | Meaning |
|---|---|
| `timestamp_s` | Seconds on any clock; must increase from frame to frame |
| `id` | Whole number or text; stays the same while the object is on the road |
| `kind` | `pedestrian` or `vehicle` |
| `position_m` | Distance from the start of the road |
| `direction` | `1` toward the end of the road, `-1` toward its start, `0` standing |
| `speed_mps` | Speed in m/s, never negative |

To test recorded output, write one frame per line (see `examples/sensor-sample.jsonl`) and run:

```
python -m adaptive_lighting live --replay recording.jsonl   # in the live view
python -m adaptive_lighting run --replay recording.jsonl    # in the terminal
```

## Connecting real parts

Replace the two ends; nothing in between changes.

```python
import time

from adaptive_lighting.config import SystemConfig
from adaptive_lighting.detection import Detection, ObjectKind, SensorFrame
from adaptive_lighting.simulation import Simulation


class CameraSensor:
    def read(self, now_s):
        # Return the newest result of the model, or None if there is no new one.
        walker = Detection(
            id=1, kind=ObjectKind.PEDESTRIAN, position_m=40, direction=1, speed_mps=1.4
        )
        return SensorFrame(now_s, (walker,))


class LedDriver:
    def write(self, duties):
        print(duties)  # One PWM value (0-255) per lamp, e.g. to send to an ESP32.


system = Simulation(SystemConfig(), CameraSensor(), lamps=LedDriver())
before = time.monotonic()
while True:
    time.sleep(0.05)
    now = time.monotonic()
    system.step(now - before)
    before = now
```

## Limits

- All energy numbers come from the simulation. Lamp power (60 W), sensor and controller overhead (1 W per lamp) and night traffic are assumptions; replace them with measured values.
- The road is straight and has a single position axis. Lanes and side streets are not modelled.
- The live view shows the simulation and recordings; it is not connected to live sensor data yet.
