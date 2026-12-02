# Protocolo de Medição de Precisão, Recall e Especificidade — Revisão Hostil v8

- **Versão do protocolo:** `0.2`
- **Data:** `2026-11-28`
- **Status:** `EM ELABORAÇÃO — NÃO CONGELADO` (aguardando fechamento dos itens `PENDENTE` da Seção B e validação no conjunto de desenvolvimento antes do `lock`).
- **Escopo:** registro das decisões fechadas pelo usuário (Seção A), dos itens ainda `PENDENTE` (Seção B) e das mudanças em relação à versão `0.1` (Seção C).

---

## Seção A — Decisões fechadas (origem: decisão do usuário)

### A1. Arquitetura de modelos (3 famílias distintas)
- **Executor:** Gemini (família Google), via Antigravity.
- **Avaliador 1:** Claude Haiku (família Anthropic).
- **Avaliador 2:** GPT-OSS 120B (família OpenAI).
- **Desempate e árbitro final:** pesquisador (usuário), em modo cego (sem ver braço ou modelo). A decisão final é sempre humana.
- **Procedimento de execução dos avaliadores:** a execução dos dois avaliadores ocorre **fora dos subagentes automáticos do Antigravity**, pois estes acessam apenas a família Gemini. A execução será manual (seletor de modelo da interface) ou por API/CLI, conforme definido pelo usuário.
- **Isolamento de contexto dos avaliadores:** cada avaliador opera em uma instância separada, sem histórico de outras etapas do projeto. Recebe apenas o pacote por achado (trecho localizado + achado + rubrica cega). Não recebe o modelo executor, o braço, o documento completo nem a saída do outro avaliador.
- **Identificador exato e versão de cada avaliador:** `PENDENTE` (item B2).
- **Condição de viabilidade:** antes do congelamento, o par Claude Haiku × GPT-OSS 120B deve atingir `κ >= 0,70` no conjunto de desenvolvimento, em checagens numéricas e estatísticas. Se não atingir, trocar o Avaliador 1 (por exemplo, para Sonnet) configura mudança de protocolo e deve ser registrado como `v0.3` **antes do `lock`**, nunca depois de ver o conjunto cego.

### A2. Corpus e divisão
- **Defeitos:** `30` no total, sendo **`25` cegos** e **`5` de desenvolvimento**. Erros reais provenientes de erratas de artigos variados publicados em `2026`, com máximo de `2` artigos por periódico.
- **Escopo dos erros:** numérico, estatístico, unidades, tabelas e figuras. **Fora do escopo:** nomes, referências e digitação sem efeito numérico.
- **Controles negativos:** `30` no total, sendo **`20` cegos** e **`10` de desenvolvimento**. Documentos publicados até `31/12/2024`, sem errata, correção ou retratação verificadas na data de acesso.
  - *Limitação registrada:* ausência de errata não prova ausência de erro no documento.
- **Unidade de controle e de especificidade:** documento.
- **Status do corpus:** o usuário informa que os documentos já foram localizados. Verificação, exclusão, texto completo, hashes e congelamento: `PENDENTE` (itens B5 e B6).
- **Campos obrigatórios por documento:** `DOI`, periódico, data de publicação, URL da errata (para defeitos), data de acesso, forma de seleção e hash do texto extraído.
- **Exclusão obrigatória:** excluir qualquer DOI presente nas rodadas R3 a R6.
- **Conjunto de desenvolvimento (`5` defeitos + `10` controles):** utilizado apenas para calibrar rubrica, prompt, formato de saída e viabilidade de `κ`. Não ajusta limiares do gate.
- **Conjunto cego (`25` defeitos + `20` controles):** executado uma única vez, somente após o congelamento.
- **Divisão dos splits:** sorteio estratificado, com semente registrada.

### A3. Confiabilidade inter-avaliadores (pré-condição)
- **Métrica:** Kappa de Cohen com limiar **`κ >= 0,70`**, calculado sobre **todos** os achados `CONFIRMADO` emitidos.
- **Reporte paralelo obrigatório:** matriz `2×2`, concordância bruta (`%`) e AC1 de Gwet.
- **Consequência:** se `κ < 0,70`, a rodada recebe veredito **`INCONCLUSIVO`** (não gera `PASS` nem `FAIL`).

### A4. Gate primário (todos os pilares se aplicam ao conjunto cego)
- **Recall adjudicado** (`n = 25` defeitos cegos; exige localizar **e** demonstrar o erro):
  - **Critério:** pontual `>= 0,85` **E** limite inferior do IC 95% (Wilson, `z = 1,96`) `>= 0,70` (equivale a `>= 22/25`).
  - **Restrição:** calculado somente sobre os `25` defeitos pré-registrados. Erros fora da errata **não** alteram numerador nem denominador do recall.
- **Precisão adjudicada** (sobre `100%` dos `CONFIRMADO` emitidos no conjunto cego, sem exceção):
  - **Fórmula:** `(VP_gabarito + VP_fora_validados) / Total_CONFIRMADO`.
  - **Critério:** pontual `>= 0,70` **E** limite inferior do IC 95% (bootstrap por documento) `>= 0,50`.
  - O denominador é o total efetivamente emitido; não existe total esperado fixo.
  - **Regra de validação de erro fora da errata:** um erro fora da errata entra como `VP` somente se os dois avaliadores o validarem como erro demonstrável. Sugestão estilística ou pista fraca não conta. Discordâncias são desempatadas pelo usuário, em modo cego.
  - **Reporte obrigatório em paralelo:** a precisão estrita (`VP_gabarito / Total_CONFIRMADO`) é reportada obrigatoriamente ao lado, sem entrar no gate.
- **Especificidade** (`n = 20` controles cegos, por documento):
  - **Critério:** pontual `>= 0,90` **E** limite inferior do IC 95% (Wilson, `z = 1,96`) `>= 0,65` (equivale a `18/20`, tolerando até `2` documentos com `CONFIRMADO`).
  - *Alternativa mais rígida registrada, não adotada:* `>= 0,90` e `LB >= 0,70` (equivalente a `19/20`).
- **Métodos de IC:** Wilson (`z = 1,96`) para recall e especificidade; bootstrap por documento para precisão. Parâmetros do bootstrap: `PENDENTE` (item B7).

### A5. Regra de decisão (avaliar nesta ordem)
1. **`NOT_VERIFIED`:** menos de `25` defeitos cegos utilizáveis, ou menos de `20` controles cegos utilizáveis, ou falha técnica ou de schema. Definição de "utilizável": `PENDENTE` (item B1).
2. **`INCONCLUSIVO`:** `κ < 0,70`.
3. **`PASS`:** `κ >= 0,70` **E** os `3` pilares (recall, precisão e especificidade) passam, em valor pontual e em limite inferior.
4. **`FAIL`:** `κ >= 0,70` **E** pelo menos `1` pilar falha.

### A6. Métricas secundárias obrigatórias (reporte paralelo; não decidem o gate)
- Precisão estrita/pessimista (`VP_gabarito / Total_CONFIRMADO`).
- F1 adjudicado e F1 pessimista. Intervalo de confiança do F1: `PENDENTE` (item B3).
- Falsos positivos por documento (`FP / número de artigos`).
- Recall localizado (`bench.py`) versus recall adjudicado.
- Origem de cada FP: motor determinístico, julgamento livre do LLM ou erro de extração.

### A7. Braço de controle
- Mesmo executor, mesmos documentos, sem a skill, com a mesma adjudicação e as mesmas métricas reportadas.
- Papel no gate: `PENDENTE` (item B10).

### A8. Ajustes de regras e limiares
- Permitidos apenas com o conjunto de desenvolvimento.
- O conjunto cego é usado uma única vez, após congelamento. Qualquer mudança de regra depois de ver o conjunto cego invalida a medição.

### A9. Congelamento (`lock`)
- Somente após validar o fluxo e o `κ` no conjunto de desenvolvimento, e antes de qualquer execução no conjunto cego.
- Gerar SHA-256 de manifesto, divisão e protocolo.
- Status: `PENDENTE` (item B6).

### A10. Referência histórica
- As rodadas R3 a R6 e `benchmark/cases.json` servem apenas como referência histórica e não orientam ajustes antes da medição.

---

## Seção B — Itens `PENDENTE` (não preenchidos)

- **B1.** Definição de "utilizável" para `NOT_VERIFIED` (por exemplo, critérios de exclusão de documento e motivo registrado): `PENDENTE`.
- **B2.** Identificador exato e versão de Claude Haiku e GPT-OSS 120B, e forma de acesso (UI, API ou CLI). Informado pelo usuário; o Antigravity não verifica acesso neste ambiente: `PENDENTE`.
- **B3.** Intervalo de confiança do F1: `PENDENTE`.
- **B4.** Viabilidade de `κ >= 0,70` com Claude Haiku × GPT-OSS 120B no desenvolvimento: `PENDENTE` (depende da rodada de desenvolvimento). *Nota:* com `5` defeitos, o número de `CONFIRMADO` no desenvolvimento pode ser pequeno e o `κ` instável.
- **B5.** Verificação do corpus: exclusão de R3 a R6, máximo de `2` por periódico, texto completo acessível, ausência de errata nos controles, e declaração de como os documentos foram selecionados, inclusive se a skill ou outra ferramenta já foi executada neles ou se houve acesso aos achados: `PENDENTE`.
- **B6.** Congelamento com SHA-256 do manifesto, da divisão e do protocolo: `PENDENTE`.
- **B7.** Parâmetros do bootstrap da precisão (unidade = documento; número de reamostragens; semente; método do intervalo). Sugestão: `10.000` reamostragens, semente registrada, intervalo percentil: `PENDENTE` de confirmação.
- **B8.** Critério de correspondência entre `CONFIRMADO` e defeito do gabarito (sobreposição de linhas, seção, tabela ou figura; tolerância; tipo de erro): `PENDENTE`. Deve ser definido antes do desenvolvimento.
- **B9.** Arredondamento na comparação com o limite do gate. Sugestão: comparar valores sem arredondamento (com `22/25`, o LB é `0,7004` e passa por margem mínima): `PENDENTE` de confirmação.
- **B10.** Papel do braço de controle no gate. Sugestão: apenas comparativo, sem decidir o gate: `PENDENTE`.

---

## Seção C — Mudanças em relação à v0.1

- **Defeitos:** `25` cegos + `5` de desenvolvimento (antes `15 + 5`).
- **Controles:** `20` cegos + `10` de desenvolvimento (antes `15 + 15`).
- **Numerador da precisão:** erros reais válidos fora da errata entram como `VP`, se validados pelos dois avaliadores (substitui a regra da `v0.1`, que não os contava).
- **Recall e especificidade pontuais e pilares do gate:** fixados na Seção A4.
- **Unidade de controle:** documento.
- **Modelos dos avaliadores:** registrados na Seção A1 (antes sem modelo definido).
