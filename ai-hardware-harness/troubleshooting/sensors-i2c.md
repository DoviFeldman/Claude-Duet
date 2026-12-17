# Sensors & buses — known bugs

## I2C general
### I1. Device not found by scanner
- **Checklist:** SDA/SCL swapped; no common GND; no pull-ups (bare chips); module needs
  5 V but on 3.3 V; wrong pins (Uno A4/A5, Mega 20/21, ESP32 default 21/22, Pico GP4/5 for
  I2C0); address differs (AD0, SDO, A0 jumpers); dead clone.
- **Reproduce:** remove pull-ups on bare-sensor breakout → scanner finds nothing or hangs.
- **Fix:** run scanner, fix wiring, add 4.7 k pull-ups to 3.3 V.

### I2. Two devices, same address (e.g. PCA9685 + INA219 at 0x40; MPU6050 + DS3231 at 0x68)
- **Fix:** change hardware address jumper; TCA9548A multiplexer; second I2C bus (ESP32 has 2).

### I3. Bus hangs after a while / after motor starts (`Wire` blocks forever)
- **Reproduce:** 1 m I2C jumper wires running next to motor leads, start/stop motors.
- **Cause:** noise corrupts a transaction; slave holds SDA low; AVR `Wire` has no timeout.
- **Fix:** `Wire.setWireTimeout(3000, true)` (AVR core ≥ 1.8.3); ESP32 `Wire.setTimeOut()`;
  bus recovery (toggle SCL 9× while SDA low); shorter wires, lower speed (100 kHz), stronger
  pull-ups (2.2 k), route away from motors, twist each line with GND.

### I4. Too many modules → errors
- **Cause:** combined pull-ups too strong (e.g. 6 modules × 4.7 k = 780 Ω) or bus capacitance
  > 400 pF.
- **Fix:** remove pull-ups from all but one module (desolder or cut trace).

## IMU
### M1. MPU6050 "Could not find a valid MPU6050" but scanner sees 0x68
- **Cause:** clone with WHO_AM_I 0x70/0x72/0x98 (MPU6500/6886 core); library checks ID.
- **Fix:** use a library without strict ID check (or patch the check); I2Cdev MPU6050 works
  with `mpu.testConnection()` ignored. Register map is compatible for accel/gyro.

### M2. Angle drifts continuously
- **Cause:** integrating gyro without bias removal.
- **Fix:** average 500–1000 samples at startup (robot still) for offsets; complementary filter
  `angle = 0.98*(angle + gyro*dt) + 0.02*accAngle`; or DMP / Madgwick. Yaw needs a
  magnetometer to be drift-free.

### M3. Noisy readings on a robot
- **Cause:** motor vibration; loose mount.
- **Fix:** DLPF register (`setDLPFMode(MPU6050_DLPF_BW_20)`), rigid mount near CoG for balancing,
  TPU/foam isolation for vibration-heavy platforms.

### M4. Readings freeze with FIFO/DMP
- **Cause:** FIFO overflow because loop too slow (delay()).
- **Fix:** read on INT pin, reset FIFO on overflow, no blocking delays.

### M5. BNO055 drops out on ESP8266 / Raspberry Pi
- **Cause:** clock-stretching not supported/buggy. **Fix:** Pi: `dtparam=i2c_arm_baudrate=10000`
  or use software I2C overlay; or UART mode (PS1 high).

## Distance
### U1. HC-SR04 returns 0 or max every few readings
- **Cause:** `pulseIn` timeout default 1 s / echo lost (soft or angled target); triggering
  faster than 60 ms; 3.3 V supply (HC-SR04 needs 5 V).
- **Fix:** `pulseIn(echo, HIGH, 30000)`; ignore 0; median of 3–5; ≥ 60 ms between triggers;
  NewPing library; 5 V supply + divider on ECHO.

### U2. Multiple HC-SR04 interfere — fire sequentially, 60 ms apart; or use different angles.

### U3. HC-SR04 reads constant short distance in enclosure
- **Cause:** transducers recessed in a tube → ringing / reflection from bore edge; or
  transducer touching the housing (mechanical coupling).
- **Fix:** bores Ø16.4–16.6 flush with front face, slight chamfer; don't clamp the cans tightly;
  foam ring isolation.

### U4. VL53L0X multiple sensors all at 0x29
- **Fix:** wire each XSHUT to a GPIO; at boot: all LOW → raise one → `setAddress(0x30)` → next.
  Must be repeated every power cycle.

### U5. VL53L0X wrong readings behind a cover window
- **Cause:** crosstalk from window. **Fix:** remove window, or calibrate crosstalk (ST API),
  or use an IR-transparent window very close (< 0.5 mm) with a black barrier between emitter
  and receiver.

### U6. Sharp IR noisy — 10 µF + 100 nF at the sensor; average samples.

## Others
### O1. BME280 has no humidity / library fails — it's a BMP280 (chip ID 0x58). Use BMP280 library.
### O2. Temperature reads high — self-heating/nearby regulator; forced mode, thermal isolation.
### O3. DHT22 returns NaN — reading faster than every 2 s, missing pull-up, long wire.
### O4. DS18B20 reads 85 °C or −127 °C — 85 = conversion not completed/power issue (parasite);
-127 = not connected/missing 4.7 k pull-up.
### O5. HX711 drifting/noisy — let warm up; shielded load-cell wires; E− grounding fix on green
boards; mechanically isolate the load cell (only bending through the cell body); tare at start.
### O6. RC522 not detected — powered at 5 V (damaged) or SPI pins wrong (ESP32 VSPI 18/19/23/5).
### O7. GPS no fix — indoors; antenna needs sky; first fix up to 15 min after long storage;
backup battery dead on clones.
### O8. PIR false triggers — 60 s warm-up, WiFi antenna nearby (ESP32 RF couples into
HC-SR501), heat sources; move/shield, use AM312 with 3.3 V.
### O9. SSD1306 shows garbage on the right edge — it's an SH1106; use U8g2 `SH1106` constructor.
### O10. SSD1306 nothing on screen — address 0x3C not 0x78; Adafruit lib needs
`display.display()` after drawing; 128×32 vs 128×64 constructor mismatch.
### O11. AS5600 jumps / wrong direction — DIR pin floating; magnet axially magnetised (wrong
type) or off-centre; airgap > 3 mm.
### O12. ACS712 reads current with no load — zero offset; calibrate at startup; supply-ratiometric
(measure VCC).
