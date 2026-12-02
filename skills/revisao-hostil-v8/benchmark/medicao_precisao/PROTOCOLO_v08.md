# Protocolo de Medição: Piloto Exploratório do Pipeline (v0.8)

Status: entradas congeladas após SHA-256 (ver congelamento_piloto_v08.txt). Execução não iniciada.

A1. Tipo: piloto exploratório. Sem PASS/FAIL, sem gate. Mede o pipeline (extração + motores), não a capacidade de detectar erros reais em artigos.

A2. Pipeline:
- P1 extração: o extrator recebe prompt_extracao_v08.txt como 1ª mensagem (role user) e o .txt do controle como 2ª mensagem (role user). Uma requisição independente por execução, sem histórico. Via API do OpenRouter, por script próprio. Provider registrado por execução. 3 execuções por documento e por extrator.
- P2 schema: cada payload é validado contra payload_schema_v08.json. Inválido gera schema_invalido. Uma reemissão sintática, sem alterar conteúdo.
- P3 motores: execução em Python local, com o código do repositório no HEAD registrado. Só a saída de motor com status de discrepância gera CONFIRMADO. Se o bloco não permite montar payload, o estado é NAO_VERIFICADO.
- P4 adjudicação: pacote cego por CONFIRMADO de motor (A4).

A3. Atores (declarados pelo pesquisador):
- Extrator principal: openai/gpt-oss-120b (OpenRouter).
- Extrator comparativo: deepseek/deepseek-v4-pro (OpenRouter). Reportado em separado, com o mesmo prompt, controles e 3 execuções.
- Motores: código Python, não LLM.
- Adjudicador 1: anthropic/claude-sonnet-5.5 (OpenRouter, via script).
- Adjudicador 2: Gemini 4 neon. Identificador de API: PENDENTE. A adjudicação não começa enquanto ele não estiver definido.
- Famílias dos adjudicadores distintas das dos extratores.
- Limitação: o Gemini também executou a busca e a seleção dos controles (A6).
- Desempate: pesquisador, em modo cego.

A4. Adjudicação. O pacote contém o bloco localizado no texto, o payload e a saída do motor. Não contém id do controle, número da execução, nome do extrator nem a classificação do outro avaliador. A ordem dos pacotes é embaralhada por script, com semente registrada. Perguntas, em ordem:
- Q1 fidelidade: os valores do payload aparecem no bloco indicado? (sim / parcial / não)
- Q2 aplicação: a operação do motor corresponde ao que o bloco descreve? (sim / não)
- Q3 discrepância real: o artigo contém o erro que o motor aponta? (sim / não / indeterminado)

Classes:
- ERRO_REAL (Q1 sim, Q2 sim, Q3 sim): sai do controle e é reportado à parte, com DOI.
- FP_EXTRACAO (Q1 não ou parcial).
- FP_APLICACAO (Q1 sim, Q2 não).
- FP_INTERPRETACAO (Q1 e Q2 sim, Q3 não).
- INDETERMINADO: reportado à parte.
Concordância: κ de Cohen para Q1, Q2 e Q3, sem limiar. Discordâncias entre adjudicadores são desempatadas pelo pesquisador, em modo cego.

A5. Desfechos:
- Principal: especificidade = documentos de controle sem nenhum FP_* ÷ 20, IC de Wilson 95% (z = 1,96). Calculado separadamente para o extrator principal e para o comparativo.
- Regra de agregação (B14): um documento conta como FP se, em pelo menos uma das 3 execuções, algum CONFIRMADO for classificado como FP_* após adjudicação.
- Cobertura: número de documentos com pelo menos um payload executado. A especificidade sobre os documentos cobertos é reportada ao lado.
- Secundários: taxa de FP por execução; payloads por documento; distribuição por operação e por classe; κ de Q1, Q2 e Q3. Sem limiar.

A6. Controles: os 20 de manifesto_piloto_v05.csv (CTL01, CTL02, CTL08 a CTL12, CTL15 a CTL27). C31 é reserva e não é executado. Reuso declarado: os controles tiveram saídas da v0.7 descartadas (ver A9). Antes de redigir esta versão, o pesquisador leu um trecho de CTL01_exec1, o que influenciou o desenho. Limitação registrada.

A7. Motores: operações listadas em payload_schema_v08.json, gerado a partir dos contratos de scripts/engines. Não foi usado benchmark/cases.json. Operações excluídas estão listadas no próprio schema, com motivo.

A8. Declaração de não uso (pesquisador, não verificada pelo Antigravity): os controles não foram usados em treinamento de IA pelo pesquisador, nem em calibração de rubrica ou ajuste de prompt, exceto o reuso declarado em A6.

A9. Histórico e desvios:
- A execução v0.7 foi descartada: ver adendo_desvio_motores_v07.txt. Os modelos simularam as saídas dos motores. Os arquivos de saída foram preservados e não foram adjudicados.
- O SKILL.md v0.8 (SHA-256 5213880126d4608e3b06e68f0f465a06c5e906ca32d9bc47eab09d283d052287) tem a regra 3 alterada e o aviso de revisão humana. O extrator não aplica o SKILL.md: a classificação é feita pelo pipeline.

A10. Limitações:
- Medição de pipeline, não de detecção de erros reais.
- Ausência de errata não prova ausência de erro.
- Documento sem payload não entra na medição; por isso a cobertura é reportada.
- O OpenRouter pode rotear o mesmo modelo para providers diferentes; o provider é registrado por execução.
- Amostra de 20 documentos: IC largo, sem generalização.
- O Gemini executou a busca e a seleção dos controles e também adjudica.
