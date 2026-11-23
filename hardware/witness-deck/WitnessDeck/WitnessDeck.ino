// Four independent 10 SPS HX711 bridges. DOUT is active low; 25 pulses select A / gain 128.
// The output is acquisition data only. The PC owns signed calibration and static acceptance.
#include <Arduino.h>
#include <util/atomic.h>

const uint8_t cells = 4;
const uint8_t dataPin[cells] = {2, 4, 6, 8};   // front left, front right, rear left, rear right
const uint8_t clockPin[cells] = {3, 5, 7, 9};
const uint16_t reportPeriodMs = 125;
struct Reading {
  uint32_t sequence;
  uint32_t readMs;
  int32_t raw;
  uint8_t settled;
  bool lineOK;
};
Reading values[cells] = {};
uint32_t frame = 0;
uint32_t lastReport = 0;

void pollCell(uint8_t i) {
  if (digitalRead(dataPin[i]) != LOW) return;
  uint32_t bits = 0;
  // Prevent an interrupt holding PD_SCK high into the converter's power-down interval.
  ATOMIC_BLOCK(ATOMIC_RESTORESTATE) {
    for (uint8_t j = 0; j < 24; ++j) {
      digitalWrite(clockPin[i], HIGH);
      delayMicroseconds(1);
      bits = (bits << 1) | (digitalRead(dataPin[i]) == HIGH);
      digitalWrite(clockPin[i], LOW);
      delayMicroseconds(1);
    }
    digitalWrite(clockPin[i], HIGH);
    delayMicroseconds(1);
    digitalWrite(clockPin[i], LOW);
  }
  Reading &v = values[i];
  if (digitalRead(dataPin[i]) == LOW) {
    v.lineOK = false;
    v.settled = 0;
    return;
  }
  // Discard four conversions on startup/recovery before reporting at the nominal 10 SPS.
  if (v.settled < 4) { ++v.settled; return; }
  v.raw = (int32_t)(bits & 0x7fffffUL) - (int32_t)(bits & 0x800000UL);
  v.readMs = millis();
  ++v.sequence;
  v.lineOK = true;
}

void setup() {
  for (uint8_t i = 0; i < cells; ++i) {
    digitalWrite(clockPin[i], LOW);
    pinMode(clockPin[i], OUTPUT);
    pinMode(dataPin[i], INPUT_PULLUP);
  }
  Serial.begin(115200);
  Serial.println(F("format,frame,t_ms,fl_n,fl_ms,fl_raw,fr_n,fr_ms,fr_raw,rl_n,rl_ms,rl_raw,rr_n,rr_ms,rr_raw"));
}

void loop() {
  for (uint8_t i = 0; i < cells; ++i) pollCell(i);
  const uint32_t now = millis();
  if ((uint32_t)(now - lastReport) < reportPeriodMs) return;
  lastReport = now;
  Serial.print(F("LWD1,"));
  Serial.print(++frame);
  Serial.print(',');
  Serial.print(now);
  for (uint8_t i = 0; i < cells; ++i) {
    const Reading &v = values[i];
    Serial.print(',');
    if (v.lineOK) {
      Serial.print(v.sequence);
      Serial.print(',');
      Serial.print(v.readMs);
      Serial.print(',');
      Serial.print(v.raw);
    } else {
      Serial.print(F(",,"));
    }
  }
  Serial.println();
}
