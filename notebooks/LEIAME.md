# notebooks/

Notebooks que explicam e chamam o pacote `eprevention`. Eles nao substituem o
pipeline: a limpeza continua em `src/eprevention/limpeza/`, rodando pelo CLI.

| Notebook | O que mostra | Precisa dos dados processados? |
| --- | --- | --- |
| `01_visao_geral_dados.ipynb` | abre uma sequencia real, lista as 7 tabelas, conta dias e recaidas, plota a norma da aceleracao | sim |
| `02_limpeza_passo_a_passo.ipynb` | roda `resumir_sinal` e `resumir_frequencia_cardiaca` em dados sinteticos e explica cada coluna | nao |
| `03_features_diarias.ipynb` | monta a tabela diaria unica com `montar_tabela_track` e mostra faltantes | sim |
| `04_anomalias_primeiro_modelo.ipynb` | z-score robusto por paciente (so treino) + PR-AUC/ROC-AUC na validacao | sim |

## Como abrir

```bash
uv run jupyter lab notebooks/
```

Rode o comando na raiz do projeto: `caminhos` le o `.env` a partir da pasta
atual. Os notebooks sao salvos sem saidas.
