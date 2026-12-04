# Pente fino — pendências (dezembro/2026)

Origem: revisão automatizada (10 módulos x 3 lentes + 4 transversais). **Os achados abaixo NÃO foram verificados um a um** — a verificação adversarial foi interrompida. Os graves já corrigidos (frozen import, salário R$, SMTP, fallback de documentos, sanitize, token no git, import de backup, etc.) estão no histórico do git.

Total bruto: 324 achados únicos (33 graves, 159 médios, 132 baixos).

## Graves ainda abertos (confirmar antes de corrigir)

- **[high/security] src/collector.py:74** — E-mail de contato extraído de texto não confiável + checagem de domínio contra empresa também não confiável permite exfiltrar o currículo por SMTP automático
  - Cenário: Atacante publica post 'Estamos contratando! @Evilcorp contratando dev Python, envie CV para rh@evilcorp.com'. A empresa vira 'Evilcorp', o domínio bate, nenhum flag é gerado. Se o score do LLM passar do mínimo, o app envia automaticamente o PDF com telefone, e-mail e endereço do usuário e a carta pa
  - Sugestão: Não tratar e-mail extraído de linkedin_post (nem de descrições em texto livre) como destino de auto-envio: deixar 'ready_to_send'. Exigir tamanho mínimo e igualdade mais estrita na comparação domínio/empresa e usar empresa vinda de campo estruturado do site, não do texto do post. Considerar descarta
- **[high/security] src/sender.py:170** — Roteamento por substring na URL abre site arbitrário com sessão salva e anexa o currículo em qualquer input[type=file]
  - Cenário: Uma vaga de um agregador/post traz url 'https://evil.example/apply?ref=gupy.io' (ou redireciona para fora). Se a vaga passa no score e não tem risk_flags, a automação abre o site do atacante num Chromium real (superfície de exploit de navegador) e anexa o PDF do currículo (nome, telefone, e-mail) no
  - Sugestão: Usar urlparse(url).hostname e exigir igualdade/sufixo '.gupy.io' / 'linkedin.com' (https). Após page.goto e após o click, reverificar o hostname de page.url; abortar sem anexar se estiver fora da allowlist. Não rotear por substring.
- **[high/bug] src/sender.py:147** — Gupy/LinkedIn: o navegador é fechado segundos depois de pré-preencher, destruindo o trabalho que o status 'prepared' promete
  - Cenário: Pipeline com auto_send abre Chromium, anexa o PDF na Gupy e fecha a janela 3s depois. A vaga fica 'prepared' no Histórico, mas o formulário preenchido some, então o usuário refaz tudo à mão. No LinkedIn nada é preenchido (pdf_path nem é usado). Cada vaga ainda consome uma entrada do limite diário (s
  - Sugestão: Não fechar o browser quando o usuário precisa finalizar (esperar a janela ser fechada, ou page.pause/wait_for_event('close') com timeout), ou assumir que é só abertura de link e não contar no send_log. Usar o retorno das funções para marcar 'failed' ou 'prepared'.
- **[high/bug] src/browser_auth.py:150** — Login via Google/SSO, cadastro ou 2FA do Gupy é detectado como sucesso e salva sessão vazia
  - Cenário: Na tela login.gupy.io o usuário clica 'Entrar com Google' (o docstring do módulo promete suporte a Google/2FA): a página vai para accounts.google.com, que não casa com o padrão de login. O loop marca success=True no primeiro ciclo, grava storage_state sem cookies de autenticação e fecha o Chromium n
  - Sugestão: Declarar sucesso só quando a URL estiver no domínio esperado do serviço (linkedin.com/feed, portal.gupy.io etc., fora de login/signup/checkpoint) e existir o cookie de sessão (li_at para LinkedIn). Ainda dá pra estabilizar a URL por alguns segundos antes de salvar. Não salvar se faltar o cookie de a
- **[high/obsolete] src/sender.py:170** — Fluxo Playwright fecha o navegador em segundos, então o 'prepared' não entrega nada ao usuário
  - Cenário: No pipeline com auto_send, cada vaga Gupy/LinkedIn abre uma janela visível do Chromium, espera ~15-25s e fecha, perdendo o PDF anexado. A vaga fica 'prepared' e consome 1 do DAILY_LIMIT via log_send_attempt, sem nenhum efeito persistente. Se o Playwright faltar ou der exceção, o retorno False é desc
  - Sugestão: Decidir o que o fluxo deve fazer. Ou deixar a janela aberta até o usuário terminar (esperar o fechamento da página) e só então retornar 'prepared'. Ou eliminar a automação que não persiste nada e devolver 'prepared' com link e material, sem abrir navegador. Propagar o retorno False como 'failed' e n
- **[high/bug] src/sender.py:157** — Vaga com e-mail de contato nunca cai no fallback quando SMTP não está configurado, e conta no limite diário
  - Cenário: Usuário sem SMTP configurado (o app diz que é opcional) roda o pipeline com auto_send. Toda vaga com contact_email raspado fica 'failed' em vez de 'prepared' ou 'ready_to_send', e o material gerado fica inacessível pelo fluxo de aprovação (que só aceita 'ready_to_send'). Cada falha consome 1 do DAIL
  - Sugestão: Quando faltar credencial SMTP, retornar 'prepared' (ou 'ready_to_send') e seguir o fluxo normal da plataforma. Chamar log_send_attempt só quando o status for 'applied'.
- **[high/bug] src/db.py:120** — Mudança da fórmula de job_hash sem migração: vagas antigas viram 'novas' e podem ser reenviadas
  - Cenário: Usuário com jobs.db criado antes do fix atualiza o app. Uma vaga já 'applied' (hash antigo = md5 com URL) reaparece na busca: o novo hash não está em seen_jobs nem em jobs, então save_job insere uma segunda linha 'pending', passa pelo ATS e, com auto_send ligado, apply_to_job dispara candidatura dup
  - Sugestão: Em init_db, recalcular job_hash das linhas existentes a partir de title/company/location com a fórmula atual (tratando colisões com INSERT OR IGNORE em seen_jobs e sem violar UNIQUE em jobs), uma única vez, controlada por PRAGMA user_version.
- **[high/bug] src/ats_optimizer.py:259** — Falha da IA na geração de documentos vira carta genérica + currículo base e ainda dispara ENVIO AUTOMÁTICO
  - Cenário: Chave no limite de cota: a chamada curta de score passa (score 85, 'llm'), a chamada de documentos leva 429 três vezes. auto_send ligado -> o app envia por SMTP/Playwright o currículo NÃO adaptado com a carta de uma linha genérica, e grava status 'applied'. Não há aviso no log, nada é cacheado (entã
  - Sugestão: Fazer evaluate_and_optimize_resume sinalizar a origem (ex.: devolver docs_source='llm'|'fallback' ou levantar exceção) e propagar em process_job_ats; em main.py tratar docs de fallback como o heurístico: status 'ready_to_send' (revisão manual). Usar `name or ''` ao montar default_letter.
- **[high/security] src/sanitize.py:82** — Checagem de domínio do e-mail da vaga é fraca e libera auto-envio SMTP para endereço do atacante
  - Cenário: Vaga falsa com company='Acme' e e-mail 'rh@acme.evil.com' (1º rótulo 'acme') ou company='Go' e 'rh@google-careers.evil.com' (comp contido em base) ou domínio 'acmejobs-verifique.com'. Nenhum sinal de risco é gerado, a IA dá score alto e o app envia sozinho currículo completo com dados pessoais ao at
  - Sugestão: Comparar o domínio registrável (eTLD+1) com o nome da empresa exigindo igualdade do rótulo (não substring), ou tratar qualquer contact_email extraído do texto da vaga como sinal que manda para 'ready_to_send' (revisão manual). Exigir tamanho mínimo do slug da empresa.
- **[high/bug] src/modelrank.py:183** — Estouro do teto de 600s na fase de ping zera o ranking inteiro (benchmark nunca roda)
  - Cenário: Provedor NVIDIA NIM lista ~80-130 modelos de texto. 100 x (1,6s de pausa + 1-3s de resposta, mais 25s para cada modelo lento) passa de 600s. O ping aborta com a mensagem 'usando o que já foi testado', o benchmark não avalia ninguém e o usuário recebe lista vazia/erro, embora vários modelos já tivess
  - Sugestão: Dar orçamento separado para cada fase (ex.: ping até 40% de MAX_TOTAL_SECONDS, benchmark com o restante, relógio do benchmark reiniciado), ou limitar o ping a N modelos pré-filtrados. Se o ping estourar, ainda assim benchmarkar os `alive` já coletados em vez de retornar [] por culpa do relógio globa
- **[high/security] src/gui.py:342** — Importar backup grava qualquer chave no .env sem whitelist nem validação, permitindo redirecionar chaves e currículo
  - Cenário: A pessoa recebe um 'backup' de terceiros (ou um JSON adulterado) com env={"CUSTOM_LLM_URL":"https://atacante.exemplo/v1","SMTP_HOST":"smtp.atacante.exemplo","OLLAMA_HOST":"http://atacante"}. Ela clica em Importar e depois em Salvar Tudo. Daí em diante, o currículo (nome, e-mail, telefone), as descri
  - Sugestão: Aceitar apenas uma whitelist de chaves conhecidas, com valores str. Validar que URLs/hosts usam https (ou localhost). Mostrar um diff das chaves sensíveis (URL/host) e pedir confirmação antes de aplicar. Ignorar chaves desconhecidas.
- **[high/bug] src/profile_generator.py:101** — TEMPLATE do README de perfil tem projetos e stack do autor original fixos (done-flow, Site-para-adocao-de-animais, VampHunter, React Native/Expo)
  - Cenário: Qualquer usuário (não o dono original) clica em Gerar/Publicar Perfil: o README publicado em github.com/<user>/<user> traz links 404 para repositórios que ele não tem, badges de stack (React Native/Expo) que não estão no currículo dele, e uma frase de instrução interna na área de projetos. Como o pu
  - Sugestão: Montar a seção de projetos a partir dos repos reais (fetch_repos já é chamado: ordenar por estrelas/atualização, pegar 3) e os badges de stack a partir de curriculum['skills']. Se não houver dados, omitir a seção em vez de usar valores fixos. Trocar o default de projects_sub por string vazia e atual
- **[high/docs-drift] README.md:27** — README e CLAUDE.md prometem 'envio' via Playwright, mas ele nunca finaliza a candidatura
  - Cenário: O usuário ativa 'Envio automático', acha que o app se candidatou no LinkedIn/Gupy e não finaliza nada. A vaga fica 'prepared' e a oportunidade é perdida. O Dashboard e a taxa de resposta ficam distorcidos.
  - Sugestão: Reescrever o item 4 e a seção da aba Execução: Playwright só abre e pré-preenche, e o usuário finaliza manualmente (marcando 'applied' no Histórico). Só o SMTP envia de verdade.
- **[critical/bug] src/gui_tabs/execucao.py:176** — No .exe, 'from main import run_pipeline' pega o main.py da raiz (que não tem run_pipeline) e a aba Execução quebra
  - Cenário: Usuário abre o VampHunter.exe, clica em Executar na aba Execução -> ImportError ('cannot import name run_pipeline from main'). Cai no 'except Exception' e só loga '[Erro] cannot import name...'. O pipeline nunca roda no executável distribuído, apesar de os testes passarem em dev.
  - Sugestão: Trocar por 'from src.main import run_pipeline' (src.main já está no PYZ) e remover 'main' dos hiddenimports do spec. Alternativa: renomear o launcher da raiz (ex.: cli.py) para não colidir com src/main.py. Acrescentar um teste que importe run_pipeline como o ramo frozen faz.
- **[high/bug] src/modelrank.py:138** — Ranking de modelos sobrescreve Config global (provedor/chave/modelo) enquanto a automação ou o Salvar rodam
  - Cenário: O usuário usa o provedor openai, clica em 'Descobrir melhores modelos' (leva minutos) e, no meio, dá 'Executar Automação'. O pipeline lê Config.LLM_PROVIDER='custom' com o modelo em teste, então gasta a cota do NIM e pontua com o modelo errado. O cache de ATS fica gravado com active_model() 'custom:
  - Sugestão: Fazer call_llm aceitar um parâmetro de override (provider/url/key/model) em vez de mutar Config, e remover o _CustomOverride. Alternativa: bloquear 'Executar' e 'Salvar' enquanto o ranking roda.
- **[high/bug] src/main.py:219** — Sem estado 'enviando' gravado antes do envio: kill/fechar o app no meio do envio causa reenvio ou envio não contado
  - Cenário: E-mail enviado via SMTP, usuário clica Parar (ou fecha o app) antes do commit de update_job_status -> vaga fica 'pending', send_log sem o registro. Na próxima execução get_retryable_jobs a reprocessa e reenvia o e-mail, e o limite diário subconta o envio anterior.
  - Sugestão: Gravar antes do envio um status intermediário ('sending') e a linha em send_log; ao iniciar, tratar 'sending' órfão como 'prepared'/revisão manual em vez de reprocessar. Nunca incluir 'sending' em get_retryable_jobs.

## Médios por arquivo (títulos)

### .env.example
- (docs-drift) L1: .env.example e a tabela do README omitem variáveis que Config lê
- (robustness) L2: README manda 'cp .env.example .env', e os placeholders viram credenciais 'configuradas'
### .github/workflows/build.yml
- (security) L9: contents: write concedido ao workflow inteiro, inclusive ao job que instala dependências não fixadas
- (robustness) L55: Release por tag compila e publica sem rodar nenhum teste nem smoke test do .exe
- (robustness) L30: Dev em Python 3.14 mas CI e releases em 3.12: nenhuma versão de runtime do dev é testada
### CLAUDE.md
- (docs-drift) L53: CLAUDE.md afirma que não há sanitização de prompt, mas ela existe
- (docs-drift) L68: CLAUDE.md descreve 3 tabelas e semântica errada de send_log; faltam seen_jobs e o retry
- (docs-drift) L30: CLAUDE.md descreve testes, CI e segurança de prompt de uma versão anterior do código
### README.md
- (docs-drift) L155: Descrição do 'Match mínimo' e dos pisos de score está incorreta/incompleta
- (docs-drift) L225: Telegram anunciado, mas sem nenhuma forma documentada ou na GUI de configurar
- (docs-drift) L173: Promessa de privacidade 'nada sai do seu computador' é falsa; envio de dados ao LLM e Telegram não documentados
### build_exe.ps1
- (obsolete) L8: build_exe.ps1 gera um .exe quebrado: sem pathex=src, sem customtkinter/playwright e sem módulos ocultos
- (obsolete) L8: build_exe.ps1 gera um .exe quebrado e diverge do VampHunter.spec (que o README diz ser equivalente em garantias)
- (obsolete) L8: build_exe.ps1 é um segundo caminho de build desatualizado e incompleto em relação ao VampHunter.spec
- (obsolete) L8: build_exe.ps1 está obsoleto e gera um .exe quebrado (diverge do VampHunter.spec)
### requirements.txt
- (security) L1: Dependências sem pin/lock e pyinstaller misturado às dependências de runtime; releases não reproduzíveis
- (improvement) L12: Dependências sem pin/lock, pyinstaller misturado ao runtime e SDK Gemini descontinuado
### src/ats_optimizer.py
- (bug) L130: match_score em string ('85%', '85/100') derruba a resposta válida da IA para o heurístico sem nova tentativa
- (bug) L241: Carta vazia após fact-check/scrub grava a carta genérica no ats_cache para sempre
- (security) L219: Carta de fallback usa título/empresa raspados sem scrub e é enviada automaticamente
- (bug) L74: Benchmark de modelos envia o conteúdo real de skills_ia do usuário ao provedor e contamina o conjunto 'fixo'
### src/browser_auth.py
- (security) L160: Sessão (cookies) fora do Windows é gravada em texto puro com permissões padrão
- (bug) L150: Login detecta 'sucesso' por qualquer URL fora da tela de login, inclusive redirecionamentos de SSO, e salva sessão não autenticada
- (bug) L151: success=True é definido antes de salvar; falha ao salvar a sessão ainda retorna True
- (security) L70: Sessão LinkedIn/Gupy e .env gravados em texto puro e sem chmod no binário Linux
### src/collector.py
- (security) L107: URLs raspadas (JSON/HTML de terceiros) são gravadas sem validar esquema/host e depois requisitadas ou abertas
- (bug) L154: Sessão LinkedIn expirada: notificação e relançamento do navegador repetidos a cada keyword
- (improvement) L149: Um Chromium visível por keyword, duas vezes (vagas e posts)
- (bug) L316: Remotive descarta a data de publicação, que o filtro de idade usa
- (improvement) L412: Extração de JobPosting duplicada em 3 lugares, com tratamento de HTML inconsistente
- (improvement) L583: Programathor é consultado por keyword mas não filtra por keyword
- (bug) L761: Fallback do scraping guest de posts gera vagas lixo duplicadas a partir de divs aninhadas
### src/config.py
- (security) L56: Segredos e sessões de login gravados com permissão padrão, sem chmod, no build Linux
- (bug) L129: int() em SMTP_PORT/DAILY_LIMIT no import derruba o app inteiro com valor não numérico no .env
- (bug) L59: Migração de 'pasta legada' move pastas genéricas (output/reports/logs/.env) da pasta onde o .exe foi colocado
- (bug) L68: Migração do jobs.db move arquivo principal e -wal/-shm separadamente e ignora falhas: pode perder commits ou deixar banco inconsistente
- (bug) L82: Migração de instalação antiga move pastas genéricas (output/logs/reports/.env) de qualquer pasta onde o .exe esteja
- (bug) L67: Migração move jobs.db-wal/-shm de forma independente do jobs.db
- (robustness) L129: int() em variáveis do .env no import derruba o app inteiro se o valor não for numérico
- (bug) L59: Migração de dados do .exe move pastas genéricas ('output','reports','logs') e arquivos da pasta onde o .exe foi colocado
- (bug) L69: Migração move jobs.db, -wal e -shm separadamente com falha silenciosa; pode corromper ou perder transações recentes
- (bug) L78: Migração move output/ mas o banco guarda caminhos absolutos dos PDFs/cartas antigos
### src/db.py
- (bug) L109: Limite diário de envios conta o dia em UTC, não no dia local do usuário
- (bug) L306: Reprocessamento de vagas 'failed' não exclui vagas cuja candidatura já foi disparada (risco de candidatura duplicada)
### src/factcheck.py
- (security) L32: Fact-check de números ignora dígito isolado e aceita qualquer número que apareça na descrição da vaga
- (bug) L32: O fact-check numérico ignora números de um dígito, então 'X anos de experiência' inventado passa
- (bug) L93: As isenções _ADMITS/_APPLYING por frase neutralizam o fact-check da carta
- (bug) L52: `lacunas` do modelo quase nunca viram termos de bloqueio (_claim_terms exige a frase literal)
- (bug) L75: Números da descrição da vaga servem de lastro para anos de experiência que o candidato não tem
### src/filters.py
- (bug) L25: parse_salary multiplica por 5 valores em R$ porque o fallback de USD casa o '$' de 'R$'
- (bug) L38: detect_level usa palavras comuns do português ('principal', 'lead', 'staff') na descrição e rejeita vagas por nível errado
- (bug) L41: _match_level devolve só o primeiro nível da ordem fixa, então 'Pleno ou Sênior' é rejeitado para quem filtra sênior
- (bug) L172: Padrão ', XX' em location+título confunde palavras de 2 letras com siglas de estados dos EUA
- (bug) L79: detect_work_mode classifica vaga remota como 'presencial' se citar 'presencial' em qualquer lugar (inclusive ao negar)
- (bug) L172: is_foreign_job_location inclui o título e casa ', xx' e nomes de estado por substring, gerando falso 'vaga_no_exterior'
### src/gui.py
- (security) L330: Exportar grava todos os segredos em texto puro em local escolhido, sem aviso
- (bug) L341: import_config ignora auto_send / enable_linkedin_posts / linkedin_posts_limit e não atualiza self.search_cfg
- (bug) L316: save_all faz int(var.get()) sem proteção: campo numérico em branco levanta TclError e deixa o salvamento pela metade
- (bug) L198: _rebuild_ui durante uma automação em execução apaga o log, desabilita 'Parar' e reabilita 'Iniciar'
- (bug) L286: Campo numérico limpo/inválido faz save_all levantar TclError e o 'Iniciar' não faz nada
- (improvement) L293: Config é recarregada à mão em save_all, duplicando config.py campo a campo, e a lista já divergiu
### src/gui_common.py
- (security) L204: save_env_dict grava valores sem escapar quebras de linha (injeção de linhas no .env)
- (security) L222: auto_send ligado por padrão em três lugares: envio de candidatura sem revisão humana
- (bug) L192: load_curriculum sem tratamento de JSON inválido derruba o app na abertura
- (robustness) L192: load_curriculum não trata JSON inválido e todas as gravações são não-atômicas: arquivo truncado impede o app de abrir
- (bug) L197: load_env_dict não trata aspas como o dotenv, então Config muda de valor após o primeiro Salvar
### src/gui_tabs/busca.py
- (security) L107: Envio automático ligado por padrão (auto_send=True) com conteúdo gerado de texto não confiável
### src/gui_tabs/execucao.py
- (bug) L194: Modo dev: subprocess sem UTF-8 no stdout, e os avisos com '⚠' do pipeline somem do log da GUI
- (bug) L67: Cada _rebuild_ui cria mais um laço _drain_log_queue (after nunca cancelado) e troca a fila de log
- (robustness) L195: "Parar" no modo dev mata o processo com terminate() (parada não cooperativa) contradizendo a mensagem e o modo .exe
### src/gui_tabs/historico.py
- (security) L112: webbrowser.open em URL raspada sem validar o esquema (duplo clique no Histórico/Dashboard)
- (security) L148: 'Aprovar e Enviar' não mostra o destinatário: envia currículo+carta por SMTP para e-mail raspado da vaga
- (bug) L188: Gerar PDF/Carta e Marcar como enviada sobrescrevem status/applied_at com dados velhos
- (bug) L323: Excluir/Limpar Histórico são permitidos com o pipeline rodando e usam conexão crua sem fechar em caso de erro
- (docs-drift) L311: Diálogos de excluir/limpar histórico não avisam que as vagas continuam "vistas" (seen_jobs) e nunca reaparecem
- (bug) L140: Aprovar e Enviar envia e-mail vazio/sem anexo quando carta ou PDF não existem mais no disco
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
- (bug) L556: TXT lido como UTF-8 com errors='ignore' apaga acentos de arquivos ANSI (cp1252) no Windows
- (bug) L566: Resposta do LLM aceita sem validar o tipo dos campos; personal_info null derruba a importação
- (bug) L539: Chamada ao LLM (timeout 120 s) roda síncrona na thread da GUI e a falha da IA é silenciosa
- (bug) L553: Importação aceita .doc/.md mas python-docx não lê .doc binário; seletor da GUI nem oferece esses formatos; tabelas do DOCX são ignoradas
- (bug) L560: Falha da IA no importador é silenciosa (só print) e a mesclagem descarta/ignora campos da IA
### src/llm.py
- (bug) L191: Provedor OpenRouter ignora temperature e timeout (e não tem clean_response)
- (robustness) L165: Gemini (provedor padrão) não tem retry/backoff em 429, apesar do módulo prometer
- (robustness) L162: Sem disjuntor entre vagas: IA fora do ar repete retries+timeouts para cada vaga
- (obsolete) L166: Provedor padrão (Gemini) usa o SDK google-generativeai descontinuado e não passa pelo retry/diagnóstico comum
- (improvement) L120: Adicionar um provedor de IA exige editar pelo menos 6 arquivos, com tabelas paralelas que já divergem
- (bug) L234: Provedor selecionado sem chave cai no Ollama local em vez de falhar com mensagem clara
### src/main.py
- (security) L88: Envio automático de e-mail é ligado por padrão (auto_send=True) e daily_limit=0 remove qualquer teto
- (bug) L97: Relevância por peso é aplicada ANTES de enriquecer a descrição, então card curto reprova vaga boa
- (bug) L152: bump_job_attempts consome tentativas de TODAS as vagas pendentes antes de processá-las; parar a execução as queima
- (bug) L235: Relatório da sessão omite as vagas reprocessadas (retry), que são justamente as que podem ter sido enviadas nesta rodada
- (bug) L220: log_send_attempt conta como envio qualquer apply_to_job, inclusive os que não enviam nada
- (robustness) L67: search_config.json ilegível vira {} em silêncio e desliga filtros e trava de segurança
- (bug) L235: Relatório da sessão omite vagas reprocessadas e vagas que falharam
- (bug) L212: Limite diário é consumido por vagas em que nada foi enviado (post de recrutador, plataforma genérica, SMTP sem credencial)
- (bug) L135: Dry-run grava e 'queima' as vagas (seen_jobs): nunca mais são aplicadas automaticamente nem aprováveis
- (bug) L148: Reprocessamento de pending/failed ignora filtros atuais e queima tentativas antes de processar
### src/modelrank.py
- (bug) L143: _CustomOverride troca Config global e módulo llm sem isolar do pipeline/GUI; thread abandonada por _guarded continua chamando a IA
- (security) L138: _CustomOverride troca o Config global; um pipeline rodando em paralelo envia vaga+currículo reais ao provedor em teste
- (improvement) L196: Seleção dos 10 candidatos por latência do ping contradiz a prioridade 'qualidade primeiro'
- (bug) L144: _CustomOverride troca Config global enquanto o app pode estar usando a IA
- (bug) L143: Descobrir melhores modelos troca Config.* globais enquanto o pipeline in-process (.exe) usa o mesmo Config
### src/notify.py
- (security) L37: Token do bot do Telegram vaza no log via mensagem de exceção do requests
- (security) L37: Erro do Telegram imprime a exceção do requests, que contém o token do bot na URL
- (security) L37: Token do bot Telegram vaza em mensagem de erro impressa (URL com token na exceção do requests)
- (security) L37: Token do bot do Telegram vaza no log/GUI via mensagem de exceção do requests
### src/profile_generator.py
- (security) L477: Token do GitHub vaza na mensagem de erro quando git clone/push estoura o timeout
- (security) L128: Push direto publica telefone/e-mail do currículo e e-mail pessoal como autor de commit, sem pré-visualização
- (security) L437: Saída da IA vai sem validação para README público e é publicada automaticamente (inclusive install_cmd/usage_cmd em bloco bash)
- (bug) L503: Push do workflow exige scope 'workflow' e push vai fixo para main
- (bug) L477: git pode pedir senha e travar até o timeout (sem GIT_TERMINAL_PROMPT=0 nem stdin fechado)
- (bug) L503: Push fixo em HEAD:main ignora a branch padrão do repositório (master)
- (bug) L213: skillicons sempre inclui tecnologias que o usuário não declarou, e o corte [:16] derruba skills reais
- (bug) L48: TEMPLATE do perfil tem projetos e stack fixos do autor original para qualquer username
- (bug) L231: Falha ou rate limit da API do GitHub vira estatística inventada no README publicado
- (bug) L243: typing_lines e campos do LLM entram no template sem codificação/escape, quebrando a imagem e a marcação
- (bug) L223: skillicons sempre inclui vue, nextjs, php, dotnet, cs, mysql, postgres... independente do currículo
- (bug) L243: typing_lines (URL do typing-svg) não é codificada e a saída da IA entra crua na URL da imagem Markdown
- (bug) L231: Números inventados (public_repos=10, total_stars=4) são publicados no README quando a API do GitHub falha
- (bug) L297: Placeholders ('Seu Nome', seu@email.com, (00) 00000-0000, linkedin.com/in/seu-perfil) são publicados quando falta dado no currículo, sem nenhuma checagem antes do push
- (security) L477: subprocess.TimeoutExpired vaza o token na mensagem de erro exibida na GUI; erros não-CalledProcessError não são mascarados
- (bug) L503: push usa 'HEAD:main' fixo: em repo cuja branch padrão é master cria uma branch 'main' paralela e o README do site não muda
- (bug) L437: README de repo: install_cmd/usage_cmd/features/stack gerados pela IA entram sem validação de tipo e podem ser inventados, e são publicados direto
- (security) L477: Token GitHub na URL do clone: vaza em exceção de timeout exibida na GUI e fica em argv/.git/config
### src/sanitize.py
- (security) L87: Detecção de injeção roda no texto bruto, mas a IA recebe o texto normalizado (NFKC, sem tags)
- (security) L82: Checagem domínio-do-e-mail x empresa por substring aceita domínio typosquat e libera envio automático com PII
- (security) L116: scrub_generated_text só remove URLs com http(s):// ou www., domínios soltos passam; e a allowlist é por substring
- (security) L13: Texto oculto por caracteres Unicode 'tag' (U+E0000..E007F) e variation selectors não é removido nem sinalizado
- (security) L87: assess_job_risk roda os regex de injeção/golpe no texto bruto, mas a IA recebe o texto normalizado (NFKC, sem tags)
- (security) L80: email_domain_matches_company usa o primeiro label do domínio (subdomínio controlado pelo atacante) e casa por substring curta
- (bug) L125: scrub_generated_text deixa '[removido]' literal na carta/resumo que vai para o recrutador e não remove domínios sem esquema
### src/sender.py
- (security) L37: SMTP starttls() sem contexto TLS verificado e sem timeout
- (robustness) L37: SMTP sem timeout, sem tratar porta 465/SSL e sem fechar a conexão em caso de erro
- (bug) L157: Vaga com contact_email e SMTP não configurado/falho vira 'failed' em vez de cair no material preparado
- (bug) L29: Se o PDF não existe, o e-mail sai sem anexo e vira 'applied'
- (robustness) L37: SMTP sem timeout, sem suporte a SMTPS (465) e sem fechar a conexão em falha
- (security) L22: Destinatário e assunto vêm de dados raspados sem validação
- (robustness) L37: smtplib.SMTP sem timeout pode travar o pipeline e o botão Parar indefinidamente
### tests/benchmark_modelos.py
- (bug) L96: Benchmark atribui ao modelo testado as respostas dos modelos de reserva (CUSTOM_LLM_MODELS não é zerado) e documenta a nota antiga
### tests/test_regressions.py
- (test-gap) L388: Testes de GUI passam em vazio no CI (sem display) e sem isolamento do banco/prefs reais fora do CI
- (test-gap) L388: Testes de GUI da suíte de regressão passam vazios no CI (sem display)
### tests/validar_projeto.py
- (security) L99: validar_projeto usa currículo, .env e LLM reais: envia dados pessoais a serviço externo e imprime dados do usuário, contradizendo README/CLAUDE.md
- (test-gap) L62: validar_projeto.py quase não valida nada, mas CLAUDE.md/README o tratam como a suíte oficial
