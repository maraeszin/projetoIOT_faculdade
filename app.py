"""
app.py - Servidor Flask principal do Sistema de Ponto Eletrônico IoT.
Versão Touchless — 100% Visão Computacional + Comunicação Serial com Arduino (feedback visual).
"""
import os
import io
import json
from datetime import datetime, timedelta
from functools import wraps

from flask import (
    Flask,
    render_template,
    request,
    jsonify,
    session,
    send_file,
    redirect,
    url_for,
    Response,
)
from werkzeug.utils import secure_filename
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

import database as db
import hardware

# ─────────────────────────────
# Configuração do App
# ─────────────────────────────
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "ponto-iot-secret-2024-FACULDADE")
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=8)

FUNCIONARIOS_FOLDER = os.path.join(os.path.dirname(__file__), "funcionarios")
ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png"}

os.makedirs(FUNCIONARIOS_FOLDER, exist_ok=True)
db.init_db()

# Configuração do sistema (persiste em JSON simples)
CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config.json")
DEFAULT_CONFIG = {
    "modo_simulacao": True,
    "porta_serial": "COM6",
    "threshold_facial": 60,
    "baudrate": 9600,
    "timeout_facial": 10,
}


def carregar_config():
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "r") as f:
            return {**DEFAULT_CONFIG, **json.load(f)}
    return DEFAULT_CONFIG.copy()


def salvar_config(config: dict):
    with open(CONFIG_PATH, "w") as f:
        json.dump(config, f, indent=2)
    # Aplica mudança de hardware imediatamente
    _aplicar_modo(config)


def _aplicar_modo(config: dict):
    """Inicia ou para o hardware de acordo com o modo configurado."""
    if config.get("modo_simulacao", True):
        hardware.parar()
    else:
        ok, msg = hardware.iniciar(
            config.get("porta_serial", "COM6"),
            config.get("baudrate", 9600),
        )
        if ok:
            import camera
            camera.treinar(config.get("threshold_facial", 60))
        print(f"[APP] Hardware: {msg}")

# Aplica o modo na inicialização (somente se não for o processo de recarga do Flask, para evitar abrir a câmera duas vezes)
if os.environ.get("WERKZEUG_RUN_MAIN") == "true" or not app.debug:
    _aplicar_modo(carregar_config())

# ─────────────────────────────
# Decoradores de Autenticação
# ─────────────────────────────
def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "admin_usuario" not in session:
            if request.is_json:
                return jsonify({"erro": "Não autenticado"}), 401
            return redirect(url_for("index"))
        return f(*args, **kwargs)
    return decorated


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


# ─────────────────────────────
# Rotas de Páginas
# ─────────────────────────────
@app.route("/")
def index():
    hardware.set_estado(fase="desativado", lcd_linha1="SISTEMA ONLINE", lcd_linha2="PAINEL ADMIN")
    return render_template("index.html")


@app.route("/terminal")
def terminal():
    """Tela pública de quiosque para os funcionários baterem ponto (sem login)."""
    hardware.ativar_terminal()
    return render_template("kiosk.html")


# ─────────────────────────────
# API: Autenticação
# ─────────────────────────────
@app.route("/api/login", methods=["POST"])
def api_login():
    data = request.get_json(force=True)
    usuario = data.get("usuario", "").strip()
    senha = data.get("senha", "")

    if not usuario or not senha:
        return jsonify({"erro": "Usuário e senha são obrigatórios"}), 400

    admin = db.autenticar_admin(usuario, senha)
    if admin:
        session.permanent = True
        session["admin_usuario"] = admin["usuario"]
        session["admin_nome"] = admin["nome"]
        db.registrar_log(admin["usuario"], "LOGIN", f"Login realizado em {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}")
        # Desativa o loop facial ao entrar no painel admin
        hardware.set_estado(fase="desativado", lcd_linha1="SISTEMA ONLINE", lcd_linha2="PAINEL ADMIN")
        return jsonify({"sucesso": True, "nome": admin["nome"], "usuario": admin["usuario"]})

    return jsonify({"erro": "Usuário ou senha inválidos"}), 401


@app.route("/api/logout", methods=["POST"])
@login_required
def api_logout():
    usuario = session.get("admin_usuario", "")
    db.registrar_log(usuario, "LOGOUT", "Sessão encerrada")
    session.clear()
    return jsonify({"sucesso": True})


@app.route("/api/session")
def api_session():
    if "admin_usuario" in session:
        # Garante desativação do loop facial para sessões ativas que retornam ao painel
        hardware.set_estado(fase="desativado", lcd_linha1="SISTEMA ONLINE", lcd_linha2="PAINEL ADMIN")
        return jsonify({
            "autenticado": True,
            "usuario": session["admin_usuario"],
            "nome": session["admin_nome"],
        })
    return jsonify({"autenticado": False})


# ─────────────────────────────
# API: Funcionários (CRUD)
# ─────────────────────────────
@app.route("/api/funcionarios", methods=["GET"])
@login_required
def api_listar_funcionarios():
    busca = request.args.get("q", "")
    return jsonify(db.listar_funcionarios(busca))


@app.route("/api/funcionarios/<int:func_id>", methods=["GET"])
@login_required
def api_obter_funcionario(func_id):
    func = db.obter_funcionario(func_id)
    if not func:
        return jsonify({"erro": "Funcionário não encontrado"}), 404
    return jsonify(func)


@app.route("/api/funcionarios", methods=["POST"])
@login_required
def api_criar_funcionario():
    dados = request.get_json(force=True)
    campos_obrigatorios = ["nome"]
    for campo in campos_obrigatorios:
        if not dados.get(campo, "").strip():
            return jsonify({"erro": f"Campo '{campo}' é obrigatório"}), 400

    novo = {
        "nome": dados.get("nome", "").strip(),
        "matricula": dados.get("matricula", "").strip() or None,
        "cpf": dados.get("cpf", "").strip() or None,
        "cargo": dados.get("cargo", "").strip() or None,
        "departamento": dados.get("departamento", "").strip() or None,
        "foto_path": dados.get("foto_path", "").strip() or None,
        "status": dados.get("status", "Ativo"),
    }

    try:
        func_id = db.criar_funcionario(novo)
        db.registrar_log(session["admin_usuario"], "CRIAR_FUNCIONARIO", f"ID={func_id}, Nome={novo['nome']}")
        return jsonify({"sucesso": True, "id": func_id}), 201
    except Exception as e:
        return jsonify({"erro": str(e)}), 409


@app.route("/api/funcionarios/<int:func_id>", methods=["PUT"])
@login_required
def api_atualizar_funcionario(func_id):
    dados = request.get_json(force=True)
    if not dados.get("nome", "").strip():
        return jsonify({"erro": "Nome é obrigatório"}), 400

    atualizado = {
        "nome": dados.get("nome", "").strip(),
        "matricula": dados.get("matricula", "").strip() or None,
        "cpf": dados.get("cpf", "").strip() or None,
        "cargo": dados.get("cargo", "").strip() or None,
        "departamento": dados.get("departamento", "").strip() or None,
        "foto_path": dados.get("foto_path", "").strip() or None,
        "status": dados.get("status", "Ativo"),
    }

    try:
        db.atualizar_funcionario(func_id, atualizado)
        db.registrar_log(session["admin_usuario"], "EDITAR_FUNCIONARIO", f"ID={func_id}, Nome={atualizado['nome']}")
        return jsonify({"sucesso": True})
    except Exception as e:
        return jsonify({"erro": str(e)}), 409


@app.route("/api/funcionarios/<int:func_id>", methods=["DELETE"])
@login_required
def api_excluir_funcionario(func_id):
    func = db.obter_funcionario(func_id)
    if not func:
        return jsonify({"erro": "Funcionário não encontrado"}), 404
    db.excluir_funcionario(func_id)
    db.registrar_log(session["admin_usuario"], "EXCLUIR_FUNCIONARIO", f"ID={func_id}, Nome={func['nome']}")
    
    # Retreina a IA para remover o funcionário
    import camera
    camera.treinar()
    
    return jsonify({"sucesso": True})


@app.route("/api/funcionarios/<int:func_id>/foto", methods=["POST"])
@login_required
def api_upload_foto(func_id):
    func = db.obter_funcionario(func_id)
    if not func:
        return jsonify({"erro": "Funcionário não encontrado"}), 404

    nome_seguro = secure_filename(f"{func['nome'].replace(' ', '_')}_{func_id}.jpg")
    caminho = os.path.join(FUNCIONARIOS_FOLDER, nome_seguro)

    # Caso 1: Envio por arquivo multipart/form-data
    if "foto" in request.files:
        file = request.files["foto"]
        if file.filename == "" or not allowed_file(file.filename):
            return jsonify({"erro": "Arquivo inválido. Use JPG ou PNG."}), 400
        file.save(caminho)

    # Caso 2: Envio por Base64 (Webcam)
    else:
        dados = request.get_json(silent=True) or {}
        foto_base64 = dados.get("foto_base64")
        if not foto_base64:
            return jsonify({"erro": "Nenhum arquivo ou imagem capturada foi enviada"}), 400
        
        try:
            import base64
            if "," in foto_base64:
                foto_base64 = foto_base64.split(",", 1)[1]
            img_data = base64.b64decode(foto_base64)
            with open(caminho, "wb") as f:
                f.write(img_data)
        except Exception as e:
            return jsonify({"erro": f"Falha ao decodificar imagem da webcam: {str(e)}"}), 400

    dados_atualizados = {**func, "foto_path": nome_seguro}
    db.atualizar_funcionario(func_id, dados_atualizados)
    db.registrar_log(session["admin_usuario"], "UPLOAD_FOTO", f"ID={func_id}, Arquivo={nome_seguro}")

    # Retreina a IA com a nova foto
    import camera
    camera.treinar()

    return jsonify({"sucesso": True, "foto_path": nome_seguro})


@app.route("/funcionarios/foto/<path:filename>")
@login_required
def serve_foto(filename):
    return send_file(os.path.join(FUNCIONARIOS_FOLDER, filename))


# ─────────────────────────────
# API: Ponto
# ─────────────────────────────
@app.route("/api/ponto/status/<int:func_id>")
@login_required
def api_status_ponto(func_id):
    status = db.checar_status_ponto(func_id)
    return jsonify({"status": status})


@app.route("/api/ponto/registrar", methods=["POST"])
@login_required
def api_registrar_ponto():
    dados = request.get_json(force=True)
    func_id = dados.get("funcionario_id")
    metodo = dados.get("metodo", "Manual")

    if not func_id:
        return jsonify({"erro": "ID do funcionário é obrigatório"}), 400

    func = db.obter_funcionario(func_id)
    if not func:
        return jsonify({"erro": "Funcionário não encontrado"}), 404
    if func["status"] != "Ativo":
        return jsonify({"erro": "Funcionário inativo"}), 403

    status = db.checar_status_ponto(func_id)
    if status == "Bloqueado":
        return jsonify({"erro": "Limite de registros atingido para hoje", "status": "Bloqueado"}), 409

    reg_id = db.registrar_ponto(func_id, status, metodo)
    hora_atual = datetime.now().strftime("%H:%M")

    db.registrar_log(
        session.get("admin_usuario", "sistema"),
        "REGISTRO_PONTO",
        f"Func={func['nome']}, Tipo={status}, Metodo={metodo}"
    )

    return jsonify({
        "sucesso": True,
        "id": reg_id,
        "funcionario": func["nome"],
        "tipo": status,
        "hora": hora_atual,
        "metodo": metodo,
    })


@app.route("/api/ponto/logs")
@login_required
def api_logs_ponto():
    func_id = request.args.get("funcionario_id", type=int)
    data_inicio = request.args.get("data_inicio")
    data_fim = request.args.get("data_fim")
    registros = db.listar_registros(func_id, data_inicio, data_fim)
    return jsonify(registros)


@app.route("/api/pontos/excluir", methods=["DELETE"])
@login_required
def api_excluir_pontos_bulk():
    payload = request.get_json(force=True)
    ids = payload.get("ids", [])
    if not ids or not isinstance(ids, list):
        return jsonify({"erro": "Payload inválido. Envie {\"ids\": [1, 2, 3]}"}), 400
    # Garante que todos os IDs sejam inteiros (evita injection)
    try:
        ids = [int(i) for i in ids]
    except (ValueError, TypeError):
        return jsonify({"erro": "Todos os IDs devem ser inteiros."}), 400
    deletados = db.excluir_registros_ponto(ids)
    db.registrar_log(session["admin_usuario"], "EXCLUIR_PONTOS", f"{deletados} registro(s) deletado(s): IDs={ids}")
    return jsonify({"sucesso": True, "deletados": deletados})



@app.route("/api/ponto/exportar")
@login_required
def api_exportar_ponto():
    func_id = request.args.get("funcionario_id", type=int)
    data_inicio = request.args.get("data_inicio")
    data_fim = request.args.get("data_fim")
    registros = db.listar_registros(func_id, data_inicio, data_fim, limit=5000)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Registros de Ponto"

    # Cabeçalho estilizado
    header_fill = PatternFill("solid", fgColor="1E3A5F")
    header_font = Font(bold=True, color="FFFFFF", size=11)
    border = Border(
        left=Side(style="thin"), right=Side(style="thin"),
        top=Side(style="thin"), bottom=Side(style="thin"),
    )

    headers = ["ID", "Funcionário", "Matrícula", "Tipo", "Data", "Hora", "Método"]
    ws.append(headers)

    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = border

    ws.row_dimensions[1].height = 25

    # Dados
    for reg in registros:
        ws.append([
            reg["id"],
            reg["funcionario_nome"],
            reg.get("matricula", ""),
            reg["tipo"],
            reg["data"],
            reg["hora"],
            reg["metodo"],
        ])

    # Largura das colunas
    widths = [6, 25, 15, 10, 12, 10, 18]
    for i, width in enumerate(widths, 1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = width

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    timestamp_str = datetime.now().strftime("%Y%m%d_%H%M%S")
    db.registrar_log(session["admin_usuario"], "EXPORTAR_EXCEL", f"Arquivo gerado em {timestamp_str}")

    return send_file(
        output,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name=f"Acesso_Escritorio_{timestamp_str}.xlsx",
    )


# ─────────────────────────────
# API: Dashboard
# ─────────────────────────────
@app.route("/api/dashboard")
@login_required
def api_dashboard():
    return jsonify(db.resumo_dashboard())


# ─────────────────────────────
# API: Configurações
# ─────────────────────────────
@app.route("/api/config", methods=["GET"])
@login_required
def api_get_config():
    return jsonify(carregar_config())


@app.route("/api/config", methods=["POST"])
@login_required
def api_set_config():
    nova_config = request.get_json(force=True)
    config = carregar_config()
    config.update(nova_config)
    salvar_config(config)
    db.registrar_log(session["admin_usuario"], "ALTERAR_CONFIG", str(nova_config))
    return jsonify({"sucesso": True})


@app.route("/api/config/senha", methods=["POST"])
@login_required
def api_alterar_senha():
    dados = request.get_json(force=True)
    senha_atual = dados.get("senha_atual", "")
    senha_nova = dados.get("senha_nova", "")
    senha_confirma = dados.get("senha_confirma", "")

    if not all([senha_atual, senha_nova, senha_confirma]):
        return jsonify({"erro": "Todos os campos são obrigatórios"}), 400
    if senha_nova != senha_confirma:
        return jsonify({"erro": "As novas senhas não coincidem"}), 400
    if len(senha_nova) < 6:
        return jsonify({"erro": "A nova senha deve ter no mínimo 6 caracteres"}), 400

    admin = db.autenticar_admin(session["admin_usuario"], senha_atual)
    if not admin:
        return jsonify({"erro": "Senha atual incorreta"}), 401

    db.alterar_senha_admin(session["admin_usuario"], senha_nova)
    db.registrar_log(session["admin_usuario"], "ALTERAR_SENHA", "Senha do administrador alterada")
    return jsonify({"sucesso": True})


# ─────────────────────────────
# API: Logs de Auditoria
# ─────────────────────────────
@app.route("/api/logs")
@login_required
def api_logs():
    return jsonify(db.listar_logs())


# ─────────────────────────────
# API: Kiosk (Público — sem login)
# ─────────────────────────────
@app.route("/api/kiosk/modo")
def api_kiosk_modo():
    """Retorna o modo atual do sistema para o kiosk ajustar a UI."""
    config = carregar_config()
    return jsonify({
        "modo_simulacao": config.get("modo_simulacao", True),
    })


@app.route("/api/kiosk/estado")
def api_kiosk_estado():
    """
    Retorna o estado atual do hardware para o kiosk (modo real).
    O kiosk faz polling neste endpoint a cada 500ms.
    """
    return jsonify(hardware.get_estado())


@app.route("/api/kiosk/simular/facial", methods=["POST"])
def api_kiosk_simular_facial():
    """Simula reconhecimento facial no kiosk público (modo simulação) e registra ponto."""
    dados = request.get_json(force=True)
    func_id = dados.get("funcionario_id")
    if not func_id:
        return jsonify({"erro": "ID do funcionário é obrigatório"}), 400
    func = db.obter_funcionario(func_id)
    if not func:
        return jsonify({"erro": "Funcionário não encontrado"}), 404
    if func["status"] != "Ativo":
        return jsonify({"erro": "Funcionário inativo"}), 403

    status = db.checar_status_ponto(func_id)
    hora = datetime.now().strftime("%H:%M")
    primeiro_nome = func["nome"].split()[0][:14]

    if status == "Bloqueado":
        return jsonify({
            "sucesso": False, "bloqueado": True,
            "funcionario": func["nome"], "tipo": "Bloqueado", "hora": hora,
            "lcd_linha1": "Limite Atingido", "lcd_linha2": primeiro_nome,
            "comando_arduino": f"B;{primeiro_nome};",
        })

    db.registrar_ponto(func_id, status, "Simulado")
    letra_cmd = "E" if status == "Entrada" else "S"
    return jsonify({
        "sucesso": True, "bloqueado": False,
        "funcionario": func["nome"], "tipo": status, "hora": hora,
        "lcd_linha1": f"{status}: {hora}", "lcd_linha2": primeiro_nome,
        "comando_arduino": f"{letra_cmd};{primeiro_nome};{hora}",
    })


@app.route("/api/kiosk/registrar/manual", methods=["POST"])
def api_kiosk_registrar_manual():
    """Registro manual de ponto pelo kiosk público."""
    dados = request.get_json(force=True)
    func_id = dados.get("funcionario_id")
    if not func_id:
        return jsonify({"erro": "ID do funcionário é obrigatório"}), 400
    func = db.obter_funcionario(func_id)
    if not func:
        return jsonify({"erro": "Funcionário não encontrado"}), 404
    if func["status"] != "Ativo":
        return jsonify({"erro": "Funcionário inativo"}), 403
    status = db.checar_status_ponto(func_id)
    if status == "Bloqueado":
        return jsonify({"erro": "Limite de registros atingido", "status": "Bloqueado"}), 409
    db.registrar_ponto(func_id, status, "Manual")
    hora = datetime.now().strftime("%H:%M")
    return jsonify({"sucesso": True, "funcionario": func["nome"], "tipo": status, "hora": hora})


@app.route("/api/kiosk/funcionarios")
def api_kiosk_funcionarios():
    """Lista funcionários ativos para o kiosk (público, sem login)."""
    todos = db.listar_funcionarios()
    ativos = [f for f in todos if f["status"] == "Ativo"]
    # Retorna apenas campos necessários
    return jsonify([{"id": f["id"], "nome": f["nome"], "cargo": f["cargo"]} for f in ativos])


@app.route("/api/kiosk/recentes")
def api_kiosk_recentes():
    """Retorna os últimos 5 registros de ponto para o quiosque (público)."""
    registros = db.listar_registros(limit=5)
    resultado = []
    for r in registros:
        resultado.append({
            "nome": r["funcionario_nome"].split()[0],
            "tipo": r["tipo"],
            "hora": r["hora"][:5]
        })
    return jsonify(resultado)


@app.route("/api/kiosk/video_feed")
def api_kiosk_video_feed():
    """Streaming de vídeo processado em tempo real com detecção de rostos."""
    import camera
    import time
    def gerar():
        while True:
            frame = camera.obter_frame_atual()
            if frame is not None:
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + frame + b'\r\n')
            else:
                time.sleep(0.1)
                continue
            time.sleep(0.04) # ~25 FPS
    return Response(gerar(), mimetype='multipart/x-mixed-replace; boundary=frame')



@app.route("/api/kiosk/status/<int:func_id>")
def api_kiosk_status(func_id):
    """Status de ponto do funcionário (público)."""
    status = db.checar_status_ponto(func_id)
    return jsonify({"status": status})


# ─────────────────────────────
# API: Simulador de Hardware (Admin)
# ─────────────────────────────
@app.route("/api/simular/facial", methods=["POST"])
@login_required
def api_simular_facial():
    """Simula o reconhecimento facial e registra o ponto."""
    dados = request.get_json(force=True)
    func_id = dados.get("funcionario_id")

    if not func_id:
        return jsonify({"erro": "ID do funcionário é obrigatório"}), 400

    func = db.obter_funcionario(func_id)
    if not func:
        return jsonify({"erro": "Funcionário não encontrado"}), 404
    if func["status"] != "Ativo":
        return jsonify({"erro": "Funcionário inativo"}), 403

    status = db.checar_status_ponto(func_id)
    if status == "Bloqueado":
        hora = datetime.now().strftime("%H:%M")
        return jsonify({
            "sucesso": False,
            "bloqueado": True,
            "funcionario": func["nome"],
            "tipo": "Bloqueado",
            "hora": hora,
            "lcd_linha1": "Limite Atingido",
            "lcd_linha2": func["nome"].split()[0][:16],
            "comando_arduino": f"B;{func['nome'].split()[0]};",
        })

    reg_id = db.registrar_ponto(func_id, status, "Simulado")
    hora = datetime.now().strftime("%H:%M")
    primeiro_nome = func["nome"].split()[0][:14]
    letra_cmd = "E" if status == "Entrada" else "S"

    db.registrar_log(
        session.get("admin_usuario", "sistema"),
        "SIMULACAO_PONTO",
        f"Func={func['nome']}, Tipo={status}"
    )

    return jsonify({
        "sucesso": True,
        "bloqueado": False,
        "id": reg_id,
        "funcionario": func["nome"],
        "tipo": status,
        "hora": hora,
        "lcd_linha1": f"{status}: {hora}",
        "lcd_linha2": primeiro_nome,
        "comando_arduino": f"{letra_cmd};{primeiro_nome};{hora}",
    })


# ─────────────────────────────
# Ponto de Entrada
# ─────────────────────────────
if __name__ == "__main__":
    print("=" * 55)
    print("   SISTEMA PRAV-J - Touchless Facial")
    print("   (Plataforma de Reconhecimento e Autenticacao Visual)")
    print("=" * 55)
    print(f"   Acesse: http://localhost:5000")
    print(f"   Login padrao: admin / admin123")
    print("=" * 55)
    app.run(debug=False, host="0.0.0.0", port=5000)
