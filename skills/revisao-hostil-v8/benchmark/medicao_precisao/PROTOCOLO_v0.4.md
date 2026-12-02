# Protocolo de Medição de Precisão, Recall e Especificidade — Revisão Hostil v8

- **Versão do protocolo:** `0.4`
- **Data:** `2026-11-28`
- **Status:** `NÃO CONGELADO` (aguardando confirmação do identificador exato do Avaliador 1 na UI e conclusão da verificação do corpus em B5 antes do `lock`).
- **Referência à versão anterior (`v0.3`):** preservada em `benchmark/medicao_precisao/PROTOCOLO_v0.3.md` (SHA-256: `a5479eb3835541cb2490d989a91a865a4dddeeffeb47a65dc4bad99c97997c42`).

---

## Seção A — Decisões fechadas (origem: decisão do usuário)

### A1. Identificadores e arquitetura
- **Executor:** `Gemini 4 neon` (família Google), via Antigravity.
- **Avaliador 1:** `claude-sonnet-5-5` (família Anthropic), via UI. Identificador exato a confirmar pelo pesquisador na UI: `PENDENTE de confirmação`.
- **Avaliador 2:** `gpt-oss-120b` (família OpenAI), via UI.
- **Independência de famílias:** famílias distintas entre si e distintas do executor.
- **Desempate e árbitro final:** pesquisador (usuário), em modo cego (sem ver braço ou modelo). A decisão final é sempre humana.
- **Isolamento:** cada avaliador é uma instância separada, sem histórico de outras etapas. Recebe apenas o pacote por achado (trecho localizado, achado e rubrica cega). Não recebe o modelo executor, o braço, o documento completo nem a saída do outro avaliador.
- **Procedimento de execução dos avaliadores:** a execução dos avaliadores ocorre fora dos subagentes automáticos do Antigravity (que acessam apenas a família Gemini), via UI, manual ou API/CLI, conforme definido pelo usuário.
- **Condição de viabilidade:** ver B4.

### A2. Corpus e divisão
- **Defeitos:** `30` no total (`25` cegos e `5` de desenvolvimento). Erros reais de errata de artigos variados publicados em `2026`, máximo de `2` artigos por periódico.
- **Escopo dos erros:** numérico, estatístico, unidades, tabelas e figuras. **Fora do escopo:** nomes, referências e digitação sem efeito numérico.
- **Controles negativos:** `30` no total (`20` cegos e `10` de desenvolvimento; sem ampliação para 30 cegos, conforme B12). Documentos publicados até `31/12/2024`, sem errata, correção ou retratação verificadas na data de acesso.
  - *Limitação registrada:* ausência de errata não prova ausência de erro no documento.
- **Unidade de controle e de especificidade:** documento.
- **Campos obrigatórios por documento:** `DOI`, periódico, data de publicação, URL da errata (defeitos), data de acesso, forma de seleção e hash do texto extraído.
- **Exclusão obrigatória:** qualquer DOI de R3 a R6.
- **Desenvolvimento (`5` defeitos + `10` controles):** calibrar rubrica, prompt, formato de saída e viabilidade de `κ`. Não ajusta limiares do gate.
- **Cego (`25` defeitos + `20` controles):** executado uma única vez, após o congelamento.
- **Divisão:** sorteio estratificado, com semente registrada.

### A3. Confiabilidade inter-avaliadores (pré-condição)
- **Métrica:** Kappa de Cohen com limiar **`κ >= 0,70`**, sobre todos os achados `CONFIRMADO` emitidos.
- **Reporte paralelo obrigatório:** matriz `2×2`, concordância bruta (`%`) e AC1 de Gwet.
- **Consequência:** se `κ < 0,70`, a rodada é **`INCONCLUSIVO`** (não gera `PASS` nem `FAIL`).

### A4. Gate primário (todos os pilares se aplicam ao conjunto cego)
- **Recall adjudicado** (`n = 25` defeitos cegos; exige localizar **e** demonstrar o erro):
  - **Critério:** pontual `>= 0,85` **E** limite inferior do IC 95% (Wilson, `z = 1,96`) `>= 0,70` (equivale a `>= 22/25`).
  - **Restrição:** calculado somente sobre os `25` defeitos pré-registrados; erros fora da errata não alteram numerador nem denominador. Defeitos com elemento acima de 30 linhas não entram na amostra (ver B11).
- **Precisão adjudicada** (sobre `100%` dos `CONFIRMADO` emitidos no cego, sem exceção):
  - **Fórmula:** `(VP_gabarito + VP_fora_validados) / Total_CONFIRMADO`.
  - **Critério:** pontual `>= 0,70` **E** limite inferior do IC 95% (bootstrap por documento) `>= 0,50`.
  - O denominador é o total efetivamente emitido; não existe total esperado fixo.
  - **Validação de erro fora da errata:** entra como `VP` somente se os dois avaliadores o validarem como erro demonstrável. Sugestão estilística ou pista fraca não conta. Discordâncias são desempatadas pelo usuário, em modo cego.
  - **Reporte paralelo obrigatório:** precisão estrita (`VP_gabarito / Total_CONFIRMADO`) reportada obrigatoriamente ao lado, sem entrar no gate.
- **Especificidade** (`n = 20` controles cegos, por documento):
  - **Critério:** pontual `>= 0,90` **E** limite inferior do IC 95% (Wilson, `z = 1,96`) `>= 0,65` (equivale a `18/20`, tolera até `2` documentos com `CONFIRMADO`).
  - *Alternativa mais rígida registrada, não adotada:* `>= 0,90` e `LB >= 0,70` (`19/20`).
- **Métodos de IC:** Wilson (`z = 1,96`) para recall e especificidade; bootstrap por documento para precisão e F1 (parâmetros fechados em B7).

### A5. Regra de decisão (avaliar nesta ordem)
1. **`NOT_VERIFIED`:** menos de `25` defeitos cegos utilizáveis, ou menos de `20` controles cegos utilizáveis, ou falha técnica ou de schema. Definição de utilizável: B1.
2. **`INCONCLUSIVO`:** `κ < 0,70`.
3. **`PASS`:** `κ >= 0,70` **E** os `3` pilares (recall, precisão e especificidade) passam, em valor pontual e em limite inferior.
4. **`FAIL`:** `κ >= 0,70` **E** pelo menos `1` pilar falha.

### A6. Métricas secundárias obrigatórias (reporte paralelo; não decidem o gate)
- Precisão estrita/pessimista (`VP_gabarito / Total_CONFIRMADO`).
- F1 adjudicado e F1 pessimista, com IC por bootstrap (B3).
- Falsos positivos por documento (`FP / número de artigos`).
- Recall localizado: calculado apenas com o critério (1) do B8 (mesma tabela, figura, equação ou janela conforme o tipo do defeito). Não exige os critérios (2) e (3). Não usa a regra de sobreposição de linhas do bench.py nem qualquer max_span_lines herdado de rodadas anteriores. Recall adjudicado: calculado com os critérios (1), (2) e (3) do B8. É o recall do gate. Os dois são reportados lado a lado, e nenhum decide o gate.
- Origem de cada FP: motor determinístico, julgamento livre do LLM ou erro de extração.
- Análise de sensibilidade da janela (B8).

### A7. Braço de controle
- Mesmo executor, mesmos documentos, sem a skill, com a mesma adjudicação e as mesmas métricas.
- Papel no gate: B10.

### A8. Ajustes de regras e limiares
- Permitidos apenas com o conjunto de desenvolvimento.
- O conjunto cego é usado uma única vez, após congelamento. Qualquer mudança de regra depois de ver o cego invalida a medição.

### A9. Congelamento (`lock`)
- Somente após validar o fluxo e o `κ` no desenvolvimento e antes de qualquer execução no cego.
- Gerar SHA-256 de manifesto, divisão e protocolo (B6).

### A10. Referência histórica
- As rodadas R3 a R6 e `benchmark/cases.json` servem apenas como referência e não orientam ajustes antes da medição.

---

## Seção B — Itens

- **B1 (`FECHADO`):** utilizável = (1) texto UTF-8 legível; (2) SHA-256 conferido com o manifesto; (3) execução sem falha e JSON válido pelo schema, com no máximo `1` reemissão sintática sem alterar conteúdo; (4) todos os `CONFIRMADO` avaliados pelos `2` avaliadores. Motivos fixos de exclusão: `extracao_ilegivel`, `hash_divergente`, `falha_execucao`, `schema_invalido`, `avaliacao_incompleta`. Abaixo do mínimo utilizável: `NOT_VERIFIED`.
- **B2 (`FECHADO`, com confirmação pendente):** executor `Gemini 4 neon`; avaliador 1 `claude-sonnet-5-5`; avaliador 2 `gpt-oss-120b`; todos via UI. Confirmação do identificador exato do avaliador 1 na UI: `PENDENTE de confirmação` pelo pesquisador.
- **B3 (`FECHADO`):** IC do F1 por bootstrap por documento, `10.000` reamostragens, mesma semente, percentil 95%. `F1 = 0` se `P + R = 0`.
- **B4 (`FECHADO`, texto literal):**
  > "Escopo: somente o conjunto de desenvolvimento (5 defeitos e 10 controles). O conjunto cego não é usado. Pré-condição: rubrica e prompt de avaliação congelados antes da medição, com hash registrado. Medição: cada avaliador classifica todos os CONFIRMADO emitidos no desenvolvimento. Reportar κ, concordância bruta (%), AC1 de Gwet, matriz 2×2 e número de itens avaliados. Critério: κ >= 0,70 comprova a viabilidade e libera o lock. κ < 0,70 permite revisar a rubrica somente com o desenvolvimento, em no máximo 2 ciclos, cada um com versão registrada. Caráter: B4 é teste de viabilidade, não evidência de desempenho. Com 5 defeitos, o κ tem alta variância e o resultado deve ser lido com cautela."

  Mínimo de itens: `100%` dos `CONFIRMADO` do desenvolvimento avaliados. Abaixo disso, B4 fica como não verificado, nunca como aprovado. Par avaliado: `claude-sonnet-5-5` × `gpt-oss-120b`.
- **B5 (`EM VERIFICAÇÃO`):** auditoria executada em `2026-11-28` sobre `61` entradas (`30` defeitos + `31` controles, sendo `C31` declarado como reserva fora da amostra; resultado completo em `benchmark/medicao_precisao/auditoria_b5.json`):
  - Exclusão de R3 a R6: `0` DOIs repetidos.
  - Máximo de `2` artigos por periódico no mesmo grupo: atendido (`max = 2` em defeitos; `max = 2` nos 30 controles).
  - Resoluções e textos extraídos em `benchmark/medicao_precisao/textos/<id>.txt`: `25/30` defeitos e `20/31` controles com Crossref `200` + texto extraído; `10` entradas MDPI (`D22`, `D23`, `D26`, `D29`, `C25`–`C30`) sem extração automatizada por bloqueio HTTP `403`/timeout; `C06` com timeout no Crossref (`nao_verificado`); `3` controles PLOS (`C16`, `C17`, `C18`) com flag `updated-by` no Crossref (pendente de conferência manual se é histórico de revisão por pares ou errata); `12` defeitos marcados como `evidência só em imagem`.
  - Declaração de seleção: registrada em `benchmark/medicao_precisao/DECLARACAO_SELECAO_B5.md` (constando que *"nem a skill nem outra ferramenta foi executada nesses documentos e não houve acesso aos achados"* é declaração do pesquisador, não verificada pelo Antigravity).
  - Pendência de fechamento de B5: resolver/substituir os itens sem texto acessível, conferir `C06`, `C16`–`C18` e eventuais defeitos com elemento acima de 30 linhas (B11) antes do `lock`.
- **B6 (`AGUARDA LOCK`):** congelamento com SHA-256 do manifesto, da divisão e do protocolo, antes de qualquer execução no cego.
- **B7 (`FECHADO`):** bootstrap da precisão: defeitos e controles reamostrados **juntos**, por documento, com reposição (`45` documentos cegos), `10.000` reamostragens, semente fixa registrada, intervalo percentil 95% (`[2,5%; 97,5%]`), descarte e contagem de réplicas com `Total_CONFIRMADO = 0`.
- **B8 (`FECHADO`, regra híbrida):**
  - Janela de localização definida pelo tipo do defeito no gabarito: `10` linhas para defeito em texto corrido; `30` linhas para defeito em tabela, figura ou equação, abrangendo o elemento inteiro quando couber.
  - Taxonomia fechada de quatro classes: `texto`, `tabela`, `figura`, `equação`. Equação em destaque (display) é `equação`.
  - Unidade de linha: linhas do arquivo `.txt` extraído do manifesto (o mesmo cujo hash é conferido).
  - O tipo é registrado no gabarito antes do desenvolvimento e não é redefinido depois.
  - A janela depende apenas do defeito do gabarito. O `CONFIRMADO` não amplia a própria janela.
  - Elemento com mais de `30` linhas: não entra na amostra; é substituído antes do `lock` (ver B11).
  - Critérios cumulativos: (1) mesma tabela, figura, equação ou janela pela regra acima; (2) categoria compatível no escopo (`numérico`, `estatístico`, `unidades`, `tabela`, `figura`); (3) demonstração substantiva, com tolerância relativa de `1%` quando houver valor escalar de referência.
  - Os valores `10` e `30` são escolhas arbitrárias do pesquisador, sem origem em rodadas anteriores (não derivam de R4 nem de `thresholds_r4.json`).
  - Análise de sensibilidade descritiva: reportar quantos `VP` mudariam se a janela fosse `10` para todos os defeitos e `30` para todos. Não usar para ajustar a regra.
- **B9 (`FECHADO`):** comparação em `float64` sem arredondamento; arredondamento só na exibição (`4` casas decimais).
- **B10 (`FECHADO`):** braço de controle apenas comparativo; `PASS`/`FAIL` avalia somente o braço com a skill.
- **B11 (`FECHADO`):** defeito com elemento acima de `30` linhas não entra na amostra; é substituído antes do `lock` e a substituição fica registrada em B5. Fica rejeitada a ampliação de janela por conteúdo do `CONFIRMADO` (a janela depende só do defeito do gabarito).
- **B12 (`FECHADO`):** não ampliar o cego; `20` controles cegos e `10` de desenvolvimento.
- **B13 (`FECHADO`):** trilha de sanidade fora do gate, com as `25` fixtures de `tests/validacao_pratica/` como bloqueio técnico prévio. Nenhum caso fictício entra em métrica.

### Itens ainda pendentes antes do `lock`
1. Confirmação do identificador exato de `claude-sonnet-5-5` na UI pelo pesquisador (A1 / B2).
2. Conclusão da verificação e eventuais substituições do corpus em B5 (e subsequente `lock` em B6).

---

## Seção C — Mudanças em relação às versões anteriores

### Mudanças de `v0.3` para `v0.4`
- **A6 (`Recall localizado`):** substituída a referência genérica a `bench.py` pela definição explícita baseada apenas no critério (1) do B8, sem usar sobreposição de linhas do `bench.py` nem `max_span_lines` de rodadas anteriores.
- **B7 (`FECHADO`):** definida reamostragem conjunta de defeitos e controles (`45` documentos cegos) por documento com reposição.
- **B11 (`FECHADO`):** defeito com elemento acima de `30` linhas é excluído e substituído antes do `lock` (com registro em B5), rejeitada ampliação de janela por conteúdo do `CONFIRMADO`.
- **B12 (`FECHADO`):** mantidos `20` controles cegos e `10` de desenvolvimento (sem ampliação para 30 cegos).
- **B13 (`FECHADO`):** adotada trilha de sanidade fora do gate com as `25` fixtures de `tests/validacao_pratica/` como bloqueio técnico prévio.
- **B5 (`EM VERIFICAÇÃO`):** incorporados os resultados da auditoria inicial dos `61` DOIs (`30` defeitos + `31` controles, `C31` como reserva) e a declaração de seleção.

### Histórico (`v0.1` -> `v0.2` -> `v0.3`)
- **Defeitos:** `25` cegos + `5` de desenvolvimento (v0.1: `15 + 5`).
- **Controles:** `20` cegos + `10` de desenvolvimento (v0.1: `15 + 15`).
- **Numerador da precisão:** válidos fora da errata entram como `VP`, se validados pelos dois avaliadores.
- **Avaliadores:** `claude-sonnet-5-5` e `gpt-oss-120b` (v0.2 previa Claude Haiku e troca para Sonnet).
- **Janela de correspondência:** regra híbrida `10`/`30` (v0.2 não tinha).
