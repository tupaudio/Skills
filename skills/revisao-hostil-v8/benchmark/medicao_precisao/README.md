# Dados da medição de comportamento

Esta pasta contém protocolos, adendos, congelamentos, scripts e CSVs de manifesto, exclusão, amostra e lote, sem texto de artigo.

**Fora do repositório (ignorados pelo `.gitignore`):** textos completos de artigos (`textos*/`, `controles_v05/`, `diagnostico_b5/`, `raw/`), respostas brutas de modelos de linguagem (`extracoes_v08/`, `saidas_*/`, `sanidade_*/`) e os catálogos `openrouter_models_v09.json` e `auditoria_b5.json`.

**Como verificar os hashes:** os protocolos e congelamentos citam o SHA-256 dos arquivos ignorados. Para refazer a verificação, é preciso a cópia local desses diretórios, guardada fora do repositório. Quem clonar o repositório consegue ler os protocolos e os resultados em CSV, mas não consegue reproduzir os hashes dos textos.

**Pendências conhecidas:** o `SHA256SUMS` da raiz da skill está desatualizado em relação ao `SKILL.md` e será regenerado antes da tag `v8.1.0`.

**Medição com LLM:** encerrada por limitação de cobertura (ADENDO v0.8-B e v0.9.2-B). Nenhum resultado desta pasta é apresentado como precisão ou recall do sistema.

**Camada C (v0.10-C4):** mede o comportamento dos motores sobre casos construídos, não a precisão do sistema sobre artigos reais. A operação `formula` teve a definição alterada após observação; a ressalva está no adendo correspondente.
