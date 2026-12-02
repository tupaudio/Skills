# Protocolo de Medição: Piloto Exploratório de Especificidade (v0.6)

Status: ENTRADAS CONGELADAS APÓS SHA-256 (ver congelamento_piloto_v06.txt). Execução ainda não iniciada.

A1. Tipo: piloto exploratório. Sem PASS/FAIL, sem limiar de decisão, sem gate. Resultados descritivos com intervalo de confiança.

A2. Desfecho principal: especificidade = controles sem nenhum CONFIRMADO ÷ total de controles. IC de Wilson 95% (z = 1,96). Sem recall nem precisão com gate.

A3. Defeitos (D01 a D30): fora da métrica e fora deste congelamento.

A4. Atores (declarados pelo pesquisador; não verificados pelo Antigravity):
- Executor da skill nos controles: GPT-OSS 120B (família OpenAI), via UI, fora do Antigravity.
- Avaliador 1: Claude Sonnet 5.5 (identificador claude-sonnet-5-5; família Anthropic).
- Avaliador 2: Gemini 4 neon (família Google), via Antigravity.
- Famílias distintas entre si. Desempate: pesquisador, em modo cego. Decisão final humana.
- Limitação declarada: o avaliador 2 também executou a busca e a seleção dos controles (A8). A adjudicação pode ser influenciada por esse conhecimento da amostra.

A5. Isolamento: cada avaliador é instância separada e recebe apenas o trecho localizado, o achado e a rubrica cega. Não recebe o modelo executor, o braço, o documento completo nem a saída do outro avaliador.

A6. Adjudicação: todo CONFIRMADO emitido em controle é classificado pelos dois avaliadores como (i) erro real não listado, que sai do denominador e é reportado à parte com DOI, ou (ii) falso positivo, que entra no numerador. Concordância descritiva: κ de Cohen, matriz 2×2 e AC1 de Gwet. Sem limiar.

A7. Controles (20), listados em manifesto_piloto_v05.csv: CTL01, CTL02, CTL08 a CTL12, CTL15 a CTL27. Critérios: publicado até 31/12/2024; sem errata, correção ou retratação (Crossref sem updated-by de correção e sem aviso de correção no texto); JATS acessível; body com seção de métodos e seção de resultados. Reserva: C31 (10.3390/ma17133138), fora da amostra. Excluídos em excluidos_v05.csv: CTL03, CTL04, CTL06 (periodico_excedido); CTL05, CTL07, CTL13, CTL14 (texto_incompleto).

A8. Método de seleção:
- 13 mantidos (CTL01, CTL02, CTL08 a CTL12, CTL15 a CTL20): obtidos do pool_substitutos_v3.md. Consulta da busca original: não registrado. Limitação declarada pelo pesquisador.
- 7 substitutos (CTL21 a CTL27): busca NCBI esearch db=pmc, consulta ("open access"[filter] AND "2022/01/01"[PDAT] : "2024/12/31"[PDAT] AND "journal article"[PT]), executada em 2026-11-29. Foram avaliados 19 candidatos na ordem retornada pela busca (ordenação padrão do NCBI, sem regra adicional). O limite de 2 por periódico foi aplicado nessa ordem. Motivos em substitutos_candidatos_v05.csv.
- Não houve sorteio. A lista foi definida pelo pesquisador segundo este procedimento.
- Agente de busca e seleção (busca, filtro de completude e corte por periódico): Gemini 4 neon, por declaração do pesquisador. Em algumas sessões do Antigravity, o cabeçalho exibiu "Claude Sonnet 5.5"; o Antigravity não consegue verificar qual modelo executou cada etapa.

A9. Substituição. A amostra anterior (C01–C31 em auditoria_b5.json) não é usada no piloto. Motivos: (a) 10 itens saíram por critério: limite de 2 por periódico (C03, C04, C06 e os demais do IJCD), texto incompleto (C05, C07, C13, C14), versão não verificável (C16–C18) e bloqueio 403 sem JATS (C25–C30); (b) 14 itens elegíveis (C01, C02, C08–C12, C15, C19–C24) foram substituídos por decisão do pesquisador, sem critério de exclusão, pelo pool verificado de 20 candidatos, antes de qualquer execução. Esse desvio é declarado aqui. Registro em amostra_anterior_v05.csv.

A10. Declaração de não uso prévio (do pesquisador, não verificada pelo Antigravity): os controles não foram usados em nenhum estudo ou treinamento de IA pelo pesquisador, nem em execução da skill, calibração de rubrica ou ajuste de prompt.

A11. Pipeline de texto: fonte única JATS (Europe PMC fullTextXML; se falhar, NCBI efetch db=pmc, rettype=xml; máximo 3 requisições por segundo). Sem HTML. Não contornar 403 nem captcha. XML bruto preservado com SHA-256. Segmentação por bloco com prefixos T, P, F, TB, EQ, S. Remoções determinísticas apenas de (1) linhas P iguais a "A Correction to this paper has been published: <DOI>" e (2) elementos related-article cujo conteúdo seja somente um DOI, registradas em removal_log.csv. Alertas de "Correction" e "revised" são registrados, não removidos à mão.

A12. Janela de correspondência (B8): 10 blocos para texto e 30 para tabela, figura ou equação. Sensibilidade descritiva em caracteres. Sem efeito no desfecho.

A13. Limitações: ausência de errata não prova ausência de erro. A especificidade mede falsos positivos em documentos sem erro identificado. Controles publicados até 2024 podem estar nos dados de treinamento dos modelos, o que tende a elevar a especificidade. 9 de 19 candidatos foram excluídos por texto incompleto na busca de substitutos (possível viés de seleção, não verificado). Com 20 documentos, o IC é largo e os resultados não se generalizam. Os defeitos não são medidos. Identidades e declarações do pesquisador não foram verificadas pelo Antigravity.
- Crossref consultado na data do congelamento (2026-11-29). Europe PMC não foi consultado para verificação de errata; limitação aceita pelo pesquisador.
- Seleção e adjudicação feitas pelo mesmo avaliador 2 (ver A4); limitação declarada.

Seção B:
B14 (FECHADO, pelo pesquisador):
- Entrada: arquivo .txt de controles_v05/<id>.txt, segmentado por bloco com prefixos T, P, F, TB, EQ e S. Registrar, em cada execução, se o texto foi colado na interface ou anexado.
- Executor: GPT-OSS 120B, via UI, fora do Antigravity. Declarado pelo pesquisador, não verificado pelo Antigravity.
- Execuções: 3 por documento, com o mesmo prompt da skill. O prompt é gravado em arquivo próprio (prompt_skill_v07.txt) e seu SHA-256 é registrado antes da primeira execução.
- Saída: um arquivo por execução, identificado por id do documento, número da execução, data e modelo declarado. SHA-256 calculado sobre cada arquivo de saída.
- Agregação (regra recomendada pelo assistente; confirmação do pesquisador pendente): um documento conta como falso positivo se pelo menos uma das 3 execuções gerar um CONFIRMADO que os dois avaliadores classifiquem como falso positivo. A taxa de falso positivo por execução é reportada em paralelo. Essa regra é conservadora para a especificidade.

Seção C (mudanças em relação à v0.4): gate removido; tipo passa a piloto exploratório; desfecho passa a ser especificidade; controles substituídos pelo pool verificado de 20; defeitos saem da métrica; Avaliadores e executor: executor GPT-OSS 120B; avaliador 1 Claude Sonnet 5.5; avaliador 2 Gemini 4 neon (v0.5 previa Gemini como executor e outros modelos como avaliadores).
