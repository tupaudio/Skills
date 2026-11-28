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
- **Limite de sensibilidade em `reported_p`:** a tolerância absoluta fixa (`0.01`) em `t_test_independent` pode deixar passar diferenças que cruzam `alpha = 0.05` (caso `F07`: `p` calculado `~0.0558` não significativo vs `reported_p = 0.046` significativo, sem achado porque `|0.0558 - 0.046| <= 0.01`) e diferenças relativas grandes em p-valores pequenos (caso `F06`).
- **Outras fronteiras registradas:** `F01` (limite de sensibilidade de 2% em `plug_in`), `F02` (empate simétrico `NAO_VERIFICADO`), `F03` (`sample_too_small` com `N < 10`), `F04` (`undefined_zero_variance` com `reported_p` gerando `NAO_VERIFICADO`/`PARCIAL`) e `F05` (registra limitação conhecida — não comportamento desejado — de dependência de ordem nos sufixos `#1`/`#2` em `graph.nodes` no ramo assimétrico).
