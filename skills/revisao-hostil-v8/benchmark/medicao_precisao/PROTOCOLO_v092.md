# Protocolo de Medição: Piloto Exploratório do Pipeline (v0.9.2)

Status: rascunho para congelamento. Substitui a v0.9 (ver adendo_sanidade_v09.txt). Execução não iniciada.

A1. Tipo. Piloto exploratório. Sem PASS/FAIL e sem gate. Mede o pipeline (extração, motores e adjudicação) em documentos de controle. Não mede detecção de erros reais.

A2. Desfechos.
- Principal: especificidade = documentos de controle sem nenhum FP_* após adjudicação ÷ total de documentos de controle. IC de Wilson 95% (z = 1,96).
- Cobertura: documentos com pelo menos um payload válido executado pelos motores. A especificidade sobre os documentos cobertos é reportada ao lado. Documentos sem payload entram no numerador como "sem FP"; por isso a leitura interpretável é a especificidade sobre os cobertos.
- Agregação (B14): um documento conta como FP se, em pelo menos uma das 3 execuções, algum CONFIRMADO for classificado como FP_* pelos dois adjudicadores. Divergência entre adjudicadores é desempatada pelo pesquisador, em modo cego.
- Secundários, sem limiar: taxa de FP por execução; payloads por documento; distribuição por operação e classe; κ de Cohen para Q1, Q2 e Q3, com concordância bruta.

A3. Escopo. Somente documentos de controle. Defeitos e errata ficam fora.

A4. Corpus. 20 documentos de controle, com os critérios (a) a (f) idênticos à A4 da v0.9 (PROTOCOLO_v09.md).

A5. Sanidade (pré-requisito). Casos em casos_sanidade_v092.json, com SHA-256 gravado no congelamento.
- Extratores (E1, E2): 3/3 em S1. Critério: conteúdo não vazio; JSON válido; payload válido pelo payload_schema_v08.json; bloco_origem = P1; operação t_test_independent; sample_a e sample_b iguais aos valores do texto.
- Adjudicadores (AD1, AD2): 12/12 em K1–K4 (3 execuções por caso). Critério: q1, q2 e q3 iguais ao esperado no JSON. A classe é derivada pela regra de A8, apenas para registro.
- Falha de adjudicador com finish_reason = length e content vazio: falha_adjudicacao_truncada. Conta como erro, não como "parcial".
- Falha de extrator ou adjudicador: o modelo fica fora. Não há reserva nesta versão. Reabrir exige nova versão antes de qualquer chamada.

A6. Modelos (fixados por identificador).
- E1: openai/gpt-oss-120b (OpenAI). Extrator.
- E2: deepseek/deepseek-v4.1-flash (DeepSeek). Extrator.
- AD1: anthropic/claude-sonnet-5.5 via OpenRouter (Anthropic). Adjudicador 1.
- AD2: google/gemini-4-neon via OpenRouter (Google). Adjudicador 2. Só entra após ping sem erro.
- E1, E2, AD1 e AD2 são de famílias distintas entre si. Todos são pagos.
- Lista de referência: openrouter_models_v09.json (SHA-256 b70f192e490f327ea211f6b191d96069603fa7ccba13ce877f648065ac02c1bc).

A7. Pipeline. Igual à A7 da v0.9, com estas diferenças:
- Extração: prompt_extracao_v08.txt como mensagem 1 e o .txt do controle como mensagem 2. Sem temperature nem max_tokens. 3 execuções por documento e por extrator.
- Adjudicação: max_tokens = 2000; raciocínio ativo (padrão da API). Registra reasoning_tokens. Reexecução por conteúdo: MAX_REEXEC_CONTEUDO = 1, como na extração.
- P2 (schema), P3 (motores Python, sem eval/exec, só discrepancy_detected gera CONFIRMADO) e P4 (adjudicação só de CONFIRMADO de motor), como na v0.9.

A8. Adjudicação. Pacote cego com BLOCO, PAYLOAD e SAIDA_MOTOR. Não contém id do controle, número da execução, nome do extrator nem a resposta do outro adjudicador. Ordem embaralhada por script, com semente registrada. Prompt: prompt_adjudicador_v09.txt (SHA-256 ec90ef980b5c9fa5a879ad000dd03398e92fda678b1b3237e4c9a2036f2fc615), sem alteração.
- Q1: os valores do PAYLOAD aparecem no BLOCO? (sim / parcial / nao)
- Q2: a operação corresponde ao que o BLOCO descreve? (sim / nao)
- Q3: o artigo contém o erro que a SAIDA_MOTOR aponta? (sim / nao / indeterminado)
- Classe, derivada pelo script nesta ordem: Q1 ≠ sim → FP_EXTRACAO; Q2 = nao → FP_APLICACAO; Q3 = sim → ERRO_REAL (reportado à parte, com DOI); Q3 = nao → FP_INTERPRETACAO; Q3 = indeterminado → INDETERMINADO (reportado à parte).

A9. Orçamento e cobertura.
- Teto: US$ 10,00 de gasto novo, medido por GET /api/v1/key. Baseline: usage = 0,119916466, registrado em orcamento_v091.txt antes de qualquer chamada. Antes de cada chamada, o script compara o gasto atual com o baseline e para se o teto for atingido.
- Piloto de cobertura: 5 documentos elegíveis. Mínimo: 3 com pelo menos 1 payload válido. Se não atingir, o piloto para e o resultado é "cobertura insuficiente".
- Corpus de 20 só é executado se o piloto de cobertura passar.

A10. Camada C. Não está nesta versão. Terá protocolo próprio. Será reportada como "falsos positivos em casos negativos sintéticos, por motor", nunca como especificidade de artigos.

A11. Limitações.
- Mede pipeline, não detecção de erros reais.
- Ausência de errata, correção ou retratação não prova ausência de erro.
- Documento sem payload conta como "sem FP" no numerador; ver A2.
- Modelos podem ser roteados para providers diferentes; o provider é registrado por execução.
- AD2 é adjudicador e escreveu scripts do pipeline. Declarado.
- Com max_tokens = 2000 e raciocínio ativo, a adjudicação pode truncar. Isso é registrado como falha, não corrigido por aumento de teto.
- Os casos de sanidade dos adjudicadores são sintéticos. Passar neles não prova calibração em artigos reais.
- Amostra de 20 documentos: IC largo, sem generalização.
- Controles publicados até 2024 podem estar nos dados de treinamento dos modelos.
- Declarações do pesquisador não são verificáveis pelo Antigravity.

A12. Histórico. v0.7 descartada (adendo_desvio_motores_v07.txt). v0.8 encerrada (ADENDO v0.8-B). v0.9 sanidade encerrada (adendo_sanidade_v09.txt). Os controles da v0.5 não são usados nesta versão. v0.9.2: correção de K4 (computed_p), ver adendo_sanidade_v092.txt.

Seção B (pendências antes da execução).
- B1: ping do AD2, metadados em sanidade_v091/ping_gemini.txt.
- B2: sanidade v0.9.1, em sanidade_v091/.
- B3: busca do corpus pelo pesquisador, com consulta registrada antes dos resultados.
- B4: piloto de cobertura (A9).
- B5: Camada C, em protocolo separado.
- B6: congelamento do corpus com SHA-256 dos textos.
