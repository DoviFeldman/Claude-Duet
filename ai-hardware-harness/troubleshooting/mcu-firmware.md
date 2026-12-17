# MCU & firmware — known bugs (Arduino / ESP32 brief / Pi / Pico)

### F1. ESP32 won't boot / upload with something attached to GPIO 0, 2, 12, 15
- **Cause:** strapping pins. GPIO12 HIGH at boot → flash voltage 1.8 V → boot loop
  ("flash read err"). GPIO0 LOW → download mode. GPIO2 must be LOW/floating for upload.
- **Fix:** keep motors/servos/pull-ups off these pins; if unavoidable, `espefuse.py set_flash_voltage 3.3V`
  for GPIO12.

### F2. ESP32 analogRead returns 4095/0 when WiFi is on — ADC2 pins (0, 2, 4, 12–15, 25–27)
unusable with WiFi. Use ADC1 (32–39).

### F3. ESP32 "Failed to connect: Timed out waiting for packet header" — hold BOOT during
"Connecting...", or add 10 µF EN→GND; charge-only USB cable; missing CP210x/CH340 driver.

### F4. Arduino upload "avrdude: stk500_getsync(): not in sync"
- **Causes:** wrong board/port; Nano clone needs "ATmega328P (Old Bootloader)"; something on
  pins 0/1 (RX/TX) e.g. Bluetooth module; CH340 driver missing.

### F5. Code works until adding more sensors → random crashes (AVR)
- **Cause:** RAM exhausted (2 KB on Uno). Strings, Adafruit SSD1306 buffer (1 KB!).
- **Fix:** `F("text")` for literals, U8g2 page mode, fewer `String`s, Mega/ESP32.

### F6. Robot reacts slowly / misses sensor events
- **Cause:** `delay()` blocking; `pulseIn` timeout 1 s; serial printing at 9600 baud.
- **Fix:** non-blocking `millis()` scheduler; pulseIn timeout 25–30 ms; 115200 baud; interrupts
  for encoders and bumpers.
```cpp
// Non-blocking pattern
uint32_t tSense=0, tCtrl=0;
void loop(){
  uint32_t now = millis();
  if (now - tSense >= 60) { tSense = now; readSonar(); }   // sensor at ~16 Hz
  if (now - tCtrl  >= 10) { tCtrl  = now; controlStep(); } // control at 100 Hz
}
```

### F7. Motors spin at full speed on reset/boot for a moment
- **Cause:** driver inputs float during boot (MCU pins are inputs until setup()). ESP32 some
  pins output PWM/HIGH at boot (GPIO 1, 3, 5, 14, 15).
- **Fix:** 10 k pull-downs on driver IN/EN pins; set pins LOW first thing in `setup()`;
  use stepper EN pull-up (disabled) until ready.

### F8. analogWrite on pins 9/10 stops working when Servo library used (Uno) — Servo uses Timer1.
Use other PWM pins (3, 5, 6, 11) for motors. Also `tone()` uses Timer2 (pins 3, 11).

### F9. PWM frequency audible whine — change timer prescaler (Uno pins 9/10 → 31 kHz), ESP32
`ledcSetup(ch, 20000, 8)` (core 2.x) / `ledcAttach(pin, 20000, 8)` (core 3.x).
**ESP32 Arduino core 3.x renamed LEDC API** — old `ledcSetup/ledcAttachPin` code fails to compile.

### F10. Interrupt counter values corrupt — shared variables must be `volatile`; read
multi-byte variables with interrupts disabled (`noInterrupts(); long c = count; interrupts();`).
ESP32: ISR functions need `IRAM_ATTR`.

### F11. SoftwareSerial garbage at 115200 — max reliable ~38400 on Uno; use hardware Serial1 or
AltSoftSerial.

### F12. Raspberry Pi GPIO PWM servo jitter — Linux software PWM; use pigpio daemon or PCA9685.

### F13. Pi Pico doesn't show as drive — hold BOOTSEL while plugging in; MicroPython vs C SDK UF2.

### F14. millis() overflow bug after 49.7 days — compare with subtraction (`now - t >= dt`), never
`now >= t + dt`.

### F15. Float PID oscillates/integral windup — clamp integral, derivative on measurement, fixed
loop period (dt), tune P then D then I.
