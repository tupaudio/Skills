# Protocolo de Medição: Piloto Exploratório de Especificidade (v0.5)

Status: entradas congeladas após SHA-256 (ver congelamento_piloto_v05.txt). Execução ainda não iniciada.

A1. Tipo: piloto exploratório. Sem PASS/FAIL, sem limiar de decisão, sem gate. Resultados descritivos com intervalo de confiança.

A2. Desfecho principal: especificidade = controles sem nenhum CONFIRMADO ÷ total de controles. IC de Wilson 95% (z = 1,96). Sem recall nem precisão com gate.

A3. Defeitos (D01 a D30): fora da métrica e fora deste congelamento.

A4. Atores (declarados pelo pesquisador, não verificados pelo Antigravity): executor Gemini 4 neon (Google); avaliador 1 claude-sonnet-5-5 (nome na UI: Claude Sonnet 5.5; Anthropic); avaliador 2 gpt-oss-120b (OpenAI), via UI. Famílias distintas entre si e do executor. Desempate: pesquisador, em modo cego.

A5. Isolamento: cada avaliador é instância separada e recebe apenas o trecho localizado, o achado e a rubrica cega. Não recebe o modelo executor, o braço, o documento completo nem a saída do outro avaliador.

A6. Adjudicação: todo CONFIRMADO emitido em controle é classificado pelos dois avaliadores como (i) erro real não listado, que sai do denominador e é reportado à parte com DOI, ou (ii) falso positivo, que entra no numerador. Concordância descritiva: κ de Cohen, matriz 2×2 e AC1 de Gwet. Sem limiar.

A7. Controles (20), listados em manifesto_piloto_v05.csv: CTL01, CTL02, CTL08 a CTL12, CTL15 a CTL27. Critérios: publicado até 31/12/2024; sem errata, correção ou retratação (Crossref sem updated-by de correção e sem aviso de correção no texto); JATS acessível; body com seção de métodos e seção de resultados. Reserva: C31 (10.3390/ma17133138), fora da amostra. Excluídos em excluidos_v05.csv: CTL03, CTL04, CTL06 (periodico_excedido); CTL05, CTL07, CTL13, CTL14 (texto_incompleto).

A8. Método de seleção:
- 13 mantidos (CTL01, CTL02, CTL08 a CTL12, CTL15 a CTL20): obtidos do pool_substitutos_v3.md. Consulta da busca original: não registrado. Limitação declarada pelo pesquisador.
- 7 substitutos (CTL21 a CTL27): busca NCBI esearch db=pmc, consulta ("open access"[filter] AND "2022/01/01"[PDAT] : "2024/12/31"[PDAT] AND "journal article"[PT]), executada em 2026-11-29. Foram avaliados 19 candidatos na ordem retornada pela busca (ordenação padrão do NCBI, sem regra adicional). Limite de 2 por periódico aplicado na ordem. Motivos em substitutos_candidatos_v05.csv.
- Não houve sorteio. A lista foi definida pelo pesquisador segundo este procedimento.

A9. Substituição: a amostra anterior (C01 a C31 em auditoria_b5.json) não é usada no piloto. Motivos: limite de 2 por periódico (International Journal of Colorectal Disease, 7 candidatos) e texto incompleto. A substituição foi feita antes de qualquer execução da skill. Registro em amostra_anterior_v05.csv.

A10. Declaração de não uso prévio (do pesquisador, não verificada pelo Antigravity): os controles não foram usados em nenhum estudo ou treinamento de IA pelo pesquisador, nem em execução da skill, calibração de rubrica ou ajuste de prompt.

A11. Pipeline de texto: fonte única JATS (Europe PMC fullTextXML; se falhar, NCBI efetch db=pmc, rettype=xml; máximo 3 requisições por segundo). Sem HTML. Não contornar 403 nem captcha. XML bruto preservado com SHA-256. Segmentação por bloco com prefixos T, P, F, TB, EQ, S. Remoções determinísticas apenas de (1) linhas P iguais a "A Correction to this paper has been published: <DOI>" e (2) elementos related-article cujo conteúdo seja somente um DOI, registradas em removal_log.csv. Alertas de "Correction" e "revised" são registrados, não removidos à mão.

A12. Janela de correspondência (B8): 10 blocos para texto e 30 para tabela, figura ou equação. Sensibilidade descritiva em caracteres. Sem efeito no desfecho.

A13. Limitações: ausência de errata não prova ausência de erro. A especificidade mede falsos positivos em documentos sem erro identificado. Controles publicados até 2024 podem estar nos dados de treinamento dos modelos, o que tende a elevar a especificidade. 9 de 19 candidatos foram excluídos por texto incompleto na busca de substitutos (possível viés de seleção, não verificado). Com 20 documentos, o IC é largo e os resultados não se generalizam. Os defeitos não são medidos. Identidades e declarações do pesquisador não foram verificadas pelo Antigravity.

Seção C (mudanças em relação à v0.4): gate removido; tipo passa a piloto exploratório; desfecho passa a ser especificidade; controles substituídos pelo pool verificado de 20; defeitos saem da métrica; avaliadores declarados.
