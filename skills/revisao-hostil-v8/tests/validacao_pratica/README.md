# Validação Prática — Suíte de Regressão

- **Finalidade:** regressão do uso real dos motores determinísticos da `revisao-hostil-v8`.
- **Escopo metodológico:** esta suíte **não mede precisão nem recall** e não estabelece taxa de detecção generalizável sobre manuscritos reais.
- **Dados:** todos os casos em `fixtures_validacao.json` são **100% fictícios**, independentes de sistema operacional e de ordem de dicionário.

## Comparação com valor reportado e tolerâncias (conforme o código)

| Operação | Compara com valor reportado? | Tolerância |
| :--- | :--- | :--- |
| `plug_in` | Sim (`reported_value`) | 2% relativo ou `1e-6` absoluto |
| `t_test_independent` | Sim (`reported_p`) | `0.01` absoluto (fixo) |
| `propagate_gum` | Sim (`reported_uncertainty`) | 5% relativo |
| `check_quantity_consistency` | Sim (entre observações cruzadas) | 0,5% relativo ou `1e-4` absoluto |
| `convert_unit` | Não | — |
| `confidence_interval` | Não | — |
| `statistical_power` | Não | — |
| `pvalue_distribution_screen` | Não | — |

- Nas operações que **não comparam** com valor reportado (`convert_unit`, `confidence_interval`, `statistical_power`, `pvalue_distribution_screen`), os casos `V02`, `V07` e `V08` ficam no grupo `referencia`: a comparação com o valor do manuscrito é feita por quem lê a saída do motor.
- **Limitações conhecidas em `reported_p` (não comportamento desejado):**
  - **F07 (registra limitação conhecida):** em `t_test_independent` e `t_test_paired`, a tolerância absoluta fixa de 0,01 deixa passar diferença que cruza alpha = 0,05. O p calculado (~0,0558) não é significativo, o `reported_p` informado (0,046) é, e o motor retorna `ok` sem achado. O comportamento desejado é coberto pelo teste `xfail` `test_limitacao_conhecida_f07_reported_p_cruza_alpha`.
  - **F06 (registra limitação conhecida, sem `xfail`):** diferença relativa grande entre p-valores pequenos (0,00155 calculado vs 0,009 informado) passa sem achado pela mesma tolerância absoluta. A política da 8.1.0 é apenas documentar. Não há `xfail` para F06 porque o critério de correção ainda não foi definido. O critério será definido na 8.1.1, junto com F07, e validado em casos novos.
- **Outras fronteiras registradas:** `F01` (limite de sensibilidade de 2% em `plug_in`), `F02` (empate simétrico `NAO_VERIFICADO`), `F03` (`sample_too_small` com `N < 10`), `F04` (`undefined_zero_variance` com `reported_p` gerando `NAO_VERIFICADO`/`PARCIAL`) e `F05` (registra limitação conhecida — não comportamento desejado — de dependência de ordem nos sufixos `#1`/`#2` em `graph.nodes` no ramo assimétrico).
