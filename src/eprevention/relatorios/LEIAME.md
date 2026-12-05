# src/eprevention/relatorios/

Codigo que grava resultados: pasta da execucao em
`resultados/execucoes/<AAAAMMDD-HHMMSS>_<nome>/`, com copia da configuracao,
semente, hash do codigo, metricas e logs, alem de tabelas e figuras.

**O que NUNCA deve entrar aqui:** sobrescrever uma execucao anterior, gravar
resultados por paciente no repositorio e gravar dados brutos.
