# Protocolo de Medição: Camada C, falsos positivos em casos negativos sintéticos, por motor (v0.10-C2)

Status: rascunho aprovado pelo pesquisador, não congelado para execução. Lista de casos, geração e execução de motores não iniciadas. Nenhuma chamada à API. Nenhum LLM participa.

C1. Tipo. Teste de comportamento dos motores determinísticos sobre casos construídos. Não mede especificidade de artigos. Não mede detecção de erros reais.

C2. Desfecho principal. Por operação O: taxa de falso positivo = casos negativos com status de discrepância ÷ casos negativos válidos. Erros de execução ficam fora do denominador e são reportados à parte. IC de Wilson 95% (z = 1,96). Sem limiar e sem gate.

C3. Definições.
- Caso negativo: entrada em que uma referência independente, fixada antes da execução, produz o valor reportado dentro da precisão declarada (arredondamento ao número de casas do valor reportado).
- Caso positivo de controle: valor reportado deliberadamente errado em margem superior a 10%. Serve para verificar que o motor consegue disparar. A taxa de detecção nesses casos é reportada como sanidade de sensibilidade, não como métrica de gate. Emenda E2: a margem de 10% não se aplica a t_test_independent e t_test_paired; o positivo desloca reported_p em 0,05 absoluto, acima do limite de 0,01 do motor.
- Casos de limite: pares já documentados (F06 e F07 de tests/validacao_pratica). Ficam fora das taxas e entram como limitação.

C4. Escopo (7 operações, aprovadas). t_test_independent e t_test_paired (reported_p); plug_in (reported_value); formula; propagate_gum (reported_uncertainty); check_quantity_consistency; sample_vs_reported. As demais operações do payload_schema_v08.json ficam fora desta versão. Emenda E3: declara-se que check_quantity_consistency e sample_vs_reported reimplementam a regra de decisão; a taxa dessas duas mede o cálculo numérico e a aplicação da regra, não sua validade.

C5. Lote: gerado antes de qualquer execução de motor, com valores esperados vindos só de REFERENCIAS_v10C.md. N = 20 negativos e 5 positivos por operação, semente 20261202, 175 casos. Arquivo lote_v10C.csv com SHA-256 gravado.

C6. Concordância: antes da execução do lote, o motor e a referência são comparados em um conjunto separado de valores de controle, com semente 20261203. Critério: concordância da tabela de REFERENCIAS_v10C.md em todas as operações. Divergência interrompe a camada e exige nova versão. Esse teste executa o motor, e só pode ser rodado após autorização do pesquisador.

C7. Execução. Motores Python no HEAD 3f0b8d0, pelas funções públicas de scripts/engines, com parâmetros padrão. Sem eval nem exec. Sem sobrescrever tolerâncias.

C8. Relação com tests/validacao_pratica. A suíte (559 testes) já verifica motores contra fixtures com resultado esperado. A Camada C não a repete. Acrescenta: (a) taxa por operação sobre um lote maior e pré-registrado; (b) IC para essa taxa; (c) positivos de controle, para mostrar que os motores disparam; (d) referência independente gerada fora do código do motor. Ganho modesto: consolidação mensurável do comportamento já testado.

C9. Expectativa declarada. Para operações com tolerância fixa (reported_p, reported_uncertainty), a taxa de FP tende a zero por construção, porque a tolerância é a própria regra. O resultado informativo é a sensibilidade nos limites, não a taxa de FP. Essa taxa não deve ser apresentada como precisão do sistema. Emenda E3: declara-se que check_quantity_consistency e sample_vs_reported reimplementam a regra de decisão; a taxa dessas duas mede o cálculo numérico e a aplicação da regra, não sua validade.

C10. Limitações.
- Casos construídos, não artigos. A referência é aritmética, não erro real.
- Tolerância absoluta fixa de 0,01 em reported_p, registrada na v8.1.0.
- A taxa depende da distribuição dos casos gerados.
- Não avalia extração de texto nem o papel do LLM no pipeline.
- Concordância entre motor e referência é pré-requisito (C6), não prova de correção.

C11. Contrato verificado: os campos de cada operação foram conferidos contra payload_schema_v08.json e a assinatura pública, em leitura apenas (contratos_v10C2.csv).
