"""
database.py - Módulo de banco de dados SQLite para o Sistema de Ponto Eletrônico IoT.
Gerencia: Administradores, Funcionários, Registros de Ponto e Logs de Auditoria.
Versão Touchless — 100% Visão Computacional (sem RFID).
"""
import sqlite3
import hashlib
import os
import secrets
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(__file__), "ponto.db")
FUNCIONARIOS_FOLDER = os.path.join(os.path.dirname(__file__), "funcionarios")


def get_conn():
    """Retorna uma conexão com o banco de dados com Row Factory."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def hash_senha(senha: str) -> str:
    """Gera um hash seguro para a senha usando PBKDF2-HMAC-SHA256."""
    salt = secrets.token_hex(16)
    hashed = hashlib.pbkdf2_hmac("sha256", senha.encode(), salt.encode(), 260000)
    return f"{salt}:{hashed.hex()}"


def verificar_senha(senha: str, senha_hash: str) -> bool:
    """Verifica se a senha fornecida corresponde ao hash armazenado."""
    try:
        salt, stored_hash = senha_hash.split(":", 1)
        hashed = hashlib.pbkdf2_hmac("sha256", senha.encode(), salt.encode(), 260000)
        return hashed.hex() == stored_hash
    except Exception:
        return False


def init_db():
    """Inicializa o banco de dados, cria as tabelas e faz o seed inicial."""
    conn = get_conn()
    cur = conn.cursor()

    # Tabela de Administradores
    cur.execute("""
        CREATE TABLE IF NOT EXISTS usuarios_admin (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            usuario TEXT UNIQUE NOT NULL,
            senha_hash TEXT NOT NULL,
            nome TEXT NOT NULL,
            criado_em DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Tabela de Funcionários (sem rfid_tag — sistema Touchless)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS funcionarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            matricula TEXT UNIQUE,
            cpf TEXT,
            cargo TEXT,
            departamento TEXT,
            foto_path TEXT,
            status TEXT DEFAULT 'Ativo',
            criado_em DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Tabela de Registros de Ponto
    cur.execute("""
        CREATE TABLE IF NOT EXISTS registros_ponto (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            funcionario_id INTEGER NOT NULL,
            tipo TEXT NOT NULL,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            data TEXT NOT NULL,
            hora TEXT NOT NULL,
            metodo TEXT DEFAULT 'Facial',
            FOREIGN KEY (funcionario_id) REFERENCES funcionarios(id)
        )
    """)

    # Tabela de Logs de Auditoria
    cur.execute("""
        CREATE TABLE IF NOT EXISTS logs_auditoria (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            usuario_admin TEXT,
            acao TEXT NOT NULL,
            detalhes TEXT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Tabela de Fotos Históricas (Pontos)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS funcionario_fotos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            funcionario_id INTEGER NOT NULL,
            foto_path TEXT NOT NULL,
            criado_em DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (funcionario_id) REFERENCES funcionarios(id) ON DELETE CASCADE
        )
    """)

    conn.commit()

    # Seed: Admin padrão
    cur.execute("SELECT COUNT(*) FROM usuarios_admin")
    if cur.fetchone()[0] == 0:
        cur.execute(
            "INSERT INTO usuarios_admin (usuario, senha_hash, nome) VALUES (?, ?, ?)",
            ("admin", hash_senha("admin123"), "Administrador"),
        )
        conn.commit()
        print("[DB] Admin padrão criado: usuario=admin, senha=admin123")

    # Seed: Migrar fotos existentes da pasta funcionarios/
    _migrar_fotos_existentes(conn)

    conn.close()
    print("[DB] Banco de dados inicializado com sucesso.")


def _migrar_fotos_existentes(conn):
    """Cria registros de funcionários para as fotos já existentes na pasta funcionarios/."""
    cur = conn.cursor()
    if not os.path.isdir(FUNCIONARIOS_FOLDER):
        return

    for arquivo in os.listdir(FUNCIONARIOS_FOLDER):
        if arquivo.lower().endswith((".jpg", ".png", ".jpeg")):
            nome_arquivo = os.path.splitext(arquivo)[0]
            nome_completo = nome_arquivo.split("_")[0].strip().capitalize()
            matricula = f"AUTO-{nome_completo.upper()[:6]}"
            foto_path = arquivo

            cur.execute("SELECT id FROM funcionarios WHERE nome = ? OR matricula = ?", (nome_completo, matricula))
            if not cur.fetchone():
                cur.execute(
                    """INSERT INTO funcionarios (nome, matricula, cargo, departamento, foto_path, status)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (nome_completo, matricula, "Colaborador", "Geral", foto_path, "Ativo"),
                )
                print(f"[DB] Funcionário migrado da foto: {nome_completo}")
    conn.commit()


# ─────────────────────────────
# Funções de Administradores
# ─────────────────────────────

def autenticar_admin(usuario: str, senha: str):
    """Retorna os dados do admin se autenticado, ou None."""
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM usuarios_admin WHERE usuario = ?", (usuario,))
    row = cur.fetchone()
    conn.close()
    if row and verificar_senha(senha, row["senha_hash"]):
        return dict(row)
    return None


def alterar_senha_admin(usuario: str, senha_nova: str):
    """Altera a senha de um administrador."""
    conn = get_conn()
    conn.execute(
        "UPDATE usuarios_admin SET senha_hash = ? WHERE usuario = ?",
        (hash_senha(senha_nova), usuario),
    )
    conn.commit()
    conn.close()


# ─────────────────────────────
# Funções de Funcionários
# ─────────────────────────────

def listar_funcionarios(busca: str = ""):
    """Lista todos os funcionários, opcionalmente filtrando por nome ou matrícula."""
    conn = get_conn()
    cur = conn.cursor()
    if busca:
        like = f"%{busca}%"
        cur.execute(
            "SELECT * FROM funcionarios WHERE nome LIKE ? OR matricula LIKE ? OR departamento LIKE ? ORDER BY nome",
            (like, like, like),
        )
    else:
        cur.execute("SELECT * FROM funcionarios ORDER BY nome")
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def obter_funcionario(func_id: int):
    """Retorna um funcionário pelo ID."""
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM funcionarios WHERE id = ?", (func_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def criar_funcionario(dados: dict) -> int:
    """Cria um novo funcionário e retorna o ID."""
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO funcionarios (nome, matricula, cpf, cargo, departamento, foto_path, status)
           VALUES (:nome, :matricula, :cpf, :cargo, :departamento, :foto_path, :status)""",
        dados,
    )
    conn.commit()
    new_id = cur.lastrowid
    conn.close()
    return new_id


def atualizar_funcionario(func_id: int, dados: dict):
    """Atualiza os dados de um funcionário."""
    conn = get_conn()
    conn.execute(
        """UPDATE funcionarios SET nome=:nome, matricula=:matricula, cpf=:cpf, cargo=:cargo,
           departamento=:departamento, foto_path=:foto_path, status=:status
           WHERE id=:id""",
        {**dados, "id": func_id},
    )
    conn.commit()
    conn.close()


def excluir_funcionario(func_id: int):
    """Exclui definitivamente um funcionário, suas fotos e seus registros de ponto do banco e do disco."""
    conn = get_conn()
    cur = conn.cursor()
    
    # Remove a foto principal do disco
    cur.execute("SELECT foto_path FROM funcionarios WHERE id = ?", (func_id,))
    row_func = cur.fetchone()
    if row_func and row_func["foto_path"]:
        caminho_foto = os.path.join(FUNCIONARIOS_FOLDER, row_func["foto_path"])
        if os.path.exists(caminho_foto):
            try:
                os.remove(caminho_foto)
            except Exception:
                pass

    # Remove as fotos de pontos do disco e do banco
    cur.execute("SELECT foto_path FROM funcionario_fotos WHERE funcionario_id = ?", (func_id,))
    fotos = cur.fetchall()
    for row in fotos:
        caminho = os.path.join(FUNCIONARIOS_FOLDER, row["foto_path"])
        if os.path.exists(caminho):
            try:
                os.remove(caminho)
            except Exception as e:
                print(f"[DB] Erro ao deletar foto do disco na exclusão: {e}")
                
    cur.execute("DELETE FROM funcionario_fotos WHERE funcionario_id = ?", (func_id,))
    cur.execute("DELETE FROM registros_ponto WHERE funcionario_id = ?", (func_id,))
    cur.execute("DELETE FROM funcionarios WHERE id = ?", (func_id,))
    conn.commit()
    conn.close()


# ─────────────────────────────
# Funções de Registro de Ponto
# ─────────────────────────────

def checar_status_ponto(funcionario_id: int) -> str:
    """
    Determina o próximo status do ponto (Entrada ou Saída) para o funcionário hoje.
    Retorna 'Entrada', 'Saída' ou 'Bloqueado'.
    """
    data_hoje = datetime.now().strftime("%d/%m/%Y")
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "SELECT tipo FROM registros_ponto WHERE funcionario_id = ? AND data = ? ORDER BY id",
        (funcionario_id, data_hoje),
    )
    registros = [r["tipo"] for r in cur.fetchall()]
    conn.close()

    if not registros:
        return "Entrada"
    if registros[-1] == "Entrada":
        return "Saída"
    # Permite até 2 pares (Entrada+Saída) por dia (almoço incluso)
    if len(registros) < 4:
        return "Entrada"
    return "Bloqueado"


def registrar_ponto(funcionario_id: int, tipo: str, metodo: str = "Facial") -> int:
    """Registra uma batida de ponto e retorna o ID do registro."""
    agora = datetime.now()
    data = agora.strftime("%d/%m/%Y")
    hora = agora.strftime("%H:%M:%S")
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO registros_ponto (funcionario_id, tipo, data, hora, metodo)
           VALUES (?, ?, ?, ?, ?)""",
        (funcionario_id, tipo, data, hora, metodo),
    )
    conn.commit()
    new_id = cur.lastrowid
    conn.close()
    return new_id


def listar_registros(funcionario_id: int = None, data_inicio: str = None, data_fim: str = None, limit: int = 200):
    """Lista registros de ponto com filtros opcionais."""
    conn = get_conn()
    cur = conn.cursor()
    query = """
        SELECT rp.*, f.nome as funcionario_nome, f.matricula
        FROM registros_ponto rp
        JOIN funcionarios f ON f.id = rp.funcionario_id
        WHERE 1=1
    """
    params = []
    if funcionario_id:
        query += " AND rp.funcionario_id = ?"
        params.append(funcionario_id)
    if data_inicio:
        query += " AND rp.data >= ?"
        params.append(data_inicio)
    if data_fim:
        query += " AND rp.data <= ?"
        params.append(data_fim)
    query += " ORDER BY rp.id DESC LIMIT ?"
    params.append(limit)
    cur.execute(query, params)
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def excluir_registros_ponto(lista_ids: list) -> int:
    """Exclui registros de ponto por lista de IDs. Retorna a quantidade de linhas deletadas."""
    if not lista_ids:
        return 0
    conn = get_conn()
    cur = conn.cursor()
    placeholders = ",".join("?" * len(lista_ids))
    cur.execute(f"DELETE FROM registros_ponto WHERE id IN ({placeholders})", lista_ids)
    deletados = cur.rowcount
    conn.commit()
    conn.close()
    return deletados



def resumo_dashboard():
    """Retorna estatísticas rápidas para o Dashboard."""
    data_hoje = datetime.now().strftime("%d/%m/%Y")
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) as total FROM funcionarios WHERE status='Ativo'")
    total_funcionarios = cur.fetchone()["total"]
    cur.execute("SELECT COUNT(*) as total FROM registros_ponto WHERE data = ?", (data_hoje,))
    pontos_hoje = cur.fetchone()["total"]
    cur.execute("""
        SELECT COUNT(DISTINCT funcionario_id) as presentes FROM registros_ponto
        WHERE data = ? AND tipo = 'Entrada'
    """, (data_hoje,))
    presentes_hoje = cur.fetchone()["presentes"]
    cur.execute("""
        SELECT f.nome, rp.tipo, rp.hora FROM registros_ponto rp
        JOIN funcionarios f ON f.id = rp.funcionario_id
        ORDER BY rp.id DESC LIMIT 5
    """)
    ultimos = [dict(r) for r in cur.fetchall()]
    conn.close()
    return {
        "total_funcionarios": total_funcionarios,
        "pontos_hoje": pontos_hoje,
        "presentes_hoje": presentes_hoje,
        "ultimas_batidas": ultimos,
        "data_hoje": data_hoje,
    }


# ─────────────────────────────
# Funções de Log de Auditoria
# ─────────────────────────────

def registrar_log(usuario_admin: str, acao: str, detalhes: str = ""):
    """Registra uma ação administrativa no log de auditoria."""
    conn = get_conn()
    conn.execute(
        "INSERT INTO logs_auditoria (usuario_admin, acao, detalhes) VALUES (?, ?, ?)",
        (usuario_admin, acao, detalhes),
    )
    conn.commit()
    conn.close()


def listar_logs(limit: int = 100):
    """Lista os logs de auditoria mais recentes."""
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM logs_auditoria ORDER BY id DESC LIMIT ?", (limit,))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


# ─────────────────────────────
# Funções de Fotos de Treinamento
# ─────────────────────────────

def adicionar_foto_ponto(funcionario_id: int, foto_path: str):
    """
    Adiciona uma nova foto de ponto ao funcionário.
    Mantém no máximo 5 fotos de ponto (fila circular), excluindo as mais antigas física e logicamente.
    """
    conn = get_conn()
    cur = conn.cursor()
    
    # 1. Insere o novo registro
    cur.execute(
        "INSERT INTO funcionario_fotos (funcionario_id, foto_path) VALUES (?, ?)",
        (funcionario_id, foto_path),
    )
    conn.commit()
    
    # 2. Verifica o total de fotos adicionais deste funcionário
    cur.execute(
        "SELECT id, foto_path FROM funcionario_fotos WHERE funcionario_id = ? ORDER BY criado_em ASC",
        (funcionario_id,),
    )
    fotos = [dict(r) for r in cur.fetchall()]
    
    # Se passar de 5, remove as excedentes (as mais antigas)
    if len(fotos) > 5:
        excedentes = len(fotos) - 5
        for i in range(excedentes):
            foto_id = fotos[i]["id"]
            nome_arquivo = fotos[i]["foto_path"]
            
            # Remove o arquivo do disco
            caminho_completo = os.path.join(FUNCIONARIOS_FOLDER, nome_arquivo)
            if os.path.exists(caminho_completo):
                try:
                    os.remove(caminho_completo)
                    print(f"[DB] Foto de ponto antiga removida do disco: {nome_arquivo}")
                except Exception as e:
                    print(f"[DB] Erro ao remover foto antiga do disco: {e}")
            
            # Remove do banco
            cur.execute("DELETE FROM funcionario_fotos WHERE id = ?", (foto_id,))
            
        conn.commit()
        
    conn.close()


def listar_todas_fotos_treino():
    """Retorna todas as fotos válidas para treinamento (foto principal + fotos dinâmicas)."""
    conn = get_conn()
    cur = conn.cursor()
    
    # 1. Pega fotos principais dos funcionários ativos
    cur.execute("SELECT id as funcionario_id, nome, foto_path FROM funcionarios WHERE status='Ativo' AND foto_path IS NOT NULL")
    fotos = [dict(r) for r in cur.fetchall()]
    
    # 2. Pega fotos históricas dos funcionários ativos
    cur.execute("""
        SELECT ff.funcionario_id, f.nome, ff.foto_path 
        FROM funcionario_fotos ff
        JOIN funcionarios f ON f.id = ff.funcionario_id
        WHERE f.status='Ativo'
    """)
    fotos.extend([dict(r) for r in cur.fetchall()])
    
    conn.close()
    return fotos
