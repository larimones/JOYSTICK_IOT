/*
 * Joystick HW-504 -> ESP8266 -> Servidor HTTP
 * + Controle do LED embutido via comando do servidor
 *
 * Pinos:
 *   - Eixo X: A0
 *   - Botão SW: D5 (GPIO14) com pull-up interno
 *   - LED embutido: LED_BUILTIN (GPIO2 no NodeMCU - lógica INVERTIDA)
 *
 * Comunicação:
 *   - ESP -> Servidor: HTTP POST com leituras (sensor)
 *   - Servidor -> ESP: resposta do POST contém estado do LED (atuador)
 *
 */

#include <ESP8266WiFi.h>
#include <ESP8266HTTPClient.h>
#include <WiFiClient.h>


const char* WIFI_SSID     = "SEU_WIFI_AQUI";
const char* WIFI_PASSWORD = "SUA_SENHA_AQUI";

// IP do computador onde roda o servidor Python
const char* SERVER_URL = "http://192.168.1.100:5000/dados";

const unsigned long INTERVALO_ENVIO_MS = 100;


const int PINO_EIXO_X = A0;
const int PINO_BOTAO  = D5;   // GPIO14

// LED_BUILTIN é GPIO2 no NodeMCU.
//   LOW  = LED ACESO
//   HIGH = LED APAGADO

unsigned long ultimoEnvio = 0;
bool ultimoEstadoBotao = HIGH;
unsigned long ultimoClickMs = 0;
bool ledLigado = false;   // estado atual do LED (controlado pelo servidor)

void setup() {
  Serial.begin(115200);
  delay(100);
  Serial.println("\n\n=== ESP8266 Joystick + LED Controller ===");

  pinMode(PINO_BOTAO, INPUT_PULLUP);
  pinMode(LED_BUILTIN, OUTPUT);
  digitalWrite(LED_BUILTIN, HIGH);  // LED apagado no boot (lógica invertida)

  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("Conectando ao WiFi");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
    // Pisca o LED enquanto conecta
    digitalWrite(LED_BUILTIN, !digitalRead(LED_BUILTIN));
  }
  digitalWrite(LED_BUILTIN, HIGH);  // apaga após conectar
  Serial.println();
  Serial.print("Conectado! IP: ");
  Serial.println(WiFi.localIP());
  Serial.print("Enviando para: ");
  Serial.println(SERVER_URL);
}

void loop() {
  // Detecta clique do botão com debounce
  bool estadoAtual = digitalRead(PINO_BOTAO);
  bool houveClique = false;

  if (ultimoEstadoBotao == HIGH && estadoAtual == LOW) {
    if (millis() - ultimoClickMs > 200) {
      houveClique = true;
      ultimoClickMs = millis();
      Serial.println(">>> CLIQUE detectado!");
    }
  }
  ultimoEstadoBotao = estadoAtual;

  // Envia periodicamente ou ao clique
  if (millis() - ultimoEnvio >= INTERVALO_ENVIO_MS || houveClique) {
    ultimoEnvio = millis();

    int valorX = analogRead(PINO_EIXO_X);
    bool botaoPressionado = (estadoAtual == LOW);

    enviarDados(valorX, botaoPressionado, houveClique);
  }
}

void enviarDados(int x, bool sw, bool clique) {
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("WiFi desconectado, tentando reconectar...");
    WiFi.reconnect();
    return;
  }

  WiFiClient client;
  HTTPClient http;

  if (!http.begin(client, SERVER_URL)) {
    Serial.println("Falha ao iniciar HTTP");
    return;
  }

  http.addHeader("Content-Type", "application/json");

  String payload = "{";
  payload += "\"x\":" + String(x) + ",";
  payload += "\"sw\":" + String(sw ? 1 : 0) + ",";
  payload += "\"click\":" + String(clique ? 1 : 0) + ",";
  payload += "\"t\":" + String(millis());
  payload += "}";

  int httpCode = http.POST(payload);

  if (httpCode == 200) {
    // Lê a resposta para descobrir o estado do LED comandado pelo servidor
    String resposta = http.getString();
    // Resposta esperada: {"status":"ok","led":1} ou {"status":"ok","led":0}
    int idx = resposta.indexOf("\"led\":");
    if (idx >= 0) {
      char c = resposta.charAt(idx + 6);  // caractere logo após "led":
      bool novoEstado = (c == '1');
      if (novoEstado != ledLigado) {
        ledLigado = novoEstado;
        digitalWrite(LED_BUILTIN, ledLigado ? LOW : HIGH);
        Serial.printf(">>> LED %s (comando do servidor)\n", ledLigado ? "LIGADO" : "DESLIGADO");
      }
    }
    Serial.printf("X=%4d SW=%d CLICK=%d LED=%d -> HTTP 200\n", x, sw, clique, ledLigado);
  } else if (httpCode > 0) {
    Serial.printf("X=%4d -> HTTP %d\n", x, httpCode);
  } else {
    Serial.printf("Erro HTTP: %s\n", http.errorToString(httpCode).c_str());
  }

  http.end();
}
