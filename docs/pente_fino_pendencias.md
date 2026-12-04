# Pente fino — pendências (dezembro/2026)

Origem: revisão automatizada do código (10 módulos x 3 lentes + 4 transversais). A verificação adversarial foi interrompida, então os itens abaixo são **candidatos não verificados** — confirme no código antes de corrigir.

**Já tratado (commits `b852692` e seguintes):** todos os achados graves verificados — `.exe` não importava `run_pipeline`; salário R$ x5; SMTP (PDF ausente, timeout, SSL, `quit`); documentos de reserva enviados sozinhos; sanitize (Unicode tag, fecho do bloco da vaga); e-mail com domínio estrito e envio automático desligado por padrão; Playwright só sob demanda e com janela aberta; migração do hash de vagas; login por SSO; estado `sending`; orçamento do ranking; perfil GitHub (token, projetos fixos, números inventados, placeholders, branch); backup/`.env`; README reescrito.

## Médios ainda abertos (78 candidatos)

### .github/workflows/build.yml
- (security) L9: contents: write concedido ao workflow inteiro, inclusive ao job que instala dependências não fixadas
- (robustness) L30: Dev em Python 3.14 mas CI e releases em 3.12: nenhuma versão de runtime do dev é testada
### build_exe.ps1
- (obsolete) L8: build_exe.ps1 gera um .exe quebrado: sem pathex=src, sem customtkinter/playwright e sem módulos ocultos
- (obsolete) L8: build_exe.ps1 gera um .exe quebrado e diverge do VampHunter.spec (que o README diz ser equivalente em garantias)
- (obsolete) L8: build_exe.ps1 é um segundo caminho de build desatualizado e incompleto em relação ao VampHunter.spec
- (obsolete) L8: build_exe.ps1 está obsoleto e gera um .exe quebrado (diverge do VampHunter.spec)
### requirements.txt
- (security) L1: Dependências sem pin/lock e pyinstaller misturado às dependências de runtime; releases não reproduzíveis
- (improvement) L12: Dependências sem pin/lock, pyinstaller misturado ao runtime e SDK Gemini descontinuado
### src/ats_optimizer.py
- (bug) L259: Falha da IA na geração de documentos vira carta genérica + currículo base e ainda dispara ENVIO AUTOMÁTICO
- (bug) L74: Benchmark de modelos envia o conteúdo real de skills_ia do usuário ao provedor e contamina o conjunto 'fixo'
### src/browser_auth.py
- (security) L160: Sessão (cookies) fora do Windows é gravada em texto puro com permissões padrão
- (bug) L151: success=True é definido antes de salvar; falha ao salvar a sessão ainda retorna True
- (security) L70: Sessão LinkedIn/Gupy e .env gravados em texto puro e sem chmod no binário Linux
### src/collector.py
- (security) L107: URLs raspadas (JSON/HTML de terceiros) são gravadas sem validar esquema/host e depois requisitadas ou abertas
- (bug) L154: Sessão LinkedIn expirada: notificação e relançamento do navegador repetidos a cada keyword
- (improvement) L149: Um Chromium visível por keyword, duas vezes (vagas e posts)
- (bug) L316: Remotive descarta a data de publicação, que o filtro de idade usa
- (improvement) L412: Extração de JobPosting duplicada em 3 lugares, com tratamento de HTML inconsistente
- (improvement) L583: Programathor é consultado por keyword mas não filtra por keyword
### src/config.py
- (security) L56: Segredos e sessões de login gravados com permissão padrão, sem chmod, no build Linux
### src/db.py
- (bug) L109: Limite diário de envios conta o dia em UTC, não no dia local do usuário
- (bug) L306: Reprocessamento de vagas 'failed' não exclui vagas cuja candidatura já foi disparada (risco de candidatura duplicada)
### src/factcheck.py
- (bug) L93: As isenções _ADMITS/_APPLYING por frase neutralizam o fact-check da carta
- (bug) L52: `lacunas` do modelo quase nunca viram termos de bloqueio (_claim_terms exige a frase literal)
### src/filters.py
- (bug) L38: detect_level usa palavras comuns do português ('principal', 'lead', 'staff') na descrição e rejeita vagas por nível errado
- (bug) L41: _match_level devolve só o primeiro nível da ordem fixa, então 'Pleno ou Sênior' é rejeitado para quem filtra sênior
- (bug) L172: Padrão ', XX' em location+título confunde palavras de 2 letras com siglas de estados dos EUA
- (bug) L79: detect_work_mode classifica vaga remota como 'presencial' se citar 'presencial' em qualquer lugar (inclusive ao negar)
- (bug) L172: is_foreign_job_location inclui o título e casa ', xx' e nomes de estado por substring, gerando falso 'vaga_no_exterior'
### src/gui_common.py
- (bug) L197: load_env_dict não trata aspas como o dotenv, então Config muda de valor após o primeiro Salvar
### src/gui_tabs/execucao.py
- (robustness) L195: "Parar" no modo dev mata o processo com terminate() (parada não cooperativa) contradizendo a mensagem e o modo .exe
### src/gui_tabs/historico.py
- (bug) L323: Excluir/Limpar Histórico são permitidos com o pipeline rodando e usam conexão crua sem fechar em caso de erro
### src/gui_tabs/ia.py
- (robustness) L386: Testar Conexão, Importar currículo e abas GitHub executam rede/IA na thread da GUI (janela congela)
- (improvement) L366: test_gemini duplica llm.check_connection, testa um caminho diferente do pipeline e trava a UI
- (bug) L123: Trocar o atalho/URL do provedor custom mantém modelo e cadeia de reserva do provedor anterior
- (bug) L332: 'Descobrir melhores modelos' pode rodar junto com a automação no .exe e trocar o provedor global em uso
### src/gui_tabs/perfil.py
- (bug) L40: Resumo profissional digitado e não salvo é perdido ao trocar o tema
- (bug) L84: Filtro anti-alho por substring bloqueia habilidades legítimas como 'Trabalho em equipe'
- (bug) L84: Filtro anti-alho rejeita skills legítimas por substring ("Trabalho em equipe")
- (obsolete) L153: import_cv_file calcula "tem IA" com lógica antiga (qualquer chave) e afirma "IA usada" sem saber se foi
### src/gui_tabs/perfil_github.py
- (security) L247: Push do perfil/repos publica telefone e e-mail reais no GitHub público sem aviso
- (robustness) L164: Toda a aba Perfil GitHub faz rede/IA/git na thread da UI (janela congela)
- (bug) L87: Seleção de repos (⭐) persistida sem o usuário: trocar o username empurra nomes de repos de outra conta
- (improvement) L242: README público é gerado por IA e enviado por push sem fact-check nem preview
### src/importer.py
- (bug) L51: _extract_section não para no cabeçalho da linha seguinte (seção vazia vaza para a próxima)
- (bug) L42: Cabeçalhos de seção casados por substring em qualquer posição do texto
- (bug) L331: str.title() corrompe siglas e nomes de empresas/cargos no currículo importado
- (bug) L14: DOCX ignora tabelas e .doc binário é tratado como DOCX
- (bug) L553: Importação aceita .doc/.md mas python-docx não lê .doc binário; seletor da GUI nem oferece esses formatos; tabelas do DOCX são ignoradas
- (bug) L560: Falha da IA no importador é silenciosa (só print) e a mesclagem descarta/ignora campos da IA
### src/llm.py
- (robustness) L165: Gemini (provedor padrão) não tem retry/backoff em 429, apesar do módulo prometer
- (obsolete) L166: Provedor padrão (Gemini) usa o SDK google-generativeai descontinuado e não passa pelo retry/diagnóstico comum
- (improvement) L120: Adicionar um provedor de IA exige editar pelo menos 6 arquivos, com tabelas paralelas que já divergem
- (bug) L234: Provedor selecionado sem chave cai no Ollama local em vez de falhar com mensagem clara
### src/main.py
- (bug) L97: Relevância por peso é aplicada ANTES de enriquecer a descrição, então card curto reprova vaga boa
- (bug) L152: bump_job_attempts consome tentativas de TODAS as vagas pendentes antes de processá-las; parar a execução as queima
- (bug) L235: Relatório da sessão omite as vagas reprocessadas (retry), que são justamente as que podem ter sido enviadas nesta rodada
- (robustness) L67: search_config.json ilegível vira {} em silêncio e desliga filtros e trava de segurança
- (bug) L235: Relatório da sessão omite vagas reprocessadas e vagas que falharam
- (bug) L219: Sem estado 'enviando' gravado antes do envio: kill/fechar o app no meio do envio causa reenvio ou envio não contado
- (bug) L135: Dry-run grava e 'queima' as vagas (seen_jobs): nunca mais são aplicadas automaticamente nem aprováveis
- (bug) L148: Reprocessamento de pending/failed ignora filtros atuais e queima tentativas antes de processar
### src/modelrank.py
- (bug) L143: _CustomOverride troca Config global e módulo llm sem isolar do pipeline/GUI; thread abandonada por _guarded continua chamando a IA
- (security) L138: _CustomOverride troca o Config global; um pipeline rodando em paralelo envia vaga+currículo reais ao provedor em teste
- (bug) L144: _CustomOverride troca Config global enquanto o app pode estar usando a IA
- (bug) L138: Ranking de modelos sobrescreve Config global (provedor/chave/modelo) enquanto a automação ou o Salvar rodam
- (bug) L143: Descobrir melhores modelos troca Config.* globais enquanto o pipeline in-process (.exe) usa o mesmo Config
### src/profile_generator.py
- (security) L128: Push direto publica telefone/e-mail do currículo e e-mail pessoal como autor de commit, sem pré-visualização
- (security) L437: Saída da IA vai sem validação para README público e é publicada automaticamente (inclusive install_cmd/usage_cmd em bloco bash)
- (bug) L503: Push do workflow exige scope 'workflow' e push vai fixo para main
- (bug) L231: Falha ou rate limit da API do GitHub vira estatística inventada no README publicado
- (bug) L437: README de repo: install_cmd/usage_cmd/features/stack gerados pela IA entram sem validação de tipo e podem ser inventados, e são publicados direto
### src/sender.py
- (security) L22: Destinatário e assunto vêm de dados raspados sem validação
### tests/benchmark_modelos.py
- (bug) L96: Benchmark atribui ao modelo testado as respostas dos modelos de reserva (CUSTOM_LLM_MODELS não é zerado) e documenta a nota antiga
### tests/test_regressions.py
- (test-gap) L388: Testes de GUI passam em vazio no CI (sem display) e sem isolamento do banco/prefs reais fora do CI
- (test-gap) L388: Testes de GUI da suíte de regressão passam vazios no CI (sem display)
### tests/validar_projeto.py
- (security) L99: validar_projeto usa currículo, .env e LLM reais: envia dados pessoais a serviço externo e imprime dados do usuário, contradizendo README/CLAUDE.md
- (test-gap) L62: validar_projeto.py quase não valida nada, mas CLAUDE.md/README o tratam como a suíte oficial
