# src/eprevention/

Codigo do projeto, dividido por etapa do trabalho:

- `limpeza/` - leitura dos arquivos brutos, reducao e gravacao em Parquet.
- `treino/` - tabela diaria e treino dos modelos de deteccao de anomalia.
- `avaliacao/` - metricas oficiais (PR-AUC e ROC-AUC por paciente).
- `relatorios/` - gravacao de resultados, tabelas e figuras.
- `utilitarios/` - caminhos do computador (`.env`) e parametros gerais (YAML).
- `cli.py` - comandos `eprevention limpar`, `treinar`, `avaliar` e
  `verificar-caminhos`.
