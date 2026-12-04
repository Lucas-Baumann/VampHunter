import re
from datetime import datetime, timedelta
from typing import Dict, List

# Helpers de parsing

def parse_salary(text: str) -> int:
    """Extrai maior valor salarial encontrado em reais (R$). Retorna 0 se não achar."""
    if not text:
        return 0
    # padrões: R$ 5.000, R$ 5000, R$ 5.000,00, R$ 15k, 5000 BRL
    vals = []
    for m in re.finditer(r"R\$\s*([\d\.\,]+)\s*(k)?", text, re.I):
        raw = m.group(1).replace(".", "").replace(",", ".")
        try:
            v = float(raw)
            if m.group(2):  # k
                v *= 1000
            vals.append(int(v))
        except: pass
    for m in re.finditer(r"(\d{4,6})\s*BRL", text, re.I):
        try: vals.append(int(m.group(1)))
        except: pass
    # USD fallback ~5x (apenas indicativo)
    for m in re.finditer(r"(?<![Rr])\$\s*([\d\.\,]+)", text):
        try:
            raw = m.group(1).replace(".", "").replace(",", ".")
            v = float(raw)
            if v > 500:  # evitar $5
                vals.append(int(v*5))
        except: pass
    return max(vals) if vals else 0

_LEVEL_PATTERNS = [
    ("estagio", re.compile(r"\b(est[áa]gio|estagi[áa]ri[oa]|intern|internship|trainee)\b")),
    ("junior", re.compile(r"\b(junior|j[úu]nior|jr)\b")),
    ("pleno", re.compile(r"\b(pleno|mid[- ]?level|mid[- ]?senior)\b")),
    ("senior", re.compile(r"\b(senior|s[êe]nior|sr|staff|principal|lead|tech lead)\b")),
]

def _match_level(text: str) -> str:
    for level, pat in _LEVEL_PATTERNS:
        if pat.search(text):
            return level
    return ""

def detect_level(title: str, desc: str) -> str:
    """Nível por palavra inteira (\\b) — antes era substring, e 'intern' casava com
    'internet'/'internacional' (vaga Pleno virava 'estágio'). O título tem prioridade: a
    descrição costuma citar outros níveis ('mentorar júniores')."""
    lvl = _match_level((title or "").lower())
    if lvl:
        return lvl
    return _match_level((desc or "").lower()) or "nao_especificado"

def _contains_term(text: str, term: str) -> bool:
    """Termo como palavra inteira, sem casar dentro de outra ('java' não casa 'javascript')."""
    term = (term or "").strip()
    if not term:
        return False
    return re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", text, re.I) is not None

_REMOTE_SIGNALS = ["remoto", "remote", "home office", "trabalho remoto", "100% remoto", "full remote", "totalmente remoto", "work from home", "wfh", "anywhere"]
_HYBRID_SIGNALS = ["híbrido", "hibrido", "hybrid", "modelo híbrido", "parcialmente remoto"]
_ONSITE_SIGNALS = ["presencial", "on-site", "onsite", "in-office", "no escritório", "comparecer ao escritório"]

def detect_work_mode(location: str, title: str, desc: str) -> str:
    """Detecta regime de trabalho (remoto/hibrido/presencial) por sinais de texto — heurística
    baseada em palavra-chave, como detect_level; pode errar, mas é melhor que não filtrar nada
    (comportamento anterior: o Regime da GUI não filtrava vaga nenhuma, só mudava o texto da
    busca). Retorna 'indefinido' se não achar nenhum sinal, e nesse caso a vaga NÃO é rejeitada
    (mesma filosofia do nível 'nao_especificado')."""
    t = f"{location} {title} {desc}".lower()
    has_remote = any(s in t for s in _REMOTE_SIGNALS)
    has_hybrid = any(s in t for s in _HYBRID_SIGNALS)
    has_onsite = any(s in t for s in _ONSITE_SIGNALS)
    if has_hybrid:
        return "hibrido"
    if has_remote and not has_onsite:
        return "remoto"
    if has_onsite:
        return "presencial"
    return "indefinido"

_CLT_SIGNALS = [r"\bclt\b", r"carteira assinada", r"regime clt"]
_PJ_SIGNALS = [r"\bpj\b", r"pessoa jur[íi]dica", r"presta[çc][ãa]o de servi[çc]o"]

def detect_contract_type(title: str, desc: str) -> str:
    """Detecta CLT/PJ por sinais de texto — mesma heurística/limitação de detect_work_mode.
    'pj' isolado é ambíguo o bastante (2 letras) pra justificar \\b (word boundary) em vez de
    substring simples, evitando casar dentro de outra palavra."""
    t = f"{title} {desc}".lower()
    has_clt = any(re.search(p, t) for p in _CLT_SIGNALS)
    has_pj = any(re.search(p, t) for p in _PJ_SIGNALS)
    if has_clt and not has_pj:
        return "clt"
    if has_pj and not has_clt:
        return "pj"
    return "indefinido"

def is_pcd(text: str) -> bool:
    if not text: return False
    t=text.lower()
    return any(k in t for k in ["pcd","pessoa com deficiência","vaga afirmativa","exclusiva pcd"])

def requires_english(text: str) -> bool:
    if not text: return False
    t=text.lower()
    return any(k in t for k in ["inglês avançado","ingles avançado","english fluent","inglês fluente","english advanced","inglês intermediário"])

def requires_us_location(text: str) -> bool:
    """Detecta vagas do LinkedIn/exterior que exigem estar nos EUA (autorização de trabalho,
    cidadania, ou 'apenas candidatos dos EUA') — inaplicável pra quem mora no Brasil, mas
    aparecia no relatório porque buscas em inglês (ex: 'Desenvolvedor Python' -> 'Python
    Developer') trazem vagas americanas junto com as brasileiras."""
    if not text: return False
    t = text.lower()
    return any(re.search(p, t) for p in [
        r"authorized to work in the united states",
        r"must be (?:currently )?located in the united states",
        r"u\.?s\.?\s*applicants only",
        r"united states only",
        r"must be a u\.?s\.?\s*citizen",
        r"require[sd]? u\.?s\.?\s*citizenship",
    ])

# Códigos de 2 letras dos EUA que NÃO colidem com sigla de estado brasileiro (ex: "PA" é
# Pensilvânia E Pará — ambíguo, então fica de fora e confia só no nome completo/país).
_US_STATE_CODES_UNAMBIGUOUS = {
    "AK","AZ","AR","CA","CO","CT","DE","FL","GA","HI","ID","IL","IN","IA","KS","KY","LA",
    "ME","MD","MI","MN","MO","NE","NV","NH","NJ","NM","NY","NC","ND","OH","OK","OR","RI",
    "SD","TN","TX","UT","VT","VA","WA","WV","WI","WY","DC",
}
_US_STATE_NAMES = [
    "alabama","alaska","arizona","arkansas","california","colorado","connecticut","delaware",
    "florida","georgia","hawaii","idaho","illinois","indiana","iowa","kansas","kentucky",
    "louisiana","maine","maryland","massachusetts","michigan","minnesota","mississippi",
    "missouri","montana","nebraska","nevada","new hampshire","new jersey","new mexico",
    "new york","north carolina","north dakota","ohio","oklahoma","oregon","pennsylvania",
    "rhode island","south carolina","south dakota","tennessee","texas","utah","vermont",
    "virginia","washington","west virginia","wisconsin","wyoming",
]

# Cidades dos EUA nos estados "ambíguos" acima, pra quando o location vem sem sigla de
# estado nem país (ex: "Mobile", Alabama). Checado SÓ no campo location, nunca no título,
# pra não confundir com "Desenvolvedor Mobile" (sobre desenvolvimento mobile).
_US_AMBIGUOUS_STATE_CITIES = [
    "mobile", "birmingham", "huntsville", "tuscaloosa", "hoover",  # Alabama
    "boston", "cambridge", "worcester", "lowell", "quincy",  # Massachusetts
    "billings", "missoula", "bozeman", "great falls", "helena",  # Montana
    "gulfport", "biloxi", "hattiesburg", "southaven",  # Mississippi
    "philadelphia", "pittsburgh", "allentown", "erie",  # Pennsylvania
    "charleston", "spartanburg", "myrtle beach",  # South Carolina
]

def is_foreign_job_location(location: str, title: str = "") -> bool:
    """Detecta vaga situada no exterior (na prática, quase sempre EUA vindo do LinkedIn) pelo
    campo location/título — diferente de requires_us_location(), que olha o texto da descrição.
    NÃO barra vaga remota brasileira que aceita candidato no exterior, só quando a VAGA em si
    está localizada lá fora."""
    combined = f"{location} {title}".lower()
    if not combined.strip():
        return False
    if any(k in combined for k in ["estados unidos", "united states", "u.s.a"]):
        return True
    # "USA" só como sigla em maiúsculas e palavra inteira — ' usa' casava 'usabilidade'/'usando'
    if re.search(r"\bUSA\b", f"{location} {title}"):
        return True
    if any(name in combined for name in _US_STATE_NAMES):
        return True
    # padrão "Cidade, XX" (ou "Cidade, XX/", como em títulos com duas localizações)
    for code in re.findall(r",\s*([A-Za-z]{2})\b", location + " " + title):
        if code.upper() in _US_STATE_CODES_UNAMBIGUOUS:
            return True
    loc_l = (location or "").lower()
    if any(re.search(r"\b" + re.escape(city) + r"\b", loc_l) for city in _US_AMBIGUOUS_STATE_CITIES):
        return True
    return False

def parse_published_days(job: Dict) -> int | None:
    """Tenta extrair idade da vaga em dias (se tiver campo). Retorna None se não disponível."""
    for key in ["publication_date","published_at","created_at","date_posted"]:
        v = job.get(key)
        if v:
            try:
                # Remotive: 2024-08-26T...
                dt = datetime.fromisoformat(v.replace("Z","+00:00"))
                # naive compare
                delta = datetime.now(dt.tzinfo) - dt
                return delta.days
            except: pass
    txt = (job.get("description","") + " " + job.get("title","")).lower()
    # "há 2 dias", "2 days ago"
    m = re.search(r"há\s*(\d+)\s*dias?", txt)
    if m: return int(m.group(1))
    m = re.search(r"(\d+)\s*days?\s*ago", txt)
    if m: return int(m.group(1))
    # "Publicada em 25/08" ou "25/08/2026" (Catho/InfoJobs/Vagas.com mostram data absoluta,
    # não relativa — sem isso a vaga passava despercebida pelo filtro de idade máxima)
    m = re.search(r"public(?:ada|ado)\s+em\s+(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?", txt)
    if m:
        day, month, year = m.groups()
        try:
            day, month = int(day), int(month)
            year = int(year) if year else datetime.now().year
            if year < 100:
                year += 2000
            pub_date = datetime(year, month, day)
            if pub_date > datetime.now():
                pub_date = pub_date.replace(year=year - 1)
            return (datetime.now() - pub_date).days
        except ValueError:
            pass
    return None

RELEVANCE_TITLE = 3   # pontos por palavra obrigatória encontrada no título
RELEVANCE_BODY = 1    # pontos por palavra obrigatória encontrada só na descrição
DEFAULT_MIN_RELEVANCE = 3

def matches_filters(job: Dict, cfg: Dict) -> tuple[bool, str]:
    """
    cfg keys: min_salary, level, exclude_keywords[], max_age_days, only_pcd, english_filter
    (indiferente/sim/nao), blocked_companies[], mandatory_words[], work_mode
    (indiferente/remoto/presencial/hibrido), contract_type (indiferente/clt/pj),
    presencial_location (nome de cidade, só filtra se work_mode for presencial/hibrido)
    Retorna (passou, motivo_rejeição)
    """
    title = job.get("title","") or ""
    company = job.get("company","") or ""
    desc = job.get("description","") or ""
    combined = f"{title} {desc}".lower()
    company_l = company.lower()

    # 1. Excluir palavras-chave
    for kw in cfg.get("exclude_keywords", []):
        if _contains_term(combined, kw):
            return False, f"excluir_keyword:{kw}"

    # 2. Relevância por peso (palavras obrigatórias): cada palavra vale 3 pontos se aparece no
    # TÍTULO e 1 se só na descrição (palavra inteira). A vaga precisa somar `min_relevance`
    # (padrão 3). Antes bastava UMA palavra em qualquer lugar — termos genéricos (HTML, Expo...)
    # deixavam passar vaga de estacionamento e de degustadora.
    mand = [w for w in cfg.get("mandatory_words",[]) if w.strip()]
    if mand:
        title_l = title.lower()
        points = sum(RELEVANCE_TITLE if _contains_term(title_l, w) else (RELEVANCE_BODY if _contains_term(combined, w) else 0) for w in mand)
        try:
            min_rel = max(1, int(cfg.get("min_relevance", DEFAULT_MIN_RELEVANCE)))
        except (TypeError, ValueError):
            min_rel = DEFAULT_MIN_RELEVANCE
        if points == 0:
            return False, "sem_palavra_obrigatoria"
        if points < min_rel:
            return False, f"relevancia_baixa:{points}<{min_rel}"

    # 3. Empresas bloqueadas
    for b in cfg.get("blocked_companies",[]):
        if _contains_term(company_l, b):
            return False, f"empresa_bloqueada:{b}"

    # 5. Salário mínimo
    min_sal = int(cfg.get("min_salary",0) or 0)
    if min_sal > 0:
        sal = parse_salary(desc + " " + title)
        if sal and sal < min_sal:
            return False, f"salario_baixo:{sal}<{min_sal}"
        # se não encontrou salário, não rejeita (mantém vaga)

    # 6. Nível
    level_cfg = cfg.get("level","indiferente")
    if level_cfg and level_cfg != "indiferente":
        lvl = detect_level(title, desc)
        # mapear junior/pleno/senior: se cfg pede 'senior' mas vaga é junior, rejeita
        # simplificado: nível deve conter substring
        if level_cfg.lower() not in lvl and lvl != "nao_especificado":
            # permitir senior quando pede pleno? não - ser estrito
            # mas se vaga nao especificado, passa
            return False, f"nivel_incompativel:{lvl}!={level_cfg}"

    # 7. Apenas PCD
    if cfg.get("only_pcd"):
        if not is_pcd(desc):
            return False, "nao_e_pcd"

    # 8. Inglês
    eng = cfg.get("english_filter","indiferente")
    if eng == "sim" and not requires_english(desc):
        return False, "nao_exige_ingles"
    if eng == "nao" and requires_english(desc):
        return False, "exige_ingles"

    # 8.5. Vaga exige localização/autorização nos EUA (comum em vagas do LinkedIn em inglês
    # que "vazam" pra buscas genéricas tipo "Python Developer" — inaplicável no Brasil)
    if requires_us_location(desc):
        return False, "exige_localizacao_eua"

    # 8.6. Vaga está fisicamente no exterior (campo location/título), mesmo quando a descrição
    # não usa nenhuma frase-padrão de "só EUA" — ex: "Reston, Virginia" ou "Tampa, FL" direto
    # no location, sem "authorized to work..." em lugar nenhum do texto.
    if is_foreign_job_location(job.get("location",""), title):
        return False, "vaga_no_exterior"

    # 9. Idade da vaga
    max_age = int(cfg.get("max_age_days",0) or 0)
    if max_age > 0:
        age = parse_published_days(job)
        if age is not None and age > max_age:
            return False, f"vaga_antiga:{age}d>{max_age}d"

    # 10. Regime de trabalho (remoto/presencial/híbrido) — antes só mudava o texto da busca,
    # não filtrava vaga nenhuma de verdade (Gupy/LinkedIn/Catho/etc. podiam devolver vaga
    # presencial mesmo com "Regime: remoto" selecionado).
    work_mode_cfg = cfg.get("work_mode", "indiferente")
    if work_mode_cfg and work_mode_cfg != "indiferente":
        detected_mode = detect_work_mode(job.get("location",""), title, desc)
        if detected_mode != "indefinido" and detected_mode != work_mode_cfg:
            return False, f"regime_incompativel:{detected_mode}!={work_mode_cfg}"

    # 11. Tipo de contrato (CLT/PJ) — mesmo problema do regime: salvo na config, nunca lido.
    contract_cfg = cfg.get("contract_type", "indiferente")
    if contract_cfg and contract_cfg != "indiferente":
        detected_contract = detect_contract_type(title, desc)
        if detected_contract != "indefinido" and detected_contract != contract_cfg:
            return False, f"contrato_incompativel:{detected_contract}!={contract_cfg}"

    # 12. Localização presencial/híbrido — antes só mudava o texto da busca (mesmo problema).
    # Match por nome de cidade no texto (sem geocoding: cfg não tem campo de raio em km na
    # GUI hoje, e chamar Nominatim por vaga no meio do filtro síncrono adicionaria uma
    # dependência de rede lenta/instável a um caminho que hoje é 100% local e rápido).
    presencial_loc = (cfg.get("presencial_location") or "").strip()
    if presencial_loc and work_mode_cfg in ("presencial", "hibrido"):
        cidade = presencial_loc.split(",")[0].strip().lower()
        job_loc_l = (job.get("location","") or "").lower()
        if cidade and job_loc_l and cidade not in job_loc_l and not any(s in job_loc_l for s in _REMOTE_SIGNALS):
            return False, f"cidade_diferente:{job.get('location','')}!={presencial_loc}"

    return True, "ok"

def filter_jobs(jobs: List[Dict], cfg: Dict) -> List[Dict]:
    out=[]
    for j in jobs:
        ok, reason = matches_filters(j, cfg)
        j["_filter_reason"] = reason
        if ok:
            out.append(j)
    return out
