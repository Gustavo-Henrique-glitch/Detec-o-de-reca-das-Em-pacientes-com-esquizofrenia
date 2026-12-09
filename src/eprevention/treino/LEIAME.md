# src/eprevention/treino/

Codigo de treino dos modelos de deteccao de anomalia personalizados por paciente,
usando apenas a divisao `train_N` (sem nenhum rotulo de recaida). Todo modelo
precisa treinar em CPU, com semente fixa registrada.

- `base_diaria.py` - monta a tabela diaria unica (uma linha por paciente,
  sequencia e dia) com as features de aceleracao, giroscopio, frequencia
  cardiaca, sono e passos.
