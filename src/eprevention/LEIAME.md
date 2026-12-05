# src/eprevention/

Codigo do projeto. O pacote e dividido por etapa do trabalho:

- `limpeza/` - leitura dos arquivos brutos, reducao e gravacao em Parquet.
- `treino/` - treino dos modelos de deteccao de anomalia por paciente.
- `avaliacao/` - metricas e protocolo de avaliacao.
- `relatorios/` - gravacao de resultados, tabelas e figuras.
- `utilitarios/` - caminhos do computador (`.env`) e parametros gerais (YAML).
- `cli.py` - comandos `eprevention limpar`, `treinar`, `avaliar` e
  `verificar-caminhos`.

**O que NUNCA deve entrar aqui:** caminhos do computador, dados de pacientes,
pesos de modelos, resultados de execucao e codigo com idioma misturado.
