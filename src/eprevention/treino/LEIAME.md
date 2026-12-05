# src/eprevention/treino/

Codigo de treino dos modelos de deteccao de anomalia personalizados por paciente,
usando apenas a divisao `train_N` (sem nenhum rotulo de recaida). Todo modelo
precisa treinar em CPU, com semente fixa registrada.

**O que NUNCA deve entrar aqui:** rotulos de recaida da validacao ou do teste
usados no treino, ajuste de normalizador com dados de validacao e pesos de
modelos treinados (ficam em `resultados/`, fora do Git).
