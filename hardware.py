"""
hardware.py - Gerenciador de Hardware do PRAV-J.
Plataforma de Reconhecimento e Autenticação Visual de Jornadas.

- Modo Simulação: estado controlado via API pelo frontend
- Modo Real: thread dedicada de câmera facial contínua + envio serial para Arduino (feedback visual)

Protocolo Serial (Python → Arduino):
  "E;Nome;HH:MM\n"   — Entrada registrada (LED verde + buzzer)
  "S;Nome;HH:MM\n"   — Saída registrada (LED verde + buzzer)
  "B;Nome;\n"         — Bloqueado / limite atingido (LED vermelho + buzzer)
  "D;Msg;00:00\n"     — Acesso negado / não reconhecido (LED vermelho + buzzer)
  "I;Linha1;Linha2\n" — Status informativo no LCD (sem feedback sonoro)
"""
import threading
import time
from datetime import datetime
import queue

comando_queue = queue.Queue()

# ── Estado global compartilhado ──────────────────────────────────────
_lock = threading.Lock()
_estado = {
    "fase": "desativado",     # aguardando | escaneando | resultado | desativado
    "funcionario_id": None,
    "funcionario_nome": None,
    "tipo": None,             # Entrada | Saída | Bloqueado
    "hora": None,
    "lcd_linha1": "SISTEMA ONLINE",
    "lcd_linha2": "PAINEL ADMIN",
    "comando_arduino": None,
    "bloqueado": False,
    "ts": 0,                  # timestamp do último evento
}

_arduino = None
_thread_camera = None
_rodando = False


def get_estado() -> dict:
    with _lock:
        return dict(_estado)


_ultimo_lcd = ("", "")

def set_estado(**kwargs):
    global _ultimo_lcd
    with _lock:
        for k, v in kwargs.items():
            _estado[k] = v
        _estado["ts"] = time.time()
        
        fase = _estado.get("fase")
        lcd1 = str(_estado.get("lcd_linha1", "")).strip()[:16]
        lcd2 = str(_estado.get("lcd_linha2", "")).strip()[:16]
        
        # Filtro Senior Anti-Flood de Arduino
        if fase in ["aguardando", "escaneando", "desativado"]:
            if (lcd1, lcd2) != _ultimo_lcd:
                _ultimo_lcd = (lcd1, lcd2)
                
                texto = f"{lcd1} {lcd2}".upper()
                flood_words = ["DISTANCIA", "LENDO ROSTO", "DIST", "ANALISANDO"]
                
                # Só envia para o Arduino se não for frame dinâmico (distância, analisando, etc)
                if not any(word in texto for word in flood_words):
                    envio1, envio2 = lcd1, lcd2
                    
                    # Transição Macro Especial para 'escaneando'
                    if fase == "escaneando" and "Aponte" in lcd1:
                        envio1 = "ESCANEANDO ROSTO"
                        envio2 = "AGUARDE..."
                        
                    enviar_arduino(f"I;{envio1};{envio2}\n")


def reset_estado():
    """Reseta o estado para aguardando reconhecimento facial.
    TRAVA: Se a fase for 'desativado', retorna imediatamente sem alterar o estado.
    """
    with _lock:
        if _estado.get("fase") == "desativado":
            print("[HW] [GUARD] reset_estado() bloqueado — fase=desativado é soberana.")
            return
    set_estado(
        fase="aguardando",
        funcionario_id=None, funcionario_nome=None,
        tipo=None, hora=None,
        lcd_linha1="Aponte o Rosto", lcd_linha2="Para Registrar",
        comando_arduino=None, bloqueado=False,
    )
    print("[HW] Estado resetado → Aguardando rosto")


def ativar_terminal():
    """Ativa explicitamente o terminal de Kiosk, sobrepondo o estado desativado."""
    set_estado(
        fase="aguardando",
        funcionario_id=None, funcionario_nome=None,
        tipo=None, hora=None,
        lcd_linha1="Aponte o Rosto", lcd_linha2="Para Registrar",
        comando_arduino=None, bloqueado=False,
    )
    print("[HW] Terminal ativado → Aguardando rosto")



def _obter_config() -> dict:
    """Carrega as configurações do config.json sem causar import circular."""
    import json
    import os
    caminho = os.path.join(os.path.dirname(__file__), "config.json")
    if os.path.exists(caminho):
        try:
            with open(caminho, "r") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


# ── Enviar comando para o Arduino ─────────────────────────────────────

def _thread_envio_serial():
    global _arduino
    while True:
        msg = comando_queue.get()
        if _arduino and _arduino.is_open:
            try:
                _arduino.write(msg.encode())
                _arduino.flush()
                print(f"[SERIAL] Enviado com sucesso: {msg.strip()}")
            except Exception as e:
                print(f"[HW] [SERIAL ERRO] Falha ao enviar: {e}")
        else:
            print(f"[HW] [SERIAL OFF] Comando descartado (Arduino desconectado): {msg.strip()}")
        comando_queue.task_done()

threading.Thread(target=_thread_envio_serial, daemon=True).start()

def enviar_arduino(msg: str):
    """Envia string para a fila de comunicação do Arduino com formatação rigorosa."""
    # Garante tamanho e limpa os campos
    partes = msg.strip().split(';')
    if len(partes) >= 3:
        tipo = partes[0]
        linha1 = partes[1].strip()[:16]
        linha2 = partes[2].strip()[:16]
        msg_formatada = f"{tipo};{linha1};{linha2}\n"
    else:
        msg_formatada = msg.strip() + '\n'
        
    comando_queue.put(msg_formatada)


# ── Iniciar Hardware Real ─────────────────────────────────────────────
def iniciar(porta_serial: str, baudrate: int = 9600) -> tuple[bool, str]:
    """Conecta na porta Serial (tolerando falhas) e inicia o loop de câmera facial contínuo."""
    global _arduino, _rodando, _thread_camera

    parar()  # Para qualquer instância anterior

    serial_ok = False
    erro_msg = ""
    try:
        import serial
        _arduino = serial.Serial(porta_serial, baudrate, timeout=0.1)
        print(f"[HW] [SERIAL] Conectado em {porta_serial} @ {baudrate} bps")
        serial_ok = True
    except ImportError:
        erro_msg = "PySerial não instalado. Execute: pip install pyserial"
    except Exception as e:
        erro_msg = f"Erro ao conectar na porta {porta_serial}: {e}"

    if not serial_ok:
        print(f"[HW] [SERIAL] {erro_msg}. Continuando sem Arduino (apenas câmera).")

    _rodando = True

    # Inicia o loop de captura bruta da câmera e o reconhecimento facial contínuo
    import camera
    camera.iniciar_captura()
    
    _thread_camera = threading.Thread(target=_loop_camera_facial, daemon=True)
    _thread_camera.start()
    print("[HW] [CÂMERA] Loop de reconhecimento facial contínuo iniciado.")

    if not serial_ok:
        return True, f"Câmera facial iniciada. (Arduino desconectado)"

    return True, f"Conectado em {porta_serial} + Câmera facial ativa"


def parar():
    """Para a thread de câmera de forma segura e fecha a porta serial."""
    global _arduino, _rodando, _thread_camera
    _rodando = False
    
    # Sinaliza para a thread de câmera cancelar a leitura atual
    import camera
    camera.cancelar_leitura()
    
    # Aguarda a finalização limpa da thread da câmera antes de liberar o dispositivo
    if _thread_camera and _thread_camera.is_alive():
        _thread_camera.join(timeout=2.0)
    _thread_camera = None
    
    # Fecha a porta serial
    if _arduino and _arduino.is_open:
        _arduino.close()
        _arduino = None
    
    # Encerra a webcam e limpa buffers com segurança
    camera.encerrar()
    print("[HW] Hardware desconectado.")


def _salvar_foto_ponto_e_treinar(func_id, face_recortada):
    """Auxiliar para salvar a foto capturada do ponto e retreinar a IA."""
    if face_recortada is None:
        return
    import cv2
    import os
    import time
    import database as db
    import camera
    
    timestamp = int(time.time())
    nome_foto = f"func_{func_id}_ponto_{timestamp}.jpg"
    caminho_foto = os.path.join(db.FUNCIONARIOS_FOLDER, nome_foto)
    try:
        cv2.imwrite(caminho_foto, face_recortada)
        db.adicionar_foto_ponto(func_id, nome_foto)
        camera.treinar()
        print(f"[HW] [IA] Foto de ponto salva e IA retreinada para func_id={func_id}")
    except Exception as e:
        print(f"[HW] [IA] Erro ao salvar foto do ponto: {e}")


def _loop_camera_facial():
    """
    Loop dedicado que captura e valida rostos continuamente.
    Fluxo Touchless:
      1. Câmera detecta e reconhece rosto com estabilidade (6 votos)
      2. Verifica status do funcionário no banco (Ativo/Inativo)
      3. Se ATIVO → registra ponto + envia comando de sucesso para Arduino
      4. Se INATIVO → envia comando de acesso negado para Arduino
      5. Se timeout (não reconhecido) → envia comando de erro para Arduino
    """
    import camera
    import database as db
    from datetime import datetime

    print("[HW] ═" * 27)
    print("[HW]  PRAV-J TOUCHLESS — LOOP FACIAL INICIADO")
    print("[HW] ═" * 27)

    while _rodando:
        if not camera.esta_treinado():
            print("[HW] [CÂMERA] Aguardando treinamento do reconhecedor facial...")
            time.sleep(1.5)
            continue

        fase_atual = get_estado().get("fase")
        
        if fase_atual == "desativado":
            time.sleep(1)
            continue
            
        if fase_atual != "aguardando":
            time.sleep(0.5)
            continue

        config = _obter_config()
        threshold = config.get("threshold_facial", 60)
        timeout_facial = config.get("timeout_facial", 10)
        print(f"[HW] [CÂMERA] Câmera ativa — aguardando rosto (Threshold: {threshold}, Timeout: {timeout_facial}s)...")
        set_estado(
            fase="escaneando",
            lcd_linha1="Aponte o Rosto",
            lcd_linha2="Para Registrar",
            funcionario_nome="Aguardando..."
        )

        # Inicia a leitura facial da webcam (timeout real, non-blocking via buffers do camera.py)
        resultado = camera.reconhecer_e_registrar(threshold=threshold, timeout=timeout_facial, manter_aberta=True)

        # ── TRAVA PÓS-RECONHECIMENTO: Admin pode ter navegado durante o OpenCV ──
        if get_estado().get("fase") == "desativado":
            print("[HW] [GUARD] Fase mudou para 'desativado' durante o reconhecimento. Abortando ciclo.")
            continue

        if resultado:
            func_id = resultado["funcionario_id"]
            func_nome = resultado["funcionario_nome"]
            hora = datetime.now().strftime("%H:%M")
            primeiro_nome = func_nome.split()[0][:14]

            # Verifica se o funcionário está ATIVO no banco
            func = db.obter_funcionario(func_id)
            if not func or func["status"] != "Ativo":
                # Funcionário INATIVO — acesso negado
                print(f"[HW] [NEGADO] Funcionário '{func_nome}' está INATIVO. Enviando comando de erro.")
                enviar_arduino("B;Acesso Negado;Inativo\n")
                set_estado(
                    fase="resultado", bloqueado=True, tipo="Erro",
                    funcionario_id=func_id, funcionario_nome=func_nome,
                    hora=hora,
                    lcd_linha1="Acesso Negado!", lcd_linha2="Func. Inativo",
                    comando_arduino="D;Nao Reconhecido;00:00",
                )
                time.sleep(5)
                if get_estado().get("fase") != "desativado":
                    reset_estado()
                time.sleep(1.5)
                continue

            # Funcionário ATIVO — verificar status de ponto
            status = db.checar_status_ponto(func_id)

            if status == "Bloqueado":
                print(f"[HW] [BLOQUEADO] {func_nome} atingiu limite de registros hoje.")
                enviar_arduino(f"B;{primeiro_nome};\n")
                set_estado(
                    fase="resultado", bloqueado=True, tipo="Bloqueado",
                    funcionario_id=func_id, funcionario_nome=func_nome,
                    hora=hora,
                    lcd_linha1="Limite Atingido", lcd_linha2=primeiro_nome,
                    comando_arduino=f"B;{primeiro_nome};",
                )
            else:
                # Registra o ponto (Entrada ou Saída)
                letra = "E" if status == "Entrada" else "S"
                enviar_arduino(f"{letra};{primeiro_nome};{hora}\n")
                db.registrar_ponto(func_id, status, "Facial")
                # _salvar_foto_ponto_e_treinar(func_id, resultado.get("face_recortada")) # [BLOQUEIO DE SEGURANÇA]: Desativado para evitar Dataset Poisoning

                print(f"[HW] [PONTO] ✅ {status} registrada: {func_nome} às {hora}")
                set_estado(
                    fase="resultado", bloqueado=False, tipo=status,
                    funcionario_id=func_id, funcionario_nome=func_nome,
                    hora=hora,
                    lcd_linha1=f"{status}: {hora}", lcd_linha2=primeiro_nome,
                    comando_arduino=f"{letra};{primeiro_nome};{hora}",
                )

            # Mantém a tela com o resultado por 5 segundos
            time.sleep(5)

        else:
            # Timeout — retornou None. Acabou o tempo estipulado de 10s.
            print("[HW] [CÂMERA] Timeout: Nenhum rosto validado a tempo.")
            enviar_arduino("D;Nao Reconhecido;00:00\n")

        # ── TRAVA FINAL: reset só executado se o totem ainda estiver ativo ──
        fase_verificacao = get_estado().get("fase")
        if fase_verificacao == "desativado":
            print("[HW] [GUARD] Fim de ciclo: fase=desativado detectada. reset_estado() suprimido.")
            continue
            
        reset_estado()
            
        # Cooldown para a pessoa sair da frente da webcam
        time.sleep(1.5)

    print("[HW] ═══════════════════════════════════════════════")
    print("[HW]  LOOP FACIAL CONTÍNUO ENCERRADO")
    print("[HW] ═══════════════════════════════════════════════")
