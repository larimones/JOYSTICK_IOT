"""
Servidor IoT - Joystick Controller + LED
==========================================
- Recebe dados do joystick via HTTP POST do ESP8266
- Envia atualizações em tempo real via WebSocket para o navegador
- Recebe comandos de LED via WebSocket do navegador
- Devolve estado do LED na RESPOSTA do POST (forma de "empurrar" para o ESP)

Comunicação bidirecional sem precisar abrir porta no roteador para a ESP.

Autor: Luiz - UNOESC Chapecó
"""

from flask import Flask, request, jsonify, render_template
from flask_socketio import SocketIO
from collections import deque
from datetime import datetime
import threading

app = Flask(__name__)
app.config['SECRET_KEY'] = 'tcc-luiz-unoesc-2026'
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading')

# ===== CALIBRAÇÃO DO JOYSTICK =====
CENTRO_X    = 512
AMPLITUDE_X = 512
ZONA_MORTA  = 30

# ===== ESTADO GLOBAL =====
estado = {
    'x_raw': 512,
    'x_norm': 0.0,
    'sw': False,
    'cliques_totais': 0,
    'pontuacao': 0,
    'led': False,                # <<< NOVO: estado do LED comandado
    'ultima_atualizacao': None,
    'esp_conectado': False,
}
lock = threading.Lock()
historico_x = deque(maxlen=100)
ultimo_recebimento = [0.0]


def normalizar_x(raw: int) -> float:
    delta = raw - CENTRO_X
    if abs(delta) < ZONA_MORTA:
        return 0.0
    if delta > 0:
        norm = (delta - ZONA_MORTA) / (AMPLITUDE_X - ZONA_MORTA)
    else:
        norm = (delta + ZONA_MORTA) / (AMPLITUDE_X - ZONA_MORTA)
    return max(-1.0, min(1.0, norm))


def direcao_textual(x_norm: float) -> str:
    if x_norm < -0.5: return "ESQUERDA <<"
    if x_norm < -0.1: return "esquerda <"
    if x_norm > 0.5:  return ">> DIREITA"
    if x_norm > 0.1:  return "> direita"
    return "centro"


# ===== ROTAS HTTP =====

@app.route('/')
def index():
    return render_template('index.html')


@app.route('/dados', methods=['POST'])
def receber_dados():
    """
    Endpoint chamado pelo ESP8266 a cada ~100ms.
    Recebe: {"x": int, "sw": 0|1, "click": 0|1, "t": millis}
    Devolve: {"status": "ok", "led": 0|1}   <<< comando para o ESP atuar no LED
    """
    try:
        data = request.get_json(force=True)
        x_raw = int(data.get('x', 512))
        sw    = bool(data.get('sw', 0))
        click = bool(data.get('click', 0))
        x_norm = normalizar_x(x_raw)

        with lock:
            estado['x_raw'] = x_raw
            estado['x_norm'] = x_norm
            estado['sw'] = sw
            estado['ultima_atualizacao'] = datetime.now().strftime('%H:%M:%S')
            estado['esp_conectado'] = True
            if click:
                estado['cliques_totais'] += 1
                estado['pontuacao'] += 10
            historico_x.append(x_norm)
            ultimo_recebimento[0] = datetime.now().timestamp()
            led_atual = estado['led']

        # Notifica navegadores
        socketio.emit('joystick_update', {
            'x_raw': x_raw,
            'x_norm': round(x_norm, 3),
            'sw': sw,
            'direcao': direcao_textual(x_norm),
            'cliques': estado['cliques_totais'],
            'pontuacao': estado['pontuacao'],
            'led': led_atual,
            'timestamp': estado['ultima_atualizacao'],
        })

        # Responde ao ESP com o estado do LED (comando)
        return jsonify({'status': 'ok', 'led': 1 if led_atual else 0}), 200

    except Exception as e:
        print(f"[ERRO] {e}")
        return jsonify({'status': 'erro', 'msg': str(e), 'led': 0}), 400


@app.route('/status', methods=['GET'])
def status():
    with lock:
        return jsonify(estado)


@app.route('/reset', methods=['POST'])
def reset():
    with lock:
        estado['cliques_totais'] = 0
        estado['pontuacao'] = 0
    socketio.emit('reset_done')
    return jsonify({'status': 'reset ok'})


# ===== WEBSOCKET =====

@socketio.on('connect')
def on_connect():
    print("[WS] Cliente conectado")
    with lock:
        socketio.emit('joystick_update', {
            'x_raw': estado['x_raw'],
            'x_norm': round(estado['x_norm'], 3),
            'sw': estado['sw'],
            'direcao': direcao_textual(estado['x_norm']),
            'cliques': estado['cliques_totais'],
            'pontuacao': estado['pontuacao'],
            'led': estado['led'],
            'timestamp': estado['ultima_atualizacao'] or '--:--:--',
        })


@socketio.on('disconnect')
def on_disconnect():
    print("[WS] Cliente desconectado")


@socketio.on('led_comando')
def on_led_comando(data):
    """
    Recebe do navegador: {"acao": "toggle"} ou {"acao": "set", "valor": true/false}
    O ESP vai pegar o novo estado na próxima resposta do POST /dados (até 100ms).
    """
    with lock:
        acao = data.get('acao', 'toggle')
        if acao == 'toggle':
            estado['led'] = not estado['led']
        elif acao == 'set':
            estado['led'] = bool(data.get('valor', False))
        novo = estado['led']

    print(f"[LED] comando do navegador: {acao} -> {'LIGADO' if novo else 'DESLIGADO'}")
    # Confirma a todos os navegadores conectados
    socketio.emit('led_status', {'led': novo})


# ===== MONITOR DE CONEXÃO =====

def monitor_esp():
    import time
    while True:
        time.sleep(2)
        agora = datetime.now().timestamp()
        with lock:
            if ultimo_recebimento[0] > 0 and agora - ultimo_recebimento[0] > 3:
                if estado['esp_conectado']:
                    estado['esp_conectado'] = False
                    socketio.emit('esp_status', {'conectado': False})
                    print("[!] ESP parece desconectado (sem dados há >3s)")


if __name__ == '__main__':
    print("=" * 50)
    print(" Servidor Joystick IoT + LED - UNOESC Chapecó")
    print("=" * 50)
    print(" Dashboard: http://localhost:5000")
    print(" ESP envia: POST /dados (resposta contém comando do LED)")
    print(" Navegador controla LED via WebSocket")
    print("=" * 50)

    threading.Thread(target=monitor_esp, daemon=True).start()
    socketio.run(app, host='0.0.0.0', port=5000, debug=False, allow_unsafe_werkzeug=True)
