import os
import time
import random
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.application import MIMEApplication
from pathlib import Path
from urllib.parse import urlparse

from config import Config
from logutil import log_print

def send_email_application(recipient_email: str, job_title: str, company: str, cover_letter: str, pdf_path: str) -> bool:
    """Envia candidatura via E-mail (SMTP) com o curriculo otimizado em anexo."""
    if not Config.SMTP_USER or not Config.SMTP_PASS:
        log_print(f"[Sender SMTP] Credenciais SMTP não configuradas no .env. Ignorando envio por e-mail para {recipient_email}.")
        return False
        
    try:
        msg = MIMEMultipart()
        msg['From'] = Config.SMTP_USER
        msg['To'] = recipient_email
        msg['Subject'] = f"Candidatura: {job_title} - {company}"
        
        # Corpo do e-mail (Carta de apresentação)
        msg.attach(MIMEText(cover_letter, 'plain', 'utf-8'))
        
        # Anexo do PDF
        pdf_file = Path(pdf_path) if pdf_path else None
        if not pdf_file or not pdf_file.exists():
            # antes o e-mail saía SEM currículo e a vaga ficava 'applied'
            log_print(f"[Sender SMTP] PDF do currículo não encontrado ({pdf_path!r}) — envio para {recipient_email} cancelado.")
            return False
        with open(pdf_file, "rb") as f:
            part = MIMEApplication(f.read(), Name=pdf_file.name)
            part['Content-Disposition'] = f'attachment; filename="{pdf_file.name}"'
            msg.attach(part)
                
        # Conexão SMTP (timeout: sem ele um servidor parado travava o pipeline e o botão Parar)
        if int(Config.SMTP_PORT) == 465:
            server = smtplib.SMTP_SSL(Config.SMTP_HOST, Config.SMTP_PORT, timeout=30)
        else:
            server = smtplib.SMTP(Config.SMTP_HOST, Config.SMTP_PORT, timeout=30)
            server.starttls()
        try:
            server.login(Config.SMTP_USER, Config.SMTP_PASS)
            server.sendmail(Config.SMTP_USER, recipient_email, msg.as_string())
        finally:
            try:
                server.quit()   # o e-mail JÁ saiu se chegou aqui sem erro: falhar ao encerrar não pode marcar 'failed' e reenviar
            except Exception:
                pass
        
        log_print(f"[Sender SMTP] E-mail enviado com sucesso para {recipient_email}!")
        return True
    except Exception as e:
        log_print(f"[Sender SMTP] Erro ao enviar e-mail para {recipient_email}: {e}")
        return False

def _host_ok(url: str, domains) -> bool:
    """https e host igual ao domínio ou subdomínio dele — antes o roteamento era por SUBSTRING na URL
    ('evil.com/?ref=gupy.io' abria o site do atacante com a sessão salva e anexava o currículo)."""
    try:
        u = urlparse(url or "")
        host = (u.hostname or "").lower()
        return u.scheme == "https" and any(host == d or host.endswith("." + d) for d in domains)
    except Exception:
        return False


def _wait_until_closed(page, max_seconds: int = 1800):
    """Mantém a janela aberta até a pessoa fechar (ou 30 min): é ELA quem revisa e finaliza a candidatura.
    Antes o navegador fechava em segundos e o formulário preenchido sumia."""
    waited = 0
    while waited < max_seconds:
        try:
            if page.is_closed():
                return
            page.wait_for_timeout(1000)
        except Exception:
            return
        waited += 1


def apply_gupy_playwright(job_url: str, pdf_path: str, cover_letter: str) -> bool:
    """Abre a vaga da Gupy num navegador visível, clica em 'Candidatar-se' e anexa o PDF — NUNCA envia.
    Roda só quando a pessoa pede (Histórico → 'Abrir e preencher'); a janela fica aberta pra ela finalizar.
    Usa a sessão salva do login por navegador (aba 'IA & Conexões') quando disponível."""
    if not _host_ok(job_url, ("gupy.io",)):
        log_print(f"[Sender Gupy] URL fora de gupy.io ({job_url!r}) — não abri o navegador nem anexei o currículo.")
        return False
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        log_print("[Sender Gupy] Playwright não está instalado. Execute 'pip install playwright && playwright install'")
        return False
    import browser_auth

    log_print(f"[Sender Gupy] Abrindo a vaga no navegador: {job_url}")
    if not browser_auth.has_session("gupy"):
        log_print("[Sender Gupy] Sem sessão salva — faça login na aba 'IA & Conexões' pra abrir já logado. Continuando sem login (pode pedir login manual na janela).")
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=False, slow_mo=int(random.uniform(300, 500)))
            context = browser_auth.new_context(browser, "gupy")
            page = context.new_page()
            page.goto(job_url, timeout=30000)
            if not _host_ok(page.url, ("gupy.io",)):
                log_print(f"[Sender Gupy] A vaga redirecionou para fora da Gupy ({page.url}) — parei sem anexar nada.")
                browser.close()
                return False
            if browser_auth.has_session("gupy") and browser_auth.session_expired("gupy", page.url):
                log_print("[Sender Gupy] Sessão salva expirou — faça login novamente na aba 'IA & Conexões'.")
                try:
                    from notify import notify_all
                    notify_all("VampHunter — Sessão expirada", "Sua sessão da Gupy expirou. Faça login novamente na aba 'IA & Conexões'.")
                except Exception:
                    pass
            time.sleep(random.uniform(1.5, 3.0))
            apply_btn = page.query_selector("button:has-text('Candidatar-se'), a:has-text('Candidatar-se')")
            if apply_btn:
                try: apply_btn.hover(); time.sleep(random.uniform(0.5, 1.2))
                except Exception: pass
                apply_btn.click()
                time.sleep(random.uniform(1.5, 3.0))
            file_input = page.query_selector("input[type='file']")
            if file_input and pdf_path and os.path.exists(pdf_path) and _host_ok(page.url, ("gupy.io",)):
                file_input.set_input_files(pdf_path)
                log_print("[Sender Gupy] Currículo em PDF anexado no formulário da Gupy.")
            log_print("[Sender Gupy] Pronto: revise e finalize a candidatura na janela aberta. Feche a janela quando terminar.")
            _wait_until_closed(page)
            try: browser.close()
            except Exception: pass
            return True
    except Exception as e:
        log_print(f"[Sender Gupy] Erro na automação Gupy: {e}")
        return False


def apply_linkedin_playwright(job_url: str, pdf_path: str) -> bool:
    """Abre a vaga do LinkedIn num navegador visível (com a sessão salva) para a pessoa se candidatar
    — NUNCA clica em enviar nem preenche nada. A janela fica aberta até ela fechar."""
    if not _host_ok(job_url, ("linkedin.com",)):
        log_print(f"[Sender LinkedIn] URL fora de linkedin.com ({job_url!r}) — não abri o navegador.")
        return False
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        log_print("[Sender LinkedIn] Playwright não instalado.")
        return False
    import browser_auth

    log_print(f"[Sender LinkedIn] Abrindo a vaga no navegador: {job_url}")
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=False, slow_mo=int(random.uniform(300, 500)))
            context = browser_auth.new_context(browser, "linkedin")
            page = context.new_page()
            page.goto(job_url, timeout=30000)
            if browser_auth.has_session("linkedin") and browser_auth.session_expired("linkedin", page.url):
                log_print("[Sender LinkedIn] Sessão salva expirou — faça login novamente na aba 'IA & Conexões'.")
                try:
                    from notify import notify_all
                    notify_all("VampHunter — Sessão expirada", "Sua sessão do LinkedIn expirou. Faça login novamente na aba 'IA & Conexões'.")
                except Exception:
                    pass
            time.sleep(random.uniform(1.5, 3.0))
            if page.query_selector("button.jobs-apply-button"):
                log_print("[Sender LinkedIn] Botão Easy Apply encontrado — clique você mesmo para se candidatar.")
            else:
                log_print("[Sender LinkedIn] A vaga redireciona para site externo ou exige login.")
            _wait_until_closed(page)
            try: browser.close()
            except Exception: pass
            return True
    except Exception as e:
        log_print(f"[Sender LinkedIn] Erro no fluxo LinkedIn: {e}")
        return False


def open_for_manual_apply(job: dict, pdf_path: str = "", cover_letter: str = "") -> bool:
    """Chamado pelo botão 'Abrir e preencher' do Histórico. Bloqueia até a pessoa fechar a janela."""
    url = job.get("url") or ""
    if _host_ok(url, ("gupy.io",)):
        return apply_gupy_playwright(url, pdf_path, cover_letter)
    if _host_ok(url, ("linkedin.com",)):
        return apply_linkedin_playwright(url, pdf_path)
    log_print(f"[Sender] Só abro vagas da Gupy e do LinkedIn automaticamente; abra manualmente: {url}")
    return False


def apply_to_job(job: dict, pdf_path: str, cover_letter: str) -> str:
    """
    Decide o que fazer com uma vaga aprovada. O ÚNICO envio real é por e-mail (SMTP). Retorna o status:
    'applied' (e-mail enviado), 'prepared' (material pronto; a pessoa finaliza) ou 'failed' (SMTP configurado
    mas o envio falhou). Gupy/LinkedIn NÃO abrem navegador aqui: isso só acontece sob demanda
    (open_for_manual_apply), porque a automação nunca finaliza a candidatura sozinha.
    """
    contact_email = job.get('contact_email')

    if contact_email:
        if not (Config.SMTP_USER and Config.SMTP_PASS):
            log_print(f"[Sender] Vaga com e-mail de contato ({contact_email}), mas o SMTP não está configurado — material pronto para envio manual.")
            return 'prepared'
        success = send_email_application(contact_email, job['title'], job['company'], cover_letter, pdf_path)
        return 'applied' if success else 'failed'

    platform = (job.get('platform') or '').lower()
    if platform == 'linkedin_post':
        log_print(f"[Sender] Post de recrutador ({job.get('company')}): material pronto, contato manual com o autor.")
    else:
        log_print(f"[Sender] Materiais gerados para {job['company']} - {job['title']}: finalize a candidatura no site (Histórico → 'Abrir e preencher').")
    return 'prepared'
