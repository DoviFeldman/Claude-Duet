# Sensors — geometry, interfaces, placement rules

Numbers: `data/components.json → sensors`.

## I2C address map (collisions are the #1 multi-sensor bug)
| Addr | Devices |
|---|---|
| 0x0C | AK8963 (MPU9250 mag, via bypass) |
| 0x10 | TF-Luna (I2C mode) |
| 0x23 / 0x5C | BH1750 light |
| 0x28 / 0x29 | BNO055 |
| **0x29** | VL53L0X, VL53L1X, TCS34725 colour |
| 0x36 | AS5600 (fixed!) — two AS5600s need two buses or a mux |
| 0x3C / 0x3D | SSD1306 / SH1106 OLED |
| **0x40** | **PCA9685, INA219, INA226, HTU21D, Si7021** ← big collision zone |
| 0x48–0x4B | ADS1115, TMP102 |
| 0x50–0x57 | AT24C EEPROM (often on RTC modules!) |
| 0x5A | MLX90614, CCS811 |
| 0x60 | MCP4725 DAC, Si5351 |
| **0x68** | MPU6050/6500/9250, DS3231 RTC, DS1307 ← collision (set MPU AD0 high → 0x69) |
| **0x70** | TCA9548A mux default, PCA9685 all-call ← disable all-call or move mux to 0x71 |
| 0x76 / 0x77 | BME280/BMP280/BMP180/MS5611 |

## Distance
### HC-SR04 (ultrasonic)
- PCB 45 × 20 mm; two Ø16 transducers, centres **26 mm** apart (verify 25.4–26.2), standing
  ~12 mm proud of PCB; crystal can between them on some versions (front, ~3.6 mm high).
- 4 Ø1.8 holes on ~41 × 16.5 mm (verify; many have no usable holes → clamp or press-fit the
  transducers into Ø16.4 bores).
- Behaviour: 15° cone; misses soft/angled surfaces (fabric, walls at > 30° incidence);
  min 2 cm, reliable ≤ ~2.5 m indoors. Trigger ≥ 60 ms apart; multiple sensors fired
  together cross-talk → fire sequentially.
- Mount transducers flush or proud; **a recessed bore acts as a horn and gives false
  near echoes** — make the front face of the bore cut flush with the transducer face or
  chamfer it 45°.
- 5 V device; ECHO is 5 V → divider for ESP32/Pi (1 kΩ series + 2 kΩ to GND) or use HC-SR04P.

### VL53L0X / VL53L1X (ToF laser)
- GY-530 PCB 25 × 10.7 mm. Window must be clear: cover glass/plastic causes crosstalk unless
  calibrated. Fixed address 0x29 → multiple units need each XSHUT wired; boot them one at a
  time and assign addresses in software at each power-up.
- Fails on black/very dark targets and in sunlight; 25° (L0X) FoV.

### Sharp GP2Y0A21 (IR analog)
- 44.5 × 18.9 mm, 2 ears Ø3.2 on 37 mm. Output non-linear (inverse); below 10 cm output
  *drops* (ambiguous). Draws ~30 mA pulses → 10 µF cap at the connector or the ADC reads noise.

## IMU
### MPU6050 (GY-521)
- 21.2 × 16.4 mm, 2× Ø3 holes on one edge. Mount **rigidly near the robot's rotation
  centre** for balancing bots; use soft (foam/TPU) mount for drones to cut vibration.
- Axes printed on PCB — document orientation in CAD (`mpu6050` module draws the arrow).
- Gyro drift → calibrate offsets at startup with robot still; complementary filter
  (α ≈ 0.98) or Madgwick/DMP.
- Many 2023+ boards are clones (MPU6500 core, WHO_AM_I 0x70) → libraries that check ID fail.

### BNO055 — onboard fusion, but needs I2C clock stretching (fails on ESP8266, flaky on Pi).

## Line / proximity
- TCRT5000 modules: optimal 2–3 mm above surface, ≤ 8 mm. Design the chassis so the sensor
  bar height is adjustable ±2 mm (slotted holes). Shield from ambient IR (skirt).
- QTR-8A: 8 sensors on 9.525 mm pitch, 3 mm optimal height.

## Encoders
- AS5600 magnetic: magnet must be **diametrically** magnetised Ø6 × 2.5 mm, centred within
  ±0.25 mm over the chip, 0.5–3 mm gap. Design a pocket in the shaft end for the magnet
  and a fixed board mount — runout here = noisy angle.
- KY-040: needs debounce (hardware 10 nF + 10 k or software state machine); 20 detents,
  one full quadrature cycle per detent on most.
- Motor hall encoders (JGB37 etc.): use interrupts on both A and B, or hardware PCNT (ESP32)
  — at 300 rpm × 1320 counts = 6.6 kHz; Arduino `digitalRead` in loop will miss counts.

## Environmental
- BME280 vs BMP280: chip ID register 0xD0 → 0x60 BME, 0x58 BMP. Self-heating makes
  temperature read 1–2 °C high if near MCU/regulator; mount on a stalk with vents.
- DHT22: ≥ 2 s between reads; long wires need a stronger pull-up (4.7 k).

## Current/power
- INA219: 0.1 Ω shunt, ≤ 3.2 A, ≤ 26 V bus. Collides with PCA9685 at 0x40 → bridge A0.
- ACS712: Hall, output VCC/2 at 0 A; on a 3.3 V ADC the 5 V device output exceeds range for
  positive currents — use divider or ACS723 3.3 V version. Noisy: average ≥ 64 samples.

## Displays
- SSD1306 0.96": PCB 27.3 × 27.8, 4× Ø2 holes ~23.5 × 23.8 mm (verify), glass 26.7 × 19.3,
  active area 21.74 × 10.86 mm, offset toward the header side. Bezel window = active area
  + 0.5 mm each side.
- SH1106 1.3" looks the same → needs SH1106 driver.
