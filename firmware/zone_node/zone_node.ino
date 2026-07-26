/*
 * RoboFusion 1.0 — SCS-RG   Zone Node firmware (Track B, Wokwi ESP32)
 * Team Ollama1831
 * ---------------------------------------------------------------------------
 * One zone node = one ESP32 reading four sensors and driving local actuation.
 *
 * Sensors (Section A):
 *   - Flame  : digital DO (slide-switch stands in for a flame sensor in Wokwi)  -> GPIO4
 *   - Gas    : MQ-2 analog (potentiometer in Wokwi), 12-bit ADC 0..4095         -> GPIO34
 *   - Water  : water-level analog (potentiometer in Wokwi), ADC 0..4095         -> GPIO35
 *   - PIR    : motion digital                                                    -> GPIO5
 *
 * Actuation (Section A, Test Case 5) — driven ONLY by the backend's reply:
 *   - Buzzer -> GPIO25 | Green LED -> GPIO26 | Yellow LED -> GPIO27
 *   - Red LED -> GPIO14 | Relay (simulated power cutoff) -> GPIO32
 *
 * IMPORTANT design rule (TC6a): this node NEVER computes a risk score or a
 * state. It debounces its raw sensors, POSTs the raw numbers, and simply obeys
 * the command the backend returns in the same HTTP response.
 *
 * Node-side debouncing we DO perform (so the backend gets clean raw signals):
 *   - Flame: reported 1 only after N consecutive HIGH samples (TC1b/TC1c)
 *   - Gas  : ignored for the first 30 s after boot (sensor warm-up, TC2d)
 *   - PIR  : a state change is only reported if it holds ~1.5 s (flicker, TC4c)
 */

#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <esp_system.h>   // esp_random() for a per-boot sequence base

// ----------------------- PER-ZONE CONFIG (edit these) -----------------------
// Change these three lines to flash a different zone. API keys come from seed.py.
const char* ZONE_NAME   = "IoT Lab";
const char* API_KEY     = "zone-key-iotlab-001";
// When running the backend locally with the Wokwi VS Code extension, use your
// machine's LAN IP (not 127.0.0.1). For cloud Wokwi, point this at a public
// tunnel (ngrok/cloudflared) to your backend. See firmware/README.md.
const char* BACKEND_URL = "http://10.0.0.10:8000/api/ingest";

// ----------------------- Pins -----------------------
const int PIN_FLAME  = 4;    // digital
const int PIN_GAS    = 34;   // ADC
const int PIN_WATER  = 35;   // ADC
const int PIN_PIR    = 5;    // digital
const int PIN_BUZZER = 25;
const int PIN_LED_G  = 26;
const int PIN_LED_Y  = 27;
const int PIN_LED_R  = 14;
const int PIN_RELAY  = 32;

// ----------------------- Timing / debounce -----------------------
const unsigned long SAMPLE_MS  = 150;    // how often we read sensors
const unsigned long SEND_MS    = 800;    // how often we report to the backend
const unsigned long WARMUP_MS  = 30000;  // gas sensor warm-up (TC2d)
const int           FLAME_N    = 5;      // consecutive HIGH samples => real flame
const unsigned long PIR_HOLD_MS= 1500;   // PIR must hold this long to report a change

// ----------------------- State -----------------------
unsigned long bootMillis   = 0;
unsigned long lastSample   = 0;
unsigned long lastSend     = 0;
long          seq          = 0;

int  flameHighCount = 0;
int  flameState     = 0;      // debounced 0/1

int  pirReported    = 0;      // last reported motion
int  pirCandidate   = 0;      // pending new state
unsigned long pirSince = 0;   // when candidate first seen

// Offline cache: readings taken while the network is down are buffered here and
// resynced (oldest first) once the connection returns (TC9b).
const int   BUF_MAX = 20;
String      pendingBuf[BUF_MAX];
int         bufCount = 0;

void setLeds(bool g, bool y, bool r) {
  digitalWrite(PIN_LED_G, g);
  digitalWrite(PIN_LED_Y, y);
  digitalWrite(PIN_LED_R, r);
}

void applyCommand(const char* led, bool buzzer, bool relay) {
  if      (strcmp(led, "green")  == 0) setLeds(true,  false, false);
  else if (strcmp(led, "yellow") == 0) setLeds(false, true,  false);
  else if (strcmp(led, "red")    == 0) setLeds(false, false, true);
  else                                 setLeds(false, false, false); // off/offline
  digitalWrite(PIN_BUZZER, buzzer ? HIGH : LOW);
  digitalWrite(PIN_RELAY,  relay  ? HIGH : LOW);   // relay = simulated cutoff
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_FLAME, INPUT);
  pinMode(PIN_PIR,   INPUT);
  pinMode(PIN_BUZZER, OUTPUT);
  pinMode(PIN_LED_G, OUTPUT);
  pinMode(PIN_LED_Y, OUTPUT);
  pinMode(PIN_LED_R, OUTPUT);
  pinMode(PIN_RELAY, OUTPUT);
  setLeds(true, false, false);   // start green

  Serial.printf("[%s] connecting WiFi...\n", ZONE_NAME);
  WiFi.begin("Wokwi-GUEST", "");
  while (WiFi.status() != WL_CONNECTED) { delay(200); Serial.print("."); }
  Serial.printf("\n[%s] WiFi up: %s\n", ZONE_NAME, WiFi.localIP().toString().c_str());
  bootMillis = millis();
  // Start seq at a random base so a reboot never reuses a sequence number the
  // backend already stored (which its dedup guard would treat as a retry).
  seq = (long)(esp_random() % 1000000000UL);
}

void sampleSensors() {
  // Flame consecutive-HIGH debounce (TC1b brief flicker ignored)
  int flameRaw = digitalRead(PIN_FLAME);   // HIGH = flame in this wiring
  if (flameRaw == HIGH) {
    if (flameHighCount < FLAME_N) flameHighCount++;
  } else {
    flameHighCount = 0;
  }
  flameState = (flameHighCount >= FLAME_N) ? 1 : 0;

  // PIR flicker handling: only accept a change that persists PIR_HOLD_MS (TC4c)
  int pirRaw = digitalRead(PIN_PIR);
  if (pirRaw != pirCandidate) {
    pirCandidate = pirRaw;
    pirSince = millis();
  } else if (pirRaw != pirReported && (millis() - pirSince) >= PIR_HOLD_MS) {
    pirReported = pirRaw;
  }
}

void bufferBody(const String& body) {
  if (bufCount < BUF_MAX) {
    pendingBuf[bufCount++] = body;                 // append
  } else {
    for (int i = 1; i < BUF_MAX; i++) pendingBuf[i - 1] = pendingBuf[i];
    pendingBuf[BUF_MAX - 1] = body;                // drop oldest, keep newest
  }
}

// POST one reading. If actuate, apply the returned command (only for the live
// reading, never for replayed cached ones). Returns true on HTTP 200.
bool postBody(const String& body, bool actuate) {
  HTTPClient http;
  http.begin(BACKEND_URL);
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-API-Key", API_KEY);
  int code = http.POST(body);
  bool ok = (code == 200);
  if (ok && actuate) {
    // The backend tells us EXACTLY what to do (TC5a, within one round-trip).
    String resp = http.getString();
    StaticJsonDocument<256> r;
    if (deserializeJson(r, resp) == DeserializationError::Ok) {
      applyCommand(r["led"] | "off", r["buzzer"] | false, r["relay"] | false);
    }
  }
  http.end();
  return ok;
}

void flushBuffer() {                               // resync cached readings (TC9b)
  while (bufCount > 0) {
    if (!postBody(pendingBuf[0], false)) return;   // stop on first failure, retry later
    for (int i = 1; i < bufCount; i++) pendingBuf[i - 1] = pendingBuf[i];
    bufCount--;
  }
}

void sendReading() {
  int gasRaw   = analogRead(PIN_GAS);     // 0..4095
  int waterRaw = analogRead(PIN_WATER);   // 0..4095

  // Gas warm-up: report 0 for the first 30 s so we don't false-trigger (TC2d)
  bool warm = (millis() - bootMillis) >= WARMUP_MS;
  int gasReport = warm ? gasRaw : 0;

  StaticJsonDocument<256> doc;
  doc["seq"]        = ++seq;
  doc["fire_raw"]   = flameState;
  doc["gas_raw"]    = gasReport;
  doc["water_raw"]  = waterRaw;
  doc["motion_raw"] = pirReported;
  doc["gas_online"] = true;   // flip to false to demo OFFLINE (TC4d/TC23a)
  String body; serializeJson(doc, body);

  // Offline? cache the reading and resync later instead of losing it (TC9b).
  if (WiFi.status() != WL_CONNECTED) {
    bufferBody(body);
    Serial.printf("[%s] offline — buffered reading (%d pending)\n", ZONE_NAME, bufCount);
    return;
  }
  flushBuffer();                                   // send anything cached first
  if (postBody(body, true)) {
    Serial.printf("[%s] seq=%ld sent {f=%d g=%d w=%d m=%d}\n",
                  ZONE_NAME, seq, flameState, gasReport, waterRaw, pirReported);
  } else {
    bufferBody(body);
    Serial.printf("[%s] POST failed — buffered (%d pending)\n", ZONE_NAME, bufCount);
  }
}

void loop() {
  unsigned long now = millis();
  if (now - lastSample >= SAMPLE_MS) { lastSample = now; sampleSensors(); }
  if (now - lastSend   >= SEND_MS)   { lastSend   = now; sendReading();  }
}
