# documentacao/protocolo_avaliacao.md

Regras de avaliacao do projeto. Elas valem para todas as tracks e nao podem ser
mudadas no meio do caminho para "melhorar" um resultado.

## 1. Divisao dos dados

- A divisao e sempre **por paciente e por sequencia** (`train_N`, `val_N`,
  `test_N`), como vem da base. Nunca se divide aleatoriamente por dia.
- Motivo: dias do mesmo paciente sao muito parecidos entre si. Se dias do mesmo
  paciente aparecerem no treino e no teste, o modelo "reconhece a pessoa" em vez
  de detectar a anomalia, e o resultado fica inflado.
- Nenhum paciente aparece em mais de uma divisao.

## 2. Uso dos rotulos

- O treino e **nao supervisionado**: nao existe dia de recaida no treino.
- Os rotulos de recaida da validacao e do teste servem **somente para avaliar**.
  Nunca entram como entrada do modelo nem no ajuste de normalizadores.
- A validacao pode ser usada para escolher modelo e hiperparametros.
- O **teste e usado uma unica vez, no final**. Depois disso, nenhuma decisao do
  projeto pode ser tomada olhando o resultado de teste.
- Qualquer experimento que use rotulos de validacao para treinar (supervisionado
  ou semissupervisionado) so acontece com aprovacao explicita do usuario e e
  relatado **separado** dos resultados oficiais.

## 3. Normalizacao e vazamento de dados

- Normalizadores, escaladores e qualquer estatistica de ajuste usam **somente os
  dados de treino**.
- Testes automatizados devem verificar que nao ha vazamento (por exemplo, que a
  media usada no teste veio so do treino).

## 4. Metrica oficial

1. Para cada paciente, calcular a **PR-AUC** e a **ROC-AUC** dos escores diarios.
2. Tirar a media de cada metrica entre os pacientes da track.
3. A metrica final e a media das duas medias: `(media_PR_AUC + media_ROC_AUC) / 2`.

Regras complementares:

- Relatar sempre **tambem os valores por paciente**, para mostrar a variacao.
- Dias sem dados tambem precisam de um escore; o protocolo nao permite descartar
  esses dias da avaliacao.
- A sequencia de teste da track 1 traz, por erro dos organizadores, **um dia
  extra no final** dos rotulos; ele e ignorado na avaliacao, sem alterar arquivo.

## 5. Metas de referencia (validacao, segundo o README oficial)

| Track | Cenario | PR-AUC | ROC-AUC | Media |
| --- | --- | --- | --- | --- |
| 1 | acaso | 0,326 | 0,500 | 0,413 |
| 1 | baseline dos organizadores | 0,472 | 0,614 | 0,543 |
| 2 | acaso | 0,349 | 0,500 | 0,424 |
| 2 | baseline dos organizadores | 0,452 | 0,594 | 0,522 |

- A primeira meta do projeto e **reproduzir o baseline**.
- Toda melhoria precisa ser comparada com o acaso e com o baseline, mostrando a
  diferenca e a variacao entre pacientes. Sem isso, nao se declara melhoria.

## 6. Citacao obrigatoria

Toda publicacao que use a base deve citar: Zlatintsi et al., *E-Prevention:
Advanced Support System for Monitoring and Relapse Prevention in Patients with
Psychotic Disorders Analyzing Long-Term Multimodal Data from Wearables and Video
Captures*, Sensors, 2022, 22, 7544.
