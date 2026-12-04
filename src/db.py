import sqlite3
import hashlib
import unicodedata
from datetime import datetime, timezone
from config import Config

def get_db_connection():
    conn = sqlite3.connect(Config.DB_PATH)
    conn.row_factory = sqlite3.Row
    # WAL: a automação roda em thread separada (não trava a GUI) e escreve no mesmo jobs.db
    # que o Dashboard/Histórico podem estar lendo ao mesmo tempo — sem WAL, isso pode disparar
    # "database is locked"; com WAL, leitores e escritor não se bloqueiam mutuamente.
    conn.execute("PRAGMA journal_mode=WAL")
    return conn

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_hash TEXT UNIQUE NOT NULL,
            title TEXT NOT NULL,
            company TEXT NOT NULL,
            location TEXT,
            url TEXT,
            platform TEXT NOT NULL,
            description TEXT,
            contact_email TEXT,
            match_score INTEGER DEFAULT 0,
            match_reason TEXT,
            status TEXT DEFAULT 'pending', -- pending, ats_done, ready_to_send, applied, prepared, skipped, failed
            outcome TEXT,                  -- sem_resposta, visualizado, entrevista, teste_tecnico, proposta, rejeitado, contratado
            resume_pdf_path TEXT,
            cover_letter_path TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            applied_at TIMESTAMP
        )
    """)
    # migração leve: CREATE TABLE IF NOT EXISTS não altera uma tabela já existente,
    # então bancos jobs.db criados antes desta versão não ganham a coluna nova sozinhos.
    cursor.execute("PRAGMA table_info(jobs)")
    existing_cols = {row[1] for row in cursor.fetchall()}
    if "outcome" not in existing_cols:
        cursor.execute("ALTER TABLE jobs ADD COLUMN outcome TEXT")
    if "risk_flags" not in existing_cols:
        # sinais de risco (golpe/injeção/e-mail suspeito, ver sanitize.assess_job_risk), CSV
        cursor.execute("ALTER TABLE jobs ADD COLUMN risk_flags TEXT")
    if "attempts" not in existing_cols:
        # tentativas de reprocessamento de vaga 'pending'/'failed' (ver get_retryable_jobs)
        cursor.execute("ALTER TABLE jobs ADD COLUMN attempts INTEGER DEFAULT 0")
    if "followup_at" not in existing_cols:
        # data do último follow-up feito (a contagem de "parada" recomeça a partir dela)
        cursor.execute("ALTER TABLE jobs ADD COLUMN followup_at TIMESTAMP")
    if "followup_count" not in existing_cols:
        cursor.execute("ALTER TABLE jobs ADD COLUMN followup_count INTEGER DEFAULT 0")
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS ats_cache (
            cache_key TEXT PRIMARY KEY,
            score INTEGER,
            reason TEXT,
            optimized_summary TEXT,
            optimized_skills TEXT,
            cover_letter TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    # Registra toda vez que apply_to_job() de fato roda (Playwright/SMTP) - diferente de
    # status='prepared', que também acontece em dry-run ou quando a vaga só fica com o
    # material pronto pro usuário aplicar manualmente (zero ação de rede, zero risco de
    # softban). O status sozinho não distingue esses casos; esta tabela sim - é a partir dela
    # que o limite diário de ENVIOS de verdade é contado (ver count_sends_today).
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS send_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id INTEGER NOT NULL,
            sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    # "Lápide" de vagas já vistas: o hash entra aqui junto com o INSERT em jobs e NUNCA sai —
    # excluir/limpar o Histórico apaga só a linha em jobs, então a vaga não volta (nem é
    # reenviada) em buscas futuras. Backfill abaixo cobre bancos criados antes desta tabela.
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS seen_jobs (
            job_hash TEXT PRIMARY KEY,
            seen_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cursor.execute("INSERT OR IGNORE INTO seen_jobs (job_hash) SELECT job_hash FROM jobs")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status)")
    # A fórmula do job_hash mudou (saiu a URL): vagas salvas com o hash antigo reapareciam como 'novas' e podiam
    # ser candidatadas de novo. Uma vez só, grava o hash ATUAL de cada vaga existente na lápide seen_jobs.
    if cursor.execute("PRAGMA user_version").fetchone()[0] < 1:
        rows = cursor.execute("SELECT title, company, url, location FROM jobs").fetchall()
        cursor.executemany("INSERT OR IGNORE INTO seen_jobs (job_hash) VALUES (?)",
                           [(generate_job_hash(r[0], r[1], r[2], r[3] or ""),) for r in rows])
        cursor.execute("PRAGMA user_version = 1")
    conn.commit()
    conn.close()

def recover_interrupted_sends() -> int:
    """Vaga que ficou 'sending' (app fechou no meio do envio) vai pra revisão manual: não dá pra saber se o
    e-mail saiu, então nunca reprocessa sozinha (reenvio) — a pessoa confere no Histórico."""
    conn = get_db_connection()
    try:
        cur = conn.execute("UPDATE jobs SET status='ready_to_send' WHERE status='sending'")
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()

def log_send_attempt(job_id: int):
    """Chame logo após apply_to_job() ser executado de verdade (auto_send ou aprovação manual
    no Histórico) - é o que conta pro limite diário de envios, não o status resultante."""
    conn = get_db_connection()
    try:
        conn.execute("INSERT INTO send_log (job_id) VALUES (?)", (job_id,))
        conn.commit()
    finally:
        conn.close()

def count_sends_today() -> int:
    """Quantos apply_to_job() reais já rodaram hoje (UTC, mesma base de created_at) -
    independente de quantas vagas foram só pontuadas/preparadas sem nenhuma ação de rede."""
    conn = get_db_connection()
    try:
        cur = conn.execute("SELECT COUNT(*) FROM send_log WHERE date(sent_at)=date('now')")
        return cur.fetchone()[0]
    finally:
        conn.close()

def _normalize_for_hash(s: str) -> str:
    """Minúsculo, sem acento, sem espaço duplicado — pra 'São Paulo - SP' e 'sao paulo-sp'
    (formatação varia de fonte pra fonte) caírem na mesma chave de dedup."""
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode("ascii")
    return " ".join(s.lower().split())

def generate_job_hash(title: str, company: str, url: str, location: str = "") -> str:
    """Chave de deduplicação: título+empresa+localização normalizados — NÃO inclui a URL.
    Antes incluía a URL, então a MESMA vaga publicada em dois boards diferentes (cada um com
    sua própria URL) passava como "vaga nova" nas duas, inflando o Dashboard e arriscando
    candidatura duplicada. Location entra na chave pra não fundir vagas genuinamente
    diferentes que só coincidem em título+empresa (ex: mesma empresa, cidades diferentes).
    O parâmetro url é mantido por compatibilidade de assinatura, mas não entra no hash."""
    raw = f"{_normalize_for_hash(title)}:{_normalize_for_hash(company)}:{_normalize_for_hash(location)}"
    return hashlib.md5(raw.encode('utf-8')).hexdigest()

def is_job_processed(job_hash: str) -> bool:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT 1 FROM seen_jobs WHERE job_hash = ? UNION SELECT 1 FROM jobs WHERE job_hash = ?", (job_hash, job_hash))
    row = cursor.fetchone()
    conn.close()
    return row is not None

def save_job(job_data: dict) -> int:
    job_hash = generate_job_hash(job_data['title'], job_data['company'], job_data.get('url', ''), job_data.get('location', ''))
    if is_job_processed(job_hash):
        return -1

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO jobs (
                job_hash, title, company, location, url, platform, description, contact_email, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            job_hash,
            job_data['title'],
            job_data['company'],
            job_data.get('location', ''),
            job_data.get('url', ''),
            job_data.get('platform', 'unknown'),
            job_data.get('description', ''),
            job_data.get('contact_email', ''),
            job_data.get('status', 'pending')
        ))
        cursor.execute("INSERT OR IGNORE INTO seen_jobs (job_hash) VALUES (?)", (job_hash,))
        conn.commit()
        return cursor.lastrowid
    except sqlite3.IntegrityError:
        # job_hash já existe (UNIQUE) - pode ter sido inserido por outra execução entre o
        # is_job_processed() acima e este INSERT (ex: agendamento e execução manual
        # sobrepostos). Sem isso, essa exceção não tratada subia até main.py e derrubava
        # o pipeline inteiro sem gerar relatório nem notificação.
        return -1
    finally:
        # antes, uma exceção no INSERT pulava o conn.close() e vazava a conexão.
        conn.close()

def update_job_match(job_id: int, score: int, reason: str, status: str = None):
    conn = get_db_connection()
    cursor = conn.cursor()
    if status:
        cursor.execute("UPDATE jobs SET match_score = ?, match_reason = ?, status = ? WHERE id = ?", (score, reason, status, job_id))
    else:
        cursor.execute("UPDATE jobs SET match_score = ?, match_reason = ? WHERE id = ?", (score, reason, job_id))
    conn.commit()
    conn.close()

def update_job_status(job_id: int, status: str, resume_path: str = None, cover_path: str = None):
    conn = get_db_connection()
    cursor = conn.cursor()
    # UTC pra bater com created_at (CURRENT_TIMESTAMP do SQLite também é UTC) — mesma
    # inconsistência corrigida em main.py:session_start_iso.
    applied_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S") if status == 'applied' else None
    
    cursor.execute("""
        UPDATE jobs 
        SET status = ?, 
            resume_pdf_path = COALESCE(?, resume_pdf_path),
            cover_letter_path = COALESCE(?, cover_letter_path),
            applied_at = COALESCE(?, applied_at)
        WHERE id = ?
    """, (status, resume_path, cover_path, applied_at, job_id))
    conn.commit()
    conn.close()

def update_job_outcome(job_id: int, outcome: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE jobs SET outcome = ? WHERE id = ?", (outcome, job_id))
    conn.commit()
    conn.close()

_HISTORY_SORT_COLS = {"title", "company", "location", "match_score", "status", "outcome", "platform", "risk_flags"}


def list_history(sort_col: str = None, direction: str = "asc", limit: int = 300) -> list:
    """Linhas do Histórico (GUI). `sort_col` só aceita colunas conhecidas (nunca interpola
    texto livre no SQL); sem ordenação = mais recente primeiro (id DESC)."""
    if sort_col in _HISTORY_SORT_COLS:
        order = f"{sort_col} {'ASC' if direction == 'asc' else 'DESC'}, id DESC"
    else:
        order = "id DESC"
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id,title,company,location,match_score,status,outcome,platform,risk_flags "
        f"FROM jobs ORDER BY {order} LIMIT ?", (int(limit),))
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


def get_job(job_id: int):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM jobs WHERE id = ?", (job_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


MAX_FOLLOWUPS = 2


def get_stale_applications(days: int = 7) -> list:
    """Candidaturas realmente enviadas ('applied') sem resposta há `days` dias: outcome vazio
    ou 'sem_resposta', e último contato (follow-up ou envio) mais antigo que o corte.
    No máximo MAX_FOLLOWUPS follow-ups por vaga — depois disso é insistência, não cadência."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT * FROM jobs
        WHERE status = 'applied'
          AND (outcome IS NULL OR outcome = '' OR outcome = 'sem_resposta')
          AND COALESCE(followup_count, 0) < ?
          AND COALESCE(followup_at, applied_at) IS NOT NULL
          AND COALESCE(followup_at, applied_at) <= datetime('now', ?)
        ORDER BY COALESCE(followup_at, applied_at) ASC
    """, (MAX_FOLLOWUPS, f"-{int(days)} days"))
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


def mark_followup_done(job_id: int):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE jobs SET followup_at = ?, followup_count = COALESCE(followup_count, 0) + 1 WHERE id = ?",
        (datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), job_id))
    conn.commit()
    conn.close()


def get_ats_cache(cache_key: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM ats_cache WHERE cache_key = ?", (cache_key,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None

def save_ats_cache(cache_key: str, score: int, reason: str, optimized_summary: str, optimized_skills_json: str, cover_letter: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO ats_cache (cache_key, score, reason, optimized_summary, optimized_skills, cover_letter)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(cache_key) DO UPDATE SET
            score=excluded.score, reason=excluded.reason, optimized_summary=excluded.optimized_summary,
            optimized_skills=excluded.optimized_skills, cover_letter=excluded.cover_letter, created_at=CURRENT_TIMESTAMP
    """, (cache_key, score, reason, optimized_summary, optimized_skills_json, cover_letter))
    conn.commit()
    conn.close()

def get_all_jobs_in_session(start_time_iso: str = None):
    conn = get_db_connection()
    cursor = conn.cursor()
    if start_time_iso:
        cursor.execute("SELECT * FROM jobs WHERE created_at >= ? ORDER BY id DESC", (start_time_iso,))
    else:
        cursor.execute("SELECT * FROM jobs ORDER BY id DESC")
    rows = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return rows


MAX_RETRY_ATTEMPTS = 3

def get_retryable_jobs(exclude_ids=(), max_attempts: int = MAX_RETRY_ATTEMPTS):
    """Vagas 'pending'/'failed' de rodadas anteriores (parada manual, IA fora do ar, erro de
    PDF) que ainda não estouraram o limite de tentativas — antes ficavam presas pra sempre,
    porque o pipeline só processava vagas recém-inseridas."""
    conn = get_db_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM jobs WHERE status IN ('pending','failed') AND COALESCE(attempts,0) < ? ORDER BY id",
            (max_attempts,)).fetchall()
        return [dict(r) for r in rows if r["id"] not in set(exclude_ids)]
    finally:
        conn.close()

def bump_job_attempts(job_id: int):
    conn = get_db_connection()
    try:
        conn.execute("UPDATE jobs SET attempts = COALESCE(attempts,0) + 1 WHERE id = ?", (job_id,))
        conn.commit()
    finally:
        conn.close()


def update_job_risk(job_id: int, flags: list):
    conn = get_db_connection()
    try:
        conn.execute("UPDATE jobs SET risk_flags = ? WHERE id = ?", (",".join(flags) or None, job_id))
        conn.commit()
    finally:
        conn.close()
