// SHAHEENA AI - ESP32 smart light demo. Creator: Shamsheer Aslam.
// Use ONLY on your own trusted Wi-Fi. Test with a low-voltage LED first.
// Mains-voltage relay wiring must be done by a qualified electrician.
#include <WiFi.h>
#include <WebServer.h>

const char* WIFI_SSID = "YOUR_WIFI_NAME";
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";

const int LIGHT_PIN = 2;          // built-in LED on most ESP32 boards
const bool ACTIVE_HIGH = true;    // set false for active-low relay modules

WebServer server(80);
bool lightOn = false;

void applyLight() {
  digitalWrite(LIGHT_PIN, (lightOn == ACTIVE_HIGH) ? HIGH : LOW);
}

void sendState() {
  server.sendHeader("Access-Control-Allow-Origin", "*");
  server.send(200, "application/json", String("{\"light\":\"") + (lightOn ? "on" : "off") + "\"}");
}

void setup() {
  Serial.begin(115200);
  pinMode(LIGHT_PIN, OUTPUT);
  applyLight();

  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("Connecting");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println();
  Serial.print("IP address: ");
  Serial.println(WiFi.localIP());   // enter this IP in the app Settings

  server.on("/light/on", []() { lightOn = true; applyLight(); sendState(); });
  server.on("/light/off", []() { lightOn = false; applyLight(); sendState(); });
  server.on("/status", sendState);
  server.begin();
}

void loop() {
  server.handleClient();
}
