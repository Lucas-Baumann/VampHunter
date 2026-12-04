import json, os, sys, threading, subprocess, webbrowser, re
from pathlib import Path
from datetime import datetime
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import customtkinter as ctk

from config import Config
from theme import get_active_theme
from gui_common import (
    OUTCOME_OPTIONS, Tooltip, info_icon, style_ttk, card,
    BASE_DIR, CURRICULUM_PATH, ENV_PATH, ENV_EXAMPLE, SEARCH_CONFIG_PATH, DB_PATH,
    load_curriculum, save_curriculum, load_env_dict, save_env_dict, load_search_config, save_search_config,
)

class HistoricoTabMixin:
    """Aba 6 - Historico: vagas processadas, aprovar/enviar manual, marcar resultado."""
    def _build_hist(self):
        f=self.tab_hist
        t=style_ttk()
        # botões/legenda ficavam soltos no fundo da aba (sem moldura) enquanto a tabela
        # embaixo já tinha borda arredondada - mesma moldura aqui pra não parecer duas
        # seções desencontradas.
        card_top, top = card(f, "Histórico de Candidaturas")
        card_top.pack(fill="x", pady=(0,10))
        btn_row=ctk.CTkFrame(top, fg_color="transparent"); btn_row.pack(fill="x")
        ctk.CTkButton(btn_row,text="🗑 Limpar Histórico",width=140,fg_color="transparent",border_width=1,border_color=t["danger"],
                      text_color=t["danger"],hover_color=t["window_bg"],command=self.clear_history).pack(side="right")
        ctk.CTkButton(btn_row,text="Atualizar",width=100,fg_color="transparent",border_width=1,border_color=t["border"],
                      text_color=t["text"],hover_color=t["window_bg"],command=self._refresh_hist).pack(side="right",padx=(0,8))
        # legenda em linha própria (não inline com os botões) - competindo por espaço com os
        # 2 botões nessa mesma fileira, o texto comprido ficava espremido/cortado.
        ctk.CTkLabel(top,text="Histórico (jobs.db) — duplo clique abre vaga. Clique no cabeçalho da coluna ordena (crescente → decrescente → sem ordenação)",
                     text_color=t["text_dim"],justify="left",anchor="w").pack(fill="x",pady=(4,8))

        # 2 fileiras em vez de uma só - com os 5 botões (+ excluir selecionadas, que não
        # cabia) numa linha só, o último ficava cortado pela borda do card (pack não
        # quebra linha sozinho quando estoura a largura disponível).
        actions=ctk.CTkFrame(top, fg_color="transparent"); actions.pack(fill="x")
        self.btn_approve_send=ctk.CTkButton(actions,text="✔ Aprovar e Enviar (selecionada)",fg_color=t["success"],
                                             hover_color=t["border"],command=self.approve_and_send_selected)
        self.btn_approve_send.pack(side="left",padx=(0,4))
        info_icon(actions,"Só funciona em vagas com status 'ready_to_send' (fila de revisão: vagas com sinal de risco, IA fora,\ne-mail que não bate com a empresa, ou com o envio automático desligado). Envia por e-mail (SMTP) com o\nPDF/carta já gerados; vagas sem e-mail ficam 'prepared' — use 'Abrir e preencher'.").pack(side="left")
        ctk.CTkButton(actions,text="📝 Marcar Outcome",fg_color="transparent",border_width=1,border_color=t["primary"],
                      text_color=t["primary"],hover_color=t["window_bg"],command=self.mark_job_outcome).pack(side="left",padx=(16,4))
        info_icon(actions,"Registra o resultado real da candidatura (entrevista, rejeitado, proposta...) - aceita\nselecionar várias vagas de uma vez (ctrl/shift+clique na lista) e marca o mesmo outcome\npra todas. Útil para no futuro avaliar se o score da IA realmente prediz sucesso.").pack(side="left")
        self.btn_gen_docs=ctk.CTkButton(actions,text="📄 Gerar PDF/Carta",fg_color="transparent",border_width=1,
                                         border_color=t["primary"],text_color=t["primary"],hover_color=t["window_bg"],
                                         command=self.generate_docs_selected)
        self.btn_gen_docs.pack(side="left",padx=(16,4))
        info_icon(actions,"Gera currículo otimizado + carta de apresentação pra vaga selecionada, mesmo que o\nmatch esteja abaixo do piso automático (50%) — dispara uma chamada de IA na hora.").pack(side="left")

        actions2=ctk.CTkFrame(top, fg_color="transparent"); actions2.pack(fill="x", pady=(8,0))
        ctk.CTkButton(actions2,text="✅ Marcar como enviada",fg_color="transparent",border_width=1,border_color=t["success"],
                      text_color=t["success"],hover_color=t["window_bg"],command=self.mark_applied_selected).pack(side="left",padx=(0,16))
        ctk.CTkButton(actions2,text="🌐 Abrir e preencher",fg_color="transparent",border_width=1,border_color=t["primary"],
                      text_color=t["primary"],hover_color=t["window_bg"],command=self.open_apply_selected).pack(side="left",padx=(0,4))
        info_icon(actions2,"Gupy/LinkedIn: abre a vaga num navegador (com a sua sessão salva) e, na Gupy, anexa o PDF.\nO app NUNCA envia a candidatura: você revisa e finaliza na janela, e depois usa 'Marcar como enviada'.\nNão conta no limite diário.").pack(side="left")
        ctk.CTkButton(actions2,text="📂 Abrir PDF/Carta",fg_color="transparent",border_width=1,border_color=t["border"],
                      text_color=t["text"],hover_color=t["window_bg"],command=self.open_docs_selected).pack(side="left",padx=(12,0))
        ctk.CTkButton(actions2,text="📨 Follow-up",fg_color="transparent",border_width=1,border_color=t["primary"],
                      text_color=t["primary"],hover_color=t["window_bg"],command=self.open_followup_dialog).pack(side="left",padx=(16,4))
        info_icon(actions2,"Lista candidaturas realmente enviadas (status 'applied') sem resposta há N dias e gera um\nrascunho de e-mail de follow-up. Nada é enviado sozinho: você revisa, copia ou abre no\nseu e-mail. Máximo de 2 follow-ups por vaga.").pack(side="left")
        ctk.CTkButton(actions2,text="🗑 Excluir Selecionadas",fg_color="transparent",border_width=1,border_color=t["danger"],
                      text_color=t["danger"],hover_color=t["window_bg"],command=self.delete_selected_jobs).pack(side="left",padx=(16,4))
        info_icon(actions2,"Apaga só as vagas selecionadas (ctrl/shift+clique na lista) do Histórico e do Dashboard -\ndiferente de 'Limpar Histórico', que apaga tudo de uma vez. Opção de apagar junto o\nPDF/carta gerados pra elas.").pack(side="left")

        cols=("vaga","empresa","local","match","status","outcome","plataforma","risco")
        self._hist_col_labels={"vaga":"Vaga","empresa":"Empresa","local":"Local","match":"Match","status":"Status","outcome":"Outcome","plataforma":"Plataforma","risco":"Risco"}
        # coluna exibida -> coluna real do SQL, pra ordenação por clique no cabeçalho
        self._hist_col_to_sql={"vaga":"title","empresa":"company","local":"location","match":"match_score","status":"status","outcome":"outcome","plataforma":"platform","risco":"risk_flags"}
        # nenhuma coluna ordenada por padrão -> ordem natural (mais recente primeiro, por id)
        self._hist_sort_col=None; self._hist_sort_dir=None
        tree_outer=ctk.CTkFrame(f, fg_color=t["card_bg"], corner_radius=10, border_width=1, border_color=t["border"], bg_color=t["window_bg"])
        tree_outer.pack(fill="both",expand=True)
        self.tree=ttk.Treeview(tree_outer,columns=cols,show="headings",height=14,style="Vamp.Treeview")
        for c in cols: self.tree.heading(c,command=lambda c=c:self._sort_hist_by(c))
        self.tree.column("vaga",width=240); self.tree.column("empresa",width=150); self.tree.column("local",width=120); self.tree.column("match",width=55,anchor="center"); self.tree.column("status",width=95,anchor="center"); self.tree.column("outcome",width=100,anchor="center"); self.tree.column("plataforma",width=85,anchor="center"); self.tree.column("risco",width=150)
        self._update_hist_headers()
        self.tree.pack(fill="both",expand=True,padx=8,pady=8); self.tree.bind("<Double-Button-1>",self._on_hist_dbl); self._refresh_hist()
    def _update_hist_headers(self):
        for c in self.tree["columns"]:
            label=self._hist_col_labels.get(c,c.capitalize())
            if c==self._hist_sort_col:
                label += " ▲" if self._hist_sort_dir=="asc" else " ▼"
            self.tree.heading(c,text=label)
    def _sort_hist_by(self,col):
        # ciclo de 3 estados por coluna, tipo planilha: crescente -> decrescente -> sem
        # ordenação (volta pra ordem natural por id). Clicar em outra coluna reinicia o
        # ciclo nela (crescente) e some com a setinha da coluna anterior.
        if self._hist_sort_col != col:
            self._hist_sort_col=col; self._hist_sort_dir="asc"
        elif self._hist_sort_dir=="asc":
            self._hist_sort_dir="desc"
        else:
            self._hist_sort_col=None; self._hist_sort_dir=None
        self._update_hist_headers()
        self._refresh_hist()
    def _refresh_hist(self):
        try:
            from db import list_history
            for i in self.tree.get_children(): self.tree.delete(i)
            if not DB_PATH.exists(): return
            sql_col=self._hist_col_to_sql.get(self._hist_sort_col) if self._hist_sort_col else None
            for r in list_history(sql_col,self._hist_sort_dir or "asc"):
                risco=(r["risk_flags"] or "").replace(",",", ")
                self.tree.insert("",tk.END,iid=str(r["id"]),values=(r["title"],r["company"],r["location"],f"{r['match_score'] or 0}%",r["status"],r["outcome"] or "-",r["platform"],("⚠ "+risco) if risco else "-"))
        except Exception: pass
    def _on_hist_dbl(self,ev):
        sel=self.tree.selection()
        if not sel: return
        try:
            from db import get_job
            row=get_job(int(sel[0]))
            if row and row["url"] and str(row["url"]).lower().startswith(("http://","https://")): webbrowser.open(row["url"])
        except Exception: pass
    def approve_and_send_selected(self):
        sel=self.tree.selection()
        if not sel: messagebox.showinfo("Aprovar e Enviar","Selecione uma vaga na lista."); return
        job_id=int(sel[0])
        try:
            from db import get_job
            row=get_job(job_id)
        except Exception as e: messagebox.showerror("Aprovar e Enviar",str(e)); return
        if not row: messagebox.showwarning("Aprovar e Enviar","Vaga não encontrada."); return
        if row["status"]!="ready_to_send":
            messagebox.showinfo("Aprovar e Enviar",f"Status atual: '{row['status']}'.\nSó é possível aprovar vagas com status 'ready_to_send' (aguardando revisão)."); return
        # mesmo limite diário de ENVIOS reais que o pipeline automático respeita (main.py) -
        # o risco de softban vem da ação de automação em si (Playwright/SMTP), não de quem
        # clicou o botão, então avisa e deixa a pessoa decidir se quer estourar o limite.
        try:
            from db import count_sends_today
            from config import Config
            _daily_limit = int(self.search_cfg.get("daily_limit", Config.DAILY_LIMIT) or Config.DAILY_LIMIT)
            _sent_today = count_sends_today()
            if _daily_limit > 0 and _sent_today >= _daily_limit:
                if not messagebox.askyesno("Limite diário de envios", f"Você já enviou {_sent_today} candidatura(s) hoje (limite configurado: {_daily_limit}).\nEnviar esta mesmo assim?"):
                    return
        except Exception:
            pass
        dest=(row["contact_email"] or "").strip()
        if dest and not messagebox.askyesno("Aprovar e Enviar",f"Enviar currículo e carta por e-mail para:\n\n{dest}\n\nEsse endereço foi extraído do texto da vaga — confira que é mesmo da empresa. Enviar?"):
            return
        cover_text=""
        try:
            if row["cover_letter_path"] and Path(row["cover_letter_path"]).exists():
                cover_text=Path(row["cover_letter_path"]).read_text(encoding="utf-8")
        except Exception: pass
        # apply_to_job dispara SMTP/Playwright (pode levar dezenas de segundos, com delays
        # propositais anti-softban) — rodar isso direto no callback do botão travava a janela
        # inteira até terminar. Segue o mesmo padrão de thread+after() já usado em
        # execucao.py:run_automation pra não travar o mainloop do Tkinter.
        row_dict=dict(row)
        self.btn_approve_send.configure(state="disabled", text="Enviando…")
        def worker():
            try:
                from sender import apply_to_job
                from db import update_job_status, log_send_attempt
                status=apply_to_job(row_dict, row_dict.get("resume_pdf_path") or "", cover_text)
                if status=='applied': log_send_attempt(job_id)   # só o envio que saiu conta no limite diário
                update_job_status(job_id, status)
                def done_ok():
                    self.btn_approve_send.configure(state="normal", text="✔ Aprovar e Enviar (selecionada)")
                    messagebox.showinfo("Aprovar e Enviar",f"{row_dict['title']} @ {row_dict['company']} → status: {status}")
                    self._refresh_hist(); self._refresh_dashboard()
                self.after(0, done_ok)
            except Exception as e:
                def done_err():
                    self.btn_approve_send.configure(state="normal", text="✔ Aprovar e Enviar (selecionada)")
                    messagebox.showerror("Aprovar e Enviar",str(e))
                self.after(0, done_err)
        threading.Thread(target=worker, daemon=True).start()
    def open_apply_selected(self):
        sel=self.tree.selection()
        if not sel: messagebox.showinfo("Abrir e preencher","Selecione uma vaga na lista."); return
        try:
            from db import get_job
            row=get_job(int(sel[0]))
        except Exception as e: messagebox.showerror("Abrir e preencher",str(e)); return
        if not row: messagebox.showwarning("Abrir e preencher","Vaga não encontrada."); return
        job=dict(row)
        def worker():
            try:
                from sender import open_for_manual_apply
                ok=open_for_manual_apply(job, job.get('resume_pdf_path') or '', '')
            except Exception as e:
                ok=False; print(f'[Histórico] {e}')
            if not ok:
                self.after(0, lambda: (webbrowser.open(job['url']) if str(job.get('url') or '').lower().startswith(('http://','https://')) else None))   # sem automação: abre no navegador padrão
        threading.Thread(target=worker, daemon=True).start()
    def generate_docs_selected(self):
        sel=self.tree.selection()
        if not sel: messagebox.showinfo("Gerar PDF/Carta","Selecione uma vaga na lista."); return
        job_id=int(sel[0])
        try:
            from db import get_job
            row=get_job(job_id)
        except Exception as e: messagebox.showerror("Gerar PDF/Carta",str(e)); return
        if not row: messagebox.showwarning("Gerar PDF/Carta","Vaga não encontrada."); return
        if not messagebox.askyesno("Gerar PDF/Carta", f"Gerar currículo otimizado + carta de apresentação pra:\n{row['title']} @ {row['company']}\n\nIsso dispara uma chamada de IA agora (mesmo com match de {row['match_score'] or 0}%). Continuar?"):
            return
        row_dict=dict(row)
        # mesma chamada de IA cara que process_job_ats() usa acima do piso automático - aqui
        # roda sem checar o piso, já que é decisão explícita do usuário, não do pipeline. Roda
        # em thread (mesmo padrão de approve_and_send_selected) pra não travar a GUI.
        self.btn_gen_docs.configure(state="disabled", text="Gerando…")
        def worker():
            try:
                from ats_optimizer import generate_docs_for_job
                from db import update_job_status
                res=generate_docs_for_job(job_id, row_dict["title"], row_dict["company"], row_dict["description"])
                update_job_status(job_id, row_dict["status"], resume_path=res["resume_path"], cover_path=res["cover_path"])
                def done_ok():
                    self.btn_gen_docs.configure(state="normal", text="📄 Gerar PDF/Carta")
                    messagebox.showinfo("Gerar PDF/Carta",f"Gerado com sucesso pra {row_dict['title']} @ {row_dict['company']}.\nUse '📂 Abrir PDF/Carta' pra visualizar.")
                    self._refresh_hist()
                self.after(0, done_ok)
            except Exception as e:
                def done_err():
                    self.btn_gen_docs.configure(state="normal", text="📄 Gerar PDF/Carta")
                    messagebox.showerror("Gerar PDF/Carta",str(e))
                self.after(0, done_err)
        threading.Thread(target=worker, daemon=True).start()
    def open_docs_selected(self):
        sel=self.tree.selection()
        if not sel: messagebox.showinfo("Abrir PDF/Carta","Selecione uma vaga na lista."); return
        job_id=int(sel[0])
        try:
            from db import get_job
            row=get_job(job_id)
        except Exception as e: messagebox.showerror("Abrir PDF/Carta",str(e)); return
        if not row or not (row["resume_pdf_path"] or row["cover_letter_path"]):
            messagebox.showinfo("Abrir PDF/Carta","Essa vaga ainda não tem PDF/carta gerados. Use '📄 Gerar PDF/Carta' primeiro."); return
        opened=False
        if row["resume_pdf_path"] and Path(row["resume_pdf_path"]).exists():
            self._open_folder(row["resume_pdf_path"]); opened=True
        if row["cover_letter_path"] and Path(row["cover_letter_path"]).exists():
            self._open_folder(row["cover_letter_path"]); opened=True
        if not opened:
            messagebox.showwarning("Abrir PDF/Carta","Os caminhos salvos no banco não existem mais no disco (arquivo movido/apagado).")
    def mark_applied_selected(self):
        """Confirmação manual: Gupy/LinkedIn só pré-preenchem ('prepared') — quando você
        finaliza a candidatura no site, marque aqui pra virar 'applied' (usa applied_at)."""
        sel=self.tree.selection()
        if not sel: messagebox.showinfo("Marcar como enviada","Selecione ao menos uma vaga na lista."); return
        try:
            from db import update_job_status
            for s in sel: update_job_status(int(s), "applied")
            self._refresh_hist(); self._refresh_dashboard()
        except Exception as e: messagebox.showerror("Marcar como enviada",str(e))
    def open_followup_dialog(self):
        """Candidaturas 'applied' paradas há N dias + rascunho de follow-up (humano no circuito)."""
        from db import get_stale_applications, mark_followup_done
        from followup import build_followup_draft, mailto_link, days_since
        t=get_active_theme()
        top=ctk.CTkToplevel(self); top.title("Follow-up de candidaturas paradas"); top.geometry("760x560"); top.transient(self)
        head=ctk.CTkFrame(top,fg_color="transparent"); head.pack(fill="x",padx=12,pady=(12,6))
        ctk.CTkLabel(head,text="Sem resposta há pelo menos").pack(side="left")
        var_days=tk.StringVar(value="7")
        ctk.CTkEntry(head,textvariable=var_days,width=50).pack(side="left",padx=6)
        ctk.CTkLabel(head,text="dias").pack(side="left")
        lst=tk.Listbox(top,height=7,activestyle="none",exportselection=False)
        lst.pack(fill="x",padx=12,pady=6)
        txt=ctk.CTkTextbox(top,height=230); txt.pack(fill="both",expand=True,padx=12,pady=6)
        state={"jobs":[],"draft":None,"job":None}
        def reload():
            try: d=max(1,int(var_days.get()))
            except Exception: d=7
            try: state["jobs"]=get_stale_applications(d)
            except Exception as e: messagebox.showerror("Follow-up",str(e),parent=top); return
            lst.delete(0,tk.END)
            for j in state["jobs"]:
                n=int(j.get("followup_count") or 0)
                lst.insert(tk.END,f"{days_since(j.get('followup_at') or j.get('applied_at'))}d · {j['title']} @ {j['company']}"+(f"  (follow-ups: {n})" if n else ""))
            txt.delete("1.0","end")
            if not state["jobs"]: txt.insert("1.0","Nenhuma candidatura parada nesse prazo.")
        def generate():
            sel=lst.curselection()
            if not sel: messagebox.showinfo("Follow-up","Selecione uma vaga na lista.",parent=top); return
            job=state["jobs"][sel[0]]; state["job"]=job
            try: cv=load_curriculum()
            except Exception: cv={}
            txt.delete("1.0","end"); txt.insert("1.0","Gerando rascunho…")
            def worker():
                try:
                    from ats_optimizer import call_llm
                    d=build_followup_draft(job,cv,call_llm)
                except Exception as e:
                    d=build_followup_draft(job,cv,None)
                def show():
                    state["draft"]=d; txt.delete("1.0","end")
                    txt.insert("1.0",f"Assunto: {d['subject']}\n\n{d['body']}\n\n[origem: {'IA' if d['source']=='llm' else 'modelo padrão'} — revise antes de enviar]")
                self.after(0,show)
            threading.Thread(target=worker,daemon=True).start()
        def copy():
            if not state["draft"]: return
            self.clipboard_clear(); self.clipboard_append(f"{state['draft']['subject']}\n\n{state['draft']['body']}")
        def open_mail():
            if not (state["draft"] and state["job"]): return
            to=state["job"].get("contact_email") or ""
            webbrowser.open(mailto_link(to,state["draft"]["subject"],state["draft"]["body"]))
        def done():
            if not state["job"]: return
            mark_followup_done(state["job"]["id"]); state["draft"]=None; state["job"]=None; reload()
        btns=ctk.CTkFrame(top,fg_color="transparent"); btns.pack(fill="x",padx=12,pady=(0,12))
        ctk.CTkButton(btns,text="Atualizar lista",width=110,command=reload,fg_color="transparent",border_width=1,border_color=t["border"],text_color=t["text"]).pack(side="left")
        ctk.CTkButton(btns,text="✍ Gerar rascunho",command=generate,fg_color=t["primary"]).pack(side="left",padx=8)
        ctk.CTkButton(btns,text="Copiar",width=70,command=copy,fg_color="transparent",border_width=1,border_color=t["border"],text_color=t["text"]).pack(side="left")
        ctk.CTkButton(btns,text="✉ Abrir no e-mail",command=open_mail,fg_color="transparent",border_width=1,border_color=t["border"],text_color=t["text"]).pack(side="left",padx=8)
        ctk.CTkButton(btns,text="✔ Marcar follow-up feito",command=done,fg_color=t["success"],hover_color=t["border"]).pack(side="right")
        reload()
    def mark_job_outcome(self):
        sel=self.tree.selection()
        if not sel: messagebox.showinfo("Outcome","Selecione uma vaga na lista."); return
        job_ids=[int(s) for s in sel]
        t=get_active_theme()
        top=ctk.CTkToplevel(self); top.title("Atualizar Outcome"); top.geometry("380x160"); top.transient(self); top.grab_set()
        label_txt="Resultado real da candidatura:" if len(job_ids)==1 else f"Resultado real da candidatura ({len(job_ids)} vagas selecionadas):"
        ctk.CTkLabel(top,text=label_txt).pack(anchor="w",padx=10,pady=(14,6))
        var_outcome=tk.StringVar(value="sem_resposta")
        ctk.CTkComboBox(top,variable=var_outcome,values=OUTCOME_OPTIONS,state="readonly").pack(fill="x",padx=10)
        def save():
            try:
                from db import update_job_outcome
                for jid in job_ids:
                    update_job_outcome(jid, var_outcome.get())
                self._refresh_hist(); self._refresh_dashboard()
            except Exception as e: messagebox.showerror("Outcome",str(e))
            top.destroy()
        ctk.CTkButton(top,text="Salvar",fg_color=t["success"],hover_color=t["border"],command=save).pack(pady=14)
    def delete_selected_jobs(self):
        sel=self.tree.selection()
        if not sel: messagebox.showinfo("Excluir Selecionadas","Selecione ao menos uma vaga na lista."); return
        job_ids=[int(s) for s in sel]
        if not messagebox.askyesno(
            "Excluir Selecionadas",
            f"Isso apaga {len(job_ids)} vaga(s) selecionada(s) do Histórico e do Dashboard.\n"
            "Essa ação não pode ser desfeita. Continuar?",
            icon="warning",
        ):
            return
        also_delete_files = messagebox.askyesno(
            "Excluir Selecionadas",
            "Também apagar os PDFs de currículo e cartas de apresentação gerados pra essas vagas?\n"
            "Se disser não, os arquivos ficam no disco (órfãos, sem vaga associada no histórico)."
        )
        try:
            import sqlite3
            con = sqlite3.connect(str(DB_PATH)); cur = con.cursor()
            placeholders = ",".join("?"*len(job_ids))
            removed = 0
            if also_delete_files:
                cur.execute(f"SELECT resume_pdf_path, cover_letter_path FROM jobs WHERE id IN ({placeholders})", job_ids)
                for resume_path, cover_path in cur.fetchall():
                    for p in (resume_path, cover_path):
                        if p:
                            try:
                                Path(p).unlink(missing_ok=True)
                                removed += 1
                            except Exception:
                                pass
            # diferente de clear_history() (apaga a tabela toda), aqui é uma exclusão parcial -
            # não mexe em sqlite_sequence, isso resetaria o autoincrement mesmo com vagas
            # restantes na tabela.
            cur.execute(f"DELETE FROM jobs WHERE id IN ({placeholders})", job_ids)
            con.commit(); con.close()
            self._refresh_hist(); self._refresh_dashboard()
            msg = f"{len(job_ids)} vaga(s) excluída(s)."
            if also_delete_files:
                msg += f"\n{removed} arquivo(s) apagado(s) de output/."
            messagebox.showinfo("Excluir Selecionadas", msg)
        except Exception as e:
            messagebox.showerror("Excluir Selecionadas", str(e))
    def clear_history(self):
        if not messagebox.askyesno(
            "Limpar Histórico",
            "Isso apaga TODAS as vagas do Histórico e do Dashboard (banco de dados).\n"
            "Essa ação não pode ser desfeita. Continuar?",
            icon="warning",
        ):
            return
        also_delete_files = messagebox.askyesno(
            "Limpar Histórico",
            "Também apagar os PDFs de currículo e cartas de apresentação gerados pra essas vagas (pasta output/)?\n"
            "Se disser não, os arquivos ficam no disco (órfãos, sem vaga associada no histórico)."
        )
        try:
            import sqlite3
            con = sqlite3.connect(str(DB_PATH)); cur = con.cursor()
            if also_delete_files:
                cur.execute("SELECT resume_pdf_path, cover_letter_path FROM jobs")
                removed = 0
                for resume_path, cover_path in cur.fetchall():
                    for p in (resume_path, cover_path):
                        if p:
                            try:
                                Path(p).unlink(missing_ok=True)
                                removed += 1
                            except Exception:
                                pass
            cur.execute("DELETE FROM jobs")
            cur.execute("DELETE FROM sqlite_sequence WHERE name='jobs'")
            con.commit(); con.close()
            self._refresh_hist(); self._refresh_dashboard()
            msg = "Histórico e Dashboard limpos."
            if also_delete_files:
                msg += f"\n{removed} arquivo(s) apagado(s) de output/."
            messagebox.showinfo("Limpar Histórico", msg)
        except Exception as e:
            messagebox.showerror("Limpar Histórico", str(e))

    # Perfil GitHub
