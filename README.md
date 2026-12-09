# eprevention-recaida

Projeto de pesquisa (PIBIC, UNICAP) sobre deteccao de recaida em transtornos do
espectro psicotico a partir de dados de smartwatch da base e-Prevention
(Signal Processing Grand Challenge, ICASSP 2024, tracks 1 e 2).

**Em construcao.** O guia completo (como obter a base, como criar o `.env` e como
rodar cada etapa) sera escrito no final do projeto.

Este repositorio contem apenas codigo. A base e-Prevention **nao e distribuida
aqui**: a licenca dela proibe redistribuir o dataset ou versoes modificadas. Os
caminhos dos dados ficam no arquivo `.env` de cada computador, que nunca vai
para o Git.

## Como rodar

```bash
uv sync                  # cria o .venv com as dependencias (PyTorch de CPU)
cp .env.exemplo .env     # preencha os caminhos dos dados
uv run eprevention verificar-caminhos
make testar              # testes com dados sinteticos
```

## Organizacao

| Pasta | Conteudo |
| --- | --- |
| `src/eprevention/limpeza/` | leitura dos brutos, reducao e gravacao em Parquet |
| `src/eprevention/treino/` | tabela diaria e modelos de anomalia por paciente |
| `src/eprevention/avaliacao/` | PR-AUC e ROC-AUC por paciente |
| `scripts/` | pontos de entrada de linha de comando |
| `notebooks/` | explicacao passo a passo do pipeline |
| `configuracoes/` | parametros gerais em YAML |
| `testes/` | testes com dados sinteticos |

## Citacao

Zlatintsi et al., *E-Prevention: Advanced Support System for Monitoring and
Relapse Prevention in Patients with Psychotic Disorders Analyzing Long-Term
Multimodal Data from Wearables and Video Captures*, Sensors, 2022, 22, 7544.
