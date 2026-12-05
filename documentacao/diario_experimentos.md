# documentacao/diario_experimentos.md

Diario de todas as execucoes do projeto, da mais antiga para a mais nova. Serve
para responder "o que ja foi tentado e o que deu". Cada entrada e copiada para a
pasta da execucao em `resultados/execucoes/`.

## Modelo de registro

```
## AAAA-MM-DD HH:MM - nome-curto-da-execucao

- **Track:** 1 ou 2
- **Objetivo:** o que esta rodada tentou responder.
- **Configuracao:** arquivo usado (copia em resultados/execucoes/<pasta>/) e os
  parametros que mudaram em relacao a rodada anterior.
- **Semente aleatoria:** numero usado (fica registrado no mesmo lugar).
- **Codigo:** hash do commit (`git rev-parse HEAD`) no momento da execucao.
- **Dados:** versao dos dados processados usada (pasta e data de geracao).
- **Comando:** linha de comando executada.
- **Resultado:** PR-AUC e ROC-AUC medias, media das duas e os valores por paciente.
- **Comparacao:** diferenca em relacao ao acaso e ao baseline.
- **Conclusao:** o que se aprendeu, incluindo resultados negativos.
- **Proximo passo:** o que fazer com isso.
```

## Regras do diario

- Registrar tambem o que deu errado; resultado negativo e resultado.
- Nunca reescrever uma entrada antiga: corrigir com uma entrada nova.
- Nao colar dados de pacientes, apenas numeros agregados.
- Nao usar o conjunto de teste para escolher nada; se foi usado, dizer
  explicitamente que a avaliacao de teste foi consumida.
