# Protocolo de Medição: Piloto Exploratório do Pipeline (v0.9)

Status: rascunho aprovado pelo pesquisador. Entradas congeladas após o SHA-256 em congelamento_v09.txt. Testes de sanidade e piloto não iniciados. Substitui a v0.8, encerrada pelo ADENDO v0.8-B.

A1. Tipo. Piloto exploratório. Sem PASS/FAIL e sem gate. Mede o pipeline (extração + motores) e a especificidade em documentos de controle. Não mede a capacidade de detectar erros reais.

A2. Desfechos.
- Principal: especificidade = documentos de controle sem nenhum FP_* após adjudicação ÷ 20. IC de Wilson 95% (z = 1,96).
- Cobertura: documentos com pelo menos um payload válido executado pelos motores. A especificidade sobre os documentos cobertos é reportada ao lado. Documentos sem payload entram no numerador como "sem FP"; por isso a leitura interpretável é a especificidade sobre os cobertos.
- Agregação (B14): um documento conta como FP se, em pelo menos uma das 3 execuções, algum CONFIRMADO for classificado como FP_* pelos dois adjudicadores. Divergência entre adjudicadores é desempatada pelo pesquisador, em modo cego.
- Secundários, sem limiar: taxa de FP por execução; payloads por documento; distribuição por operação e por classe; κ de Cohen para Q1, Q2 e Q3, com concordância bruta.

A3. Escopo. Somente documentos de controle. Defeitos e errata ficam fora desta versão.

A4. Corpus. 20 documentos de controle. Critérios cumulativos:
(a) publicado até 31/12/2024;
(b) sem errata, correção ou retratação verificadas em três fontes na data de acesso: Crossref (sem updated-by de correção), Europe PMC e aviso no próprio texto;
(c) JATS acessível (Europe PMC ou NCBI E-utilities efetch db=pmc);
(d) elegibilidade documental: o texto ou uma tabela traz valores individuais por sujeito ou observação para pelo menos uma variável, e o texto reporta um teste estatístico sobre esses dados. Verificação feita pelo pesquisador, por leitura do XML, antes da extração, e registrada com o bloco (ex.: TB12);
(e) fora da lista de exclusão: DOIs de manifesto_piloto_v05.csv, amostra_anterior_v05.csv (C01–C31), pool_substitutos_v3.md, substitutos_candidatos_v05.csv, DOIs de R3 a R6 e DOIs dos defeitos D01–D30 e dos originais de pool_defeitos_v4.md;
(f) no máximo 2 documentos por periódico.

A5. Testes de sanidade (antes da busca do corpus). Resultados vão para sanidade_v09/. O protocolo não é alterado pelos resultados.

A5.1 Extratores. Texto sintético S1, fixo no script. Critério 3 de 3 execuções: conteúdo não vazio; JSON válido; payload válido pelo payload_schema_v08.json; existe item com operacao = t_test_independent, sample_a = [10, 12, 14, 16] e sample_b = [20, 22, 24, 26].
Modelos: E1 e E2. A reserva R1 só é testada se E1 ou E2 falhar.

A5.2 Adjudicadores. Quatro casos sintéticos fixos no script (K1 a K4), cada um em 3 execuções. Critério: 12 de 12 respostas com q1, q2 e q3 iguais aos esperados. A classe é derivada pela regra de A8, não pelo modelo.
Modelos: AD1 e AD2.

A5.3 Falha. Modelo que não passa fica fora. Substituir AD1 ou AD2 exige nova versão do protocolo antes de qualquer adjudicação. Reserva de extrator só entra pelo critério de A5.1.

A5.4 Registro. Cada chamada registra modelo solicitado, modelo retornado, provider, finish_reason, tokens e SHA-256 da resposta bruta em sanidade_v09/indice_sanidade_v09.csv.

A6. Modelos (identificadores fixados).
- E1: nvidia/nemotron-3-ultra-550b-a55b:free (família Nvidia). Extrator.
- E2: baidu/ernie-5.5-flash-preview:free (família Baidu). Extrator.
- R1: nvidia/nemotron-3.5-lightning:free (família Nvidia, mesma de E1). Reserva de extrator.
- AD1: recursive/flint-v1.0:free (família Recursive). Adjudicador 1.
- AD2: google/gemini-4-neon (família Google, pago). Adjudicador 2.
- Lista de referência: openrouter_models_v09.json (SHA-256 b70f192e490f327ea211f6b191d96069603fa7ccba13ce877f648065ac02c1bc). Identificadores de AD1 e AD2 conferidos pelo pesquisador na própria conta.
- Extratores e adjudicadores são de famílias distintas entre si. Provider registrado por execução.

A7. Pipeline.
- P1 (extração): uma requisição independente por execução, sem histórico. Mensagem 1: prompt_extracao_v08.txt. Mensagem 2: o .txt do controle. Sem temperature nem max_tokens. 3 execuções por documento e por extrator.
  Status: valido (conteúdo não vazio e finish_reason diferente de length); valido_vazio ([] com JSON válido, não é reexecutado); truncado (finish_reason = length); falha_extracao (conteúdo vazio, mesmo com reasoning_tokens > 0); falha_rede (3 tentativas técnicas com espera, em HTTP 429, 5xx ou erro de conexão).
  Reexecução por conteúdo: MAX_REEXEC_CONTEUDO = 1 para truncado e falha_extracao. As duas tentativas ficam no índice. Se a segunda também falhar, a chave vira falha definitiva.
- P2 (schema): validação contra payload_schema_v08.json. Reparo local, sem nova chamada à API, apenas para cercas Markdown e vírgula final. Texto original e reparado são preservados e o reparo é registrado. Falha em qualquer ponto gera schema_invalido com motivo.
- P3 (motores): execução em Python local pelas funções públicas de scripts/engines, com o código no HEAD registrado. Sem eval nem exec. Só resultado com status de discrepância gera CONFIRMADO. Se o payload não permitir a chamada, o estado é NAO_VERIFICADO.
- P4 (adjudicação): só para CONFIRMADO de motor (A8).

A8. Adjudicação.
- Pacote cego com três campos: BLOCO (trecho do artigo), PAYLOAD (valores extraídos) e SAIDA_MOTOR (resultado do motor). Não contém id do controle, número da execução, nome do extrator nem a resposta do outro adjudicador. A ordem dos pacotes é embaralhada por script, com semente registrada.
- Cada chamada é separada, sem histórico, via API do OpenRouter, por script. Prompt: prompt_adjudicador_v09.txt.
- Perguntas: Q1 (os valores do PAYLOAD aparecem no BLOCO? sim / parcial / nao); Q2 (a operação corresponde ao que o BLOCO descreve? sim / nao); Q3 (o artigo contém o erro que a SAIDA_MOTOR aponta? sim / nao / indeterminado).
- Classe, derivada pelo script nesta ordem: Q1 diferente de sim → FP_EXTRACAO; Q2 = nao → FP_APLICACAO; Q3 = sim → ERRO_REAL (reportado à parte, com DOI); Q3 = nao → FP_INTERPRETACAO; Q3 = indeterminado → INDETERMINADO (reportado à parte).
- κ de Cohen entre AD1 e AD2 por pergunta e por classe, sem limiar.

A9. Busca e seleção do corpus. Feitas pelo pesquisador, sem o Gemini (AD2 não participa da seleção).
- Consulta registrada antes de ver os resultados: string exata, base, filtros, data e número de registros.
- A ordem é a da busca. Os 20 primeiros que cumprem A4 entram na amostra. Não há seleção por facilidade de extração nem por expectativa de resultado.
- Todos os candidatos avaliados são registrados com status e motivo de exclusão.
- Declaração do pesquisador (não verificável pelo Antigravity): nenhum documento do corpus foi usado antes em execução da skill, calibração ou ajuste de prompt.

A10. Fixos. prompt_extracao_v08.txt, payload_schema_v08.json e prompt_adjudicador_v09.txt não mudam nesta versão. Qualquer alteração depois dos testes de sanidade exige novo teste e nova versão. Os dados das extrações v0.8 não são usados para ajustar nada. Se a taxa de valido_vazio for alta, isso é reportado; não altera o schema nesta versão.

A11. Limitações.
- Mede o pipeline, não a detecção de erros reais.
- Ausência de errata, correção ou retratação não prova ausência de erro.
- A especificidade principal conta documentos sem payload como sem FP (ver A2).
- Modelos gratuitos podem ser roteados para providers diferentes e ter limite de taxa. O provider é registrado por execução.
- AD1 é gratuito. A calibração (A5.2) reduz o risco de julgamento instável, mas não o elimina.
- AD2 (Gemini 4 neon) escreveu scripts do pipeline e é adjudicador. Declarado.
- Motores usam tolerância absoluta fixa em reported_p (limitação já registrada na v8.1.0). Discrepâncias abaixo dessa tolerância não geram CONFIRMADO.
- Amostra de 20 documentos: IC largo, sem generalização.
- Controles publicados até 2024 podem estar nos dados de treinamento dos modelos, o que tende a elevar a especificidade.
- Declarações do pesquisador não são verificáveis pelo Antigravity.

A12. Histórico. v0.7 descartada (adendo_desvio_motores_v07.txt). v0.8 encerrada sem P4 (ADENDO v0.8-B). Os controles da v0.5 não são usados na v0.9.

Seção B (pendências):
- B1: busca e lista dos 20 documentos (A9), pelo pesquisador. Pendente.
- B2: resultados dos testes de sanidade (A5), em sanidade_v09/. Pendente de execução.
- B3: congelamento do corpus (manifesto_piloto_v09.csv e SHA-256 dos textos), depois de B1 e B2. Pendente.
