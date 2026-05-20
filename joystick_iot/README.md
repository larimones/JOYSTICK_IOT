# Joystick IoT — Controle de Nave

Projeto de aplicação IoT integrando **ESP8266 + Joystick HW-504** com servidor **Python (Flask)** e dashboard web em tempo real.


## Arquitetura

```
+------------------+         HTTP POST          +-------------------+      WebSocket      +---------------+
|  ESP8266         |  ───────────────────────▶  |  Servidor Python  | ──────────────────▶ |  Navegador    |
|  + Joystick      |   POST /dados (JSON)       |  Flask + SocketIO |   joystick_update   |  Canvas/JS    |
|  (Arduino IDE)   |   a cada 100 ms            |  porta 5000       |   (push real-time)  |  (jogo)       |
+------------------+                            +-------------------+                     +---------------+
       sensor                                       processamento                              UI
```

**Dois protocolos de comunicação distintos:**
1. **HTTP** — ESP8266 → Servidor Python (envio de leituras do joystick)
2. **WebSocket** — Servidor Python → Navegador (push em tempo real, sem polling)

## Estrutura de arquivos

```
joystick_iot/
├── esp8266/
│   └── joystick_http.ino       # sketch Arduino para a ESP
├── server/
│   ├── app.py                  # servidor Flask + SocketIO
│   ├── requirements.txt        # dependências Python
│   └── templates/
│       └── index.html          # dashboard + jogo da nave
└── README.md
```

## Pré-requisitos

- **Hardware:** ESP8266 (NodeMCU/Wemos D1) + Joystick HW-504
- **Software:** Arduino IDE com suporte a ESP8266, Python 3.9+
- ESP e PC na **mesma rede WiFi**

## Ligação do Joystick

| Joystick HW-504 | ESP8266          |
|-----------------|------------------|
| VCC             | 3.3V             |
| GND             | GND              |
| VRx (eixo X)    | A0               |
| VRy (eixo Y)    | (não usado)      |
| SW (botão)      | D5 (GPIO14)      |

## Passo 1 — Servidor Python

```bash
cd server
pip install -r requirements.txt
python app.py
```

Você verá:
```
==================================================
 Servidor Joystick IoT - UNOESC Chapecó
==================================================
 Acesse: http://localhost:5000
 ESP envia em: POST /dados
==================================================
```

**Descubra o IP do PC** (precisa colocar no sketch):
- Windows: `ipconfig` → procure "IPv4"
- Linux/Mac: `ip a` ou `ifconfig`

Exemplo: `192.168.1.100`

## Passo 2 — Sketch Arduino

Abra `esp8266/joystick_http.ino` na Arduino IDE.

Edite o topo do arquivo:

```cpp
const char* WIFI_SSID     = "NomeDaSuaRede";
const char* WIFI_PASSWORD = "senha";
const char* SERVER_URL    = "http://192.168.1.100:5000/dados";  // ← IP do PC
```

Selecione a placa correta (ex: "NodeMCU 1.0") e a porta. Faça o upload.

Abra o **Monitor Serial em 115200 baud** e verifique:
```
Conectado! IP: 192.168.1.123
Enviando para: http://192.168.1.100:5000/dados
X= 512 SW=0 CLICK=0 -> HTTP 200
```

## Passo 3 — Abra o dashboard

No navegador (no PC ou no celular conectado na mesma rede):
- Do mesmo PC: `http://localhost:5000`
- De outro dispositivo: `http://192.168.1.100:5000`

Você verá a arena com a nave. Mova o joystick e pressione o botão!

## Como funciona o jogo

- **Eixo X** → controla o movimento horizontal da nave (esquerda/direita)
- **Botão SW** (clique) → atira **e** gera um novo alvo aleatório
- Cada **clique** soma **10 pontos** no contador (gerenciado pelo servidor Python)
- Use o botão "Resetar Pontuação" pra zerar

## Endpoints do servidor

| Endpoint        | Método | Função                                        |
|-----------------|--------|-----------------------------------------------|
| `/`             | GET    | Página principal (dashboard + jogo)           |
| `/dados`        | POST   | Recebe JSON do ESP8266                        |
| `/status`       | GET    | Diagnóstico (estado atual em JSON)            |
| `/reset`        | POST   | Zera pontuação e cliques                      |

## Onde o Python entra (requisito da disciplina)

1. **Recebimento HTTP** — Flask processa requisições POST do ESP
2. **Normalização do sinal** — converte 0..1023 → -1.0..+1.0 com zona morta
3. **Lógica de pontuação** — conta cliques e calcula score
4. **Bridge HTTP↔WebSocket** — repassa em tempo real ao navegador via Flask-SocketIO
5. **Monitor de conexão** — thread paralela detecta queda do ESP

## Troubleshooting

**ESP não envia (`Erro HTTP: -1`)**
- PC e ESP estão na mesma rede?
- Firewall do Windows bloqueando porta 5000? Libere temporariamente.
- O IP do PC mudou? (DHCP) — confira de novo com `ipconfig`.

**Joystick em "drift" (não fica no centro)**
- No `app.py`, ajuste `CENTRO_X` para o valor que aparece no monitor serial quando o joystick está parado.

**Página não atualiza**
- F12 → Console: olhe se há erro de WebSocket
- Verifique que `flask-socketio` foi instalado

## Pontos pra destacar na apresentação

1. **Dois protocolos:** HTTP (stateless, request/response — ESP→servidor) e WebSocket (full-duplex, low-latency — servidor→browser). Justifica a escolha pelo perfil de cada um.
2. **Python como hub:** desacopla o sensor (ESP) da interface (browser), permitindo trocar qualquer um dos lados sem alterar o outro.
3. **Tempo real:** delay end-to-end fica em ~150ms (100ms de amostragem + ~50ms de rede), perceptível como fluido.
4. **Escalável:** vários navegadores podem conectar ao mesmo tempo (multicast via WebSocket).
