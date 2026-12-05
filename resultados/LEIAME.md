# resultados/

Saidas das execucoes do projeto. `execucoes/` guarda uma pasta por rodada, com
nome `AAAAMMDD-HHMMSS_nome-da-tarefa`, contendo copia da configuracao, semente,
hash do codigo, metricas e logs. Nada e sobrescrito: cada rodada nova ganha uma
pasta nova. `publicavel/` e a unica parte que pode ir para o Git, e apenas com o
que o usuario liberar de proposito (tabelas de metricas agregadas e figuras).

**O que NUNCA deve entrar aqui:** previsoes por dia ou por paciente, pesos de
modelos, dados brutos e tabelas demograficas ou clinicas.
