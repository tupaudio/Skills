# Referências Independentes — Camada C (v0.10-C2)

| operação | grandeza | referência | concordância 1e-9 | positivo (negativo = arredondamento a 3 casas, ou 3 algarismos significativos) |
| --- | --- | --- | --- | --- |
| `t_test_independent` | p bicaudal | `scipy.stats.ttest_ind(a, b, equal_var=False)` | `|p_motor - p_ref| <= 1e-9` | `reported_p = p_ref + 0,05`, limitado a `[0, 1]` |
| `t_test_paired` | p bicaudal | `scipy.stats.ttest_rel(a, b)` | idem | idem |
| `plug_in` | valor | aritmética do gerador (expressão e valor construídos juntos, sem parser) | erro relativo `<= 1e-9` | `reported_value = v_ref * 1,10` |
| `formula` | resíduo de `f(x*)` | gerador fixa `x*` e monta a equação; resíduo por aritmética | resíduo absoluto `<= 1e-9` | `x` reportado = `x* * 1,10` |
| `propagate_gum` | `u_c = sqrt(sum(c_i u_i)^2)` | `numpy`, coeficientes do gerador | erro relativo `<= 1e-9` | `reported_uncertainty = u_ref * 1,10` |
| `check_quantity_consistency` | desvio relativo máximo entre observações | `numpy`; decisão pelo limiar de 0,5% da regra do protocolo (DECLARADO: operação reimplementa a regra) | desvio `<= 1e-9` | uma observação com desvio de 2%; negativo: desvio `<= 0,1%` |
| `sample_vs_reported` | média e DP amostral | `numpy.mean` e `numpy.std(ddof=1)`; decisão pela regra de 2% e 1e-4 (DECLARADO: reimplementa a regra) | média e DP `<= 1e-9` | média reportada = `média * 1,10` |
