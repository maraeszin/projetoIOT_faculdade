"""
camera.py - Módulo de reconhecimento facial para o Sistema de Ponto Eletrônico IoT.
Versão Touchless — 100% Visão Computacional.
- Modo Real: usa OpenCV + LBPH + Haar Cascades para reconhecimento contínuo
- Modo Simulado: retorna None (simulação é feita via frontend)
"""
import os
import time
import threading

PASTA_FOTOS = os.path.join(os.path.dirname(__file__), "funcionarios")
THRESHOLD_DEFAULT = 60
TIMEOUT_DEFAULT = 10

_reconhecedor = None
_detector_face = None
_mapeamento = {}   # {id_treino: {"funcionario_id": int, "nome": str}}
_treinado = False
# Buffers globais
_frame_bruto = None
_ultimo_frame_processado = None

# Controle de Concorrência e Câmera
_cap = None
_camera_lock = threading.Lock()
_captura_rodando = False
_thread_captura = None
_processando_ia = False
_cancelar_leitura = False

def treinar(threshold: int = THRESHOLD_DEFAULT) -> bool:
    """
    Treina o classificador LBPH com as fotos principais e dinâmicas dos funcionários.
    Retorna True se pelo menos uma face foi carregada com sucesso.
    """
    global _reconhecedor, _detector_face, _mapeamento, _treinado

    try:
        import cv2
    except ImportError:
        print("[CAM] OpenCV não instalado. Reconhecimento facial desativado.")
        return False

    import database as db

    _detector_face = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    _reconhecedor = cv2.face.LBPHFaceRecognizer_create()
    _mapeamento = {}

    faces_treino = []
    ids_treino = []
    id_atual = 1

    fotos_treino = db.listar_todas_fotos_treino()

    print("[CAM] Treinando reconhecedor facial...")
    for item in fotos_treino:
        arquivo = item["foto_path"]
        caminho = os.path.join(PASTA_FOTOS, arquivo)
        
        if not os.path.exists(caminho):
            continue

        imagem = cv2.imread(caminho, cv2.IMREAD_GRAYSCALE)
        if imagem is None:
            continue
        imagem = cv2.equalizeHist(imagem)
        rostos = _detector_face.detectMultiScale(imagem, scaleFactor=1.1, minNeighbors=5)

        if len(rostos) == 0:
            continue

        (x, y, w, h) = rostos[0]
        faces_treino.append(imagem[y:y+h, x:x+w])
        ids_treino.append(id_atual)

        _mapeamento[id_atual] = {
            "funcionario_id": item["funcionario_id"],
            "nome": item["nome"],
        }
        print(f"[CAM] -> Carregado: {item['nome']} (Foto: {arquivo}) (ID treino: {id_atual})")
        id_atual += 1

    if not faces_treino:
        print("[CAM] Nenhuma face carregada para treino.")
        _treinado = False
        return False

    import numpy as np
    _reconhecedor.train(faces_treino, np.array(ids_treino))
    _treinado = True
    print(f"[CAM] Treinamento concluído. {len(faces_treino)} face(s) carregada(s).")
    return True


def esta_treinado() -> bool:
    global _treinado
    return _treinado

def iniciar_captura():
    """Inicia a thread em background que lê frames continuamente da webcam."""
    global _captura_rodando, _thread_captura
    if _captura_rodando:
        return
    _captura_rodando = True
    _thread_captura = threading.Thread(target=_loop_captura, daemon=True)
    _thread_captura.start()
    print("[CAM] Thread de captura contínua iniciada.")

def parar_captura():
    """Para a thread de captura e libera a câmera com segurança."""
    global _captura_rodando, _thread_captura, _cap
    _captura_rodando = False
    if _thread_captura and _thread_captura.is_alive():
        _thread_captura.join(timeout=2.0)
    with _camera_lock:
        if _cap is not None:
            try:
                _cap.release()
            except Exception:
                pass
            _cap = None
    print("[CAM] Captura contínua parada e câmera liberada.")

def _loop_captura():
    """Loop isolado apenas para consumir frames do VideoCapture continuamente, evitando travamento do buffer no SO."""
    global _cap, _frame_bruto, _ultimo_frame_processado, _processando_ia
    try:
        import cv2
    except ImportError:
        print("[CAM] OpenCV não disponível para captura.")
        return

    falhas = 0
    while _captura_rodando:
        with _camera_lock:
            if _cap is None or not _cap.isOpened():
                try:
                    _cap = cv2.VideoCapture(0)
                except Exception as e:
                    print(f"[CAM] Erro ao abrir câmera: {e}")
                    _cap = None
                    time.sleep(1)
                    continue

            try:
                ret, frame = _cap.read()
            except Exception as e:
                print(f"[CAM] Exceção ao ler frame: {e}")
                ret, frame = False, None

        if not ret or frame is None:
            falhas += 1
            if falhas > 20:
                print("[CAM] Falhas sucessivas na câmera. Reiniciando VideoCapture...")
                with _camera_lock:
                    if _cap is not None:
                        try:
                            _cap.release()
                        except Exception:
                            pass
                        _cap = None
                falhas = 0
                time.sleep(1)
            else:
                time.sleep(0.05)
            continue
            
        falhas = 0
        _frame_bruto = frame.copy()
        
        # Atualiza o feed de vídeo caso a IA não esteja monopolizando o processamento
        if not _processando_ia:
            try:
                _, jpeg = cv2.imencode('.jpg', frame)
                _ultimo_frame_processado = jpeg.tobytes()
            except Exception:
                pass
                
        time.sleep(0.03)  # Limita para ~30fps para não sobrecarregar CPU


def obter_frame_atual():
    """Rota do Flask chama esta função para exibir o último frame processado."""
    global _ultimo_frame_processado
    return _ultimo_frame_processado


def reconhecer_e_registrar(threshold: int = THRESHOLD_DEFAULT, timeout: int = TIMEOUT_DEFAULT, manter_aberta: bool = False):
    """
    Processa o reconhecimento facial lendo do buffer global `_frame_bruto`.
    Retorna dict com funcionario_id, funcionario_nome e status, ou None em caso de timeout.
    """
    global _frame_bruto, _ultimo_frame_processado, _cancelar_leitura, _processando_ia

    if not _captura_rodando:
        iniciar_captura()

    _cancelar_leitura = False
    _processando_ia = True

    if not _treinado:
        print("[CAM] Reconhecedor não treinado. Chame camera.treinar() primeiro.")
        _processando_ia = False
        return None

    try:
        import cv2
    except ImportError:
        print("[CAM] OpenCV não disponível.")
        _processando_ia = False
        return None

    import database as db
    import hardware

    votos = {}
    inicio = time.time()

    print(f"[CAM] IA Facial ativa. Aguardando rosto (Limiar: {threshold}, Timeout: {timeout}s)...")

    while True:
        if _cancelar_leitura:
            print("[CAM] Leitura cancelada por solicitação externa.")
            break

        elapsed = time.time() - inicio
        if elapsed > timeout:
            print("[CAM] Timeout: nenhum rosto confirmado.")
            break

        frame = _frame_bruto
        if frame is None:
            time.sleep(0.05)
            continue

        tela_exibicao = frame.copy()
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.equalizeHist(gray)
        rostos = _detector_face.detectMultiScale(gray, scaleFactor=1.3, minNeighbors=5, minSize=(100, 100))

        if len(rostos) == 0:
            hardware.set_estado(
                fase="escaneando",
                funcionario_nome="Aguardando...",
                lcd_linha1="LENDO ROSTO...",
                lcd_linha2=""
            )

        for (x, y, w, h) in rostos:
            id_rec, dist = _reconhecedor.predict(gray[y:y+h, x:x+w])

            # Mostra a distância/confiança na tela
            cv2.putText(tela_exibicao, f"Dist: {int(dist)}", (x, y+h+25), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)

            if dist <= threshold and id_rec in _mapeamento:
                info = _mapeamento[id_rec]
                nome = info["nome"]
                votos[nome] = votos.get(nome, 0) + 1

                cv2.rectangle(tela_exibicao, (x, y), (x+w, y+h), (0, 255, 0), 2)
                cv2.putText(tela_exibicao, f"Analisando: {votos[nome]}/3", (x, y-10), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)

                hardware.set_estado(
                    fase="escaneando",
                    funcionario_nome=nome,
                    lcd_linha1=f"Analisando... {votos[nome]}/3",
                    lcd_linha2=nome.split()[0][:16],
                )

                if votos[nome] >= 6:
                    face_recortada = frame[y:y+h, x:x+w]
                    
                    try:
                        _, jpeg = cv2.imencode('.jpg', tela_exibicao)
                        _ultimo_frame_processado = jpeg.tobytes()
                    except Exception:
                        pass
                        
                    func_id = info["funcionario_id"]
                    status = db.checar_status_ponto(func_id) if func_id else "Bloqueado"
                    print(f"[CAM] Reconhecido: {nome} (dist={int(dist)}) -> {status}")
                    
                    if not manter_aberta:
                        parar_captura()
                        
                    _processando_ia = False
                    return {
                        "funcionario_id": func_id,
                        "funcionario_nome": nome,
                        "status": status,
                        "face_recortada": face_recortada,
                    }
            else:
                cv2.rectangle(tela_exibicao, (x, y), (x+w, y+h), (0, 0, 255), 2)
                hardware.set_estado(
                    fase="escaneando",
                    funcionario_nome="Não Reconhecido",
                    lcd_linha1="Nao Reconhecido",
                    lcd_linha2=f"Distancia: {int(dist)}"
                )

        try:
            _, jpeg = cv2.imencode('.jpg', tela_exibicao)
            _ultimo_frame_processado = jpeg.tobytes()
        except Exception:
            pass

        time.sleep(0.05)

    if not manter_aberta:
        parar_captura()
        
    _processando_ia = False
    return None


def cancelar_leitura():
    """Cancela a leitura de câmera ativa de forma cooperativa."""
    global _cancelar_leitura
    _cancelar_leitura = True


def encerrar():
    """Libera a webcam persistente e limpa os buffers."""
    global _ultimo_frame_processado, _frame_bruto
    parar_captura()
    _ultimo_frame_processado = None
    _frame_bruto = None
