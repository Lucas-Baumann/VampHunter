import os
import time
import random
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.application import MIMEApplication
from pathlib import Path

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
                
        # Conexão SMTP
        server = smtplib.SMTP(Config.SMTP_HOST, Config.SMTP_PORT)
        server.starttls()
        server.login(Config.SMTP_USER, Config.SMTP_PASS)
        server.sendmail(Config.SMTP_USER, recipient_email, msg.as_string())
        try:
            server.quit()
        except Exception:
            pass   # o e-mail JÁ saiu: falhar ao encerrar a conexão não pode marcar 'failed' e reenviar
        
        log_print(f"[Sender SMTP] E-mail enviado com sucesso para {recipient_email}!")
        return True
    except Exception as e:
        log_print(f"[Sender SMTP] Erro ao enviar e-mail para {recipient_email}: {e}")
        return False

def apply_gupy_playwright(job_url: str, pdf_path: str, cover_letter: str) -> bool:
    """Automatiza o preenchimento inicial na Gupy via Playwright: anexa o PDF otimizado.
    Usa a sessão salva do login por navegador (aba 'IA & Conexões') quando disponível,
    senão o candidato teria que logar manualmente toda vez."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        log_print("[Sender Gupy] Playwright não está instalado. Execute 'pip install playwright && playwright install'")
        return False
    import browser_auth

    # modo seguro: delay randômico + aviso anti-ban
    delay = random.uniform(2.5, 5.5)
    log_print(f"[Sender Gupy] Iniciando automacao do navegador para a vaga: {job_url} (delay seguro {delay:.1f}s)")
    log_print("[Aviso] Modo seguro ativo: ritmo humano, delays randômicos para evitar softban 999/429 (15min-24h). Mantenha limite diário ≤20.")
    if not browser_auth.has_session("gupy"):
        log_print("[Sender Gupy] Sem sessão salva — faça login na aba 'IA & Conexões' pra candidatura preencher automaticamente já logado. Continuando sem login (pode pedir login manual na janela).")
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=False, slow_mo=int(random.uniform(400,700)))
            context = browser_auth.new_context(browser, "gupy")
            page = context.new_page()
            page.goto(job_url, timeout=30000)
            if browser_auth.has_session("gupy") and browser_auth.session_expired("gupy", page.url):
                log_print("[Sender Gupy] Sessão salva expirou — faça login novamente na aba 'IA & Conexões'.")
                try:
                    from notify import notify_all
                    notify_all("VampHunter — Sessão expirada", "Sua sessão da Gupy expirou. Faça login novamente na aba 'IA & Conexões'.")
                except Exception:
                    pass
            time.sleep(random.uniform(2.0, 4.0))
            apply_btn = page.query_selector("button:has-text('Candidatar-se'), a:has-text('Candidatar-se')")
            if apply_btn:
                # movimento humano: hover antes do click
                try: apply_btn.hover(); time.sleep(random.uniform(0.5,1.2))
                except: pass
                apply_btn.click()
                time.sleep(random.uniform(1.5,3.0))
            file_input = page.query_selector("input[type='file']")
            if file_input and os.path.exists(pdf_path):
                file_input.set_input_files(pdf_path)
                log_print("[Sender Gupy] Curriculo otimizado em PDF anexado no formulario Gupy.")
                time.sleep(random.uniform(2.0,4.0))
            log_print("[Sender Gupy] Formulario inicial preenchido. Finalizando sessão...")
            time.sleep(random.uniform(1.0,2.0))
            browser.close()
            # delay entre vagas
            time.sleep(delay)
            return True
    except Exception as e:
        log_print(f"[Sender Gupy] Erro na automacao Gupy: {e}")
        return False

def apply_linkedin_playwright(job_url: str, pdf_path: str) -> bool:
    """
    Automacao com ritmo humano para vagas LinkedIn Easy Apply via Playwright.
    Usa a sessão salva do login por navegador (aba 'IA & Conexões') quando disponível.
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        log_print("[Sender LinkedIn] Playwright não instalado.")
        return False
    import browser_auth

    delay = random.uniform(3.0, 6.0)
    log_print(f"[Sender LinkedIn] Acessando vaga no LinkedIn: {job_url} (delay seguro {delay:.1f}s)")
    log_print("[Aviso] LinkedIn Easy Apply com ritmo humano — limite diário ≤20 evita bloqueio 999/429.")
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=False, slow_mo=int(random.uniform(600,900)))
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
            time.sleep(random.uniform(2.0,4.5))
            easy_apply_btn = page.query_selector("button.jobs-apply-button")
            if easy_apply_btn:
                try: easy_apply_btn.hover(); time.sleep(random.uniform(0.7,1.5))
                except: pass
                log_print("[Sender LinkedIn] Botao Easy Apply encontrado! (Se o login for necessário, faça-o no navegador aberto).")
                time.sleep(random.uniform(3.0,6.0))
            else:
                log_print("[Sender LinkedIn] Vaga redireciona para site externo ou requer login.")
            time.sleep(random.uniform(1.0,2.5))
            browser.close()
            time.sleep(delay)
            return True
    except Exception as e:
        log_print(f"[Sender LinkedIn] Erro no fluxo LinkedIn: {e}")
        return False

def apply_to_job(job: dict, pdf_path: str, cover_letter: str) -> str:
    """
    Seleciona a melhor estratégia de envio de acordo com a vaga (E-mail, Gupy, LinkedIn ou Link Direto).
    Retorna o status resultante: 'applied' (só envio SMTP real), 'prepared' ou 'failed'.
    """
    contact_email = job.get('contact_email')
    platform = job.get('platform', '').lower()
    url = job.get('url', '')
    
    # 1. Se tem e-mail direto de contato -> Prioridade 1: SMTP
    if contact_email:
        success = send_email_application(contact_email, job['title'], job['company'], cover_letter, pdf_path)
        return 'applied' if success else 'failed'
        
    # Post de recrutador (platform 'linkedin_post'): a URL é o perfil do autor, não uma vaga
    # com botão de candidatura — não há o que automatizar, o usuário contata o recrutador.
    if platform == 'linkedin_post':
        log_print(f"[Sender] Post de recrutador ({job.get('company')}): material pronto, contato manual com o autor.")
        return 'prepared'

    # 2/3. Gupy e LinkedIn: o Playwright só abre a vaga e pré-preenche (anexa PDF / localiza
    # Easy Apply) — NUNCA clica em enviar. Por isso o resultado é 'prepared' (usuário
    # finaliza); 'applied' só é gravado por envio real (SMTP) ou marcação manual no Histórico.
    if 'gupy' in platform or 'gupy.io' in url:
        apply_gupy_playwright(url, pdf_path, cover_letter)
        return 'prepared'

    if 'linkedin' in platform or 'linkedin.com' in url:
        apply_linkedin_playwright(url, pdf_path)
        return 'prepared'

    # 4. Caso genérico -> Material fica pronto para o usuário enviar manualmente com 1 clique
    log_print(f"[Sender] Materiais otimizados gerados com sucesso para {job['company']} - {job['title']}.")
    return 'prepared'