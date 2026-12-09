"""Tabela diaria unica: uma linha por (paciente, sequencia, dia).

As tabelas da limpeza sao por minuto (ou por janela de 5 min) e nao guardam
`paciente`, `divisao` ou `sequencia`; a ligacao existe so pelo caminho da pasta.
Este modulo resolve isso de uma vez: le uma sequencia, resume cada tabela por
`day_index` e junta tudo com os rotulos.

Regras de agregacao:
- colunas de contagem (`n_amostras`, `n_leituras`, `n_rr_validos`, ...) sao
  **somadas** no dia;
- demais colunas numericas (medias, desvios, normas, medidas de variabilidade)
  sao **mediadas** entre as janelas do dia;
- cada tabela ganha `n_janelas_<prefixo>`, que conta quantas janelas existiram
  naquele dia (0 quando o sinal nao tem dado);
- sono vira horas dormidas e numero de segmentos, por `start_date_index`;
- passos vira soma por `start_date_index`;
- nenhum dia e removido: dia sem sensor fica com as features vazias e
  `tem_dados = False`.

Nada aqui conhece caminhos do computador: as funcoes recebem `Path` prontos.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

import pandas as pd

# Colunas que fazem sentido somar no dia (as demais sao medidas e viram media).
COLUNAS_SOMA: Final = frozenset(
    {
        "n_amostras",
        "n_fora_limite",
        "n_na_faixa",
        "n_leituras",
        "n_invalidas",
        "n_rr_validos",
        "n_rr_invalidos",
    }
)

TABELAS_MINUTO: Final = (
    ("aceleracao", "aceleracao_1min.parquet"),
    ("giroscopio", "giroscopio_1min.parquet"),
    ("fc_1min", "frequencia_cardiaca_1min.parquet"),
    ("fc_5min", "frequencia_cardiaca_5min.parquet"),
)

COLUNAS_PASSOS: Final = ("totalSteps", "stepsWalking", "stepsRunning", "distance", "calories")

SEGUNDOS_POR_DIA: Final = 86_400.0
SEGUNDOS_POR_HORA: Final = 3_600.0


def arquivo_de_rotulos(pasta: Path, sequencia: str) -> Path:
    """Devolve o Parquet de rotulos da sequencia (teste tem arquivo proprio)."""
    return pasta / ("rotulos_teste.parquet" if sequencia.startswith("test_") else "rotulos.parquet")


def _resumir_tabela_minuto(arquivo: Path, prefixo: str) -> pd.DataFrame:
    """Resume uma tabela por minuto em uma linha por dia.

    Entradas: `arquivo` Parquet com `day_index` e as janelas; `prefixo` do nome.
    Saidas: DataFrame indexado por `day_index`, com `<prefixo>_<coluna>_<agg>`.
    """
    tabela = pd.read_parquet(arquivo)
    tabela = tabela.drop(columns=[c for c in ("minuto", "janela") if c in tabela.columns])
    numericas = [
        coluna for coluna in tabela.select_dtypes(include="number").columns if coluna != "day_index"
    ]
    agregacoes = {coluna: ("sum" if coluna in COLUNAS_SOMA else "mean") for coluna in numericas}
    diario = tabela.groupby("day_index", sort=True).agg(agregacoes)
    sufixos = {"sum": "soma", "mean": "media"}
    diario.columns = [
        f"{prefixo}_{coluna}_{sufixos[agregacoes[coluna]]}" for coluna in diario.columns
    ]
    diario[f"n_janelas_{prefixo}"] = tabela.groupby("day_index", sort=True).size()
    return diario


def _resumir_sono(arquivo: Path) -> pd.DataFrame:
    """Soma as horas dormidas por dia de inicio do sono.

    O sono que atravessa a meia-noite tem `end_time` menor que `start_time`; por
    isso a duracao usa o resto da divisao por 24 h.
    """
    sono = pd.read_parquet(arquivo)
    if sono.empty:
        return pd.DataFrame(columns=["sono_horas", "n_segmentos_sono"])
    inicio = pd.to_timedelta(sono["start_time"].astype(str))
    fim = pd.to_timedelta(sono["end_time"].astype(str))
    horas = ((fim - inicio).dt.total_seconds() % SEGUNDOS_POR_DIA) / SEGUNDOS_POR_HORA
    segmentos = pd.DataFrame(
        {"day_index": sono["start_date_index"].astype("int64"), "horas": horas.to_numpy()}
    )
    diario = segmentos.groupby("day_index", sort=True)["horas"].agg(["sum", "size"])
    diario.columns = ["sono_horas", "n_segmentos_sono"]
    return diario


def _resumir_passos(arquivo: Path) -> pd.DataFrame:
    """Soma passos, distancia e calorias por dia de inicio do registro."""
    passos = pd.read_parquet(arquivo)
    colunas = [coluna for coluna in COLUNAS_PASSOS if coluna in passos.columns]
    diario = passos.groupby("start_date_index", sort=True)[colunas].sum()
    diario.columns = [f"passos_{coluna}_soma" for coluna in diario.columns]
    diario["n_janelas_passos"] = passos.groupby("start_date_index", sort=True).size()
    diario.index.name = "day_index"
    return diario


def montar_tabela_sequencia(pasta: Path, paciente: str, sequencia: str) -> pd.DataFrame:
    """Monta a tabela diaria de uma sequencia processada.

    Entradas: `pasta` da sequencia, nome do paciente e nome da sequencia.
    Saidas: DataFrame com identificadores, rotulos, features diarias e contagens
    de janelas. Tabela ausente simplesmente nao entra (as colunas das outras
    ficam com NaN, e as contagens ficam em 0).
    """
    if not pasta.is_dir():
        raise FileNotFoundError(f"Sequencia nao encontrada: {pasta}")
    arquivo = arquivo_de_rotulos(pasta, sequencia)
    if not arquivo.is_file():
        raise FileNotFoundError(f"Rotulos nao encontrados em {pasta}")

    tabela = pd.read_parquet(arquivo)
    tabela.insert(0, "paciente", paciente)
    tabela.insert(1, "divisao", sequencia.split("_")[0])
    tabela.insert(2, "sequencia", sequencia)

    resumos: list[pd.DataFrame] = []
    for prefixo, nome in TABELAS_MINUTO:
        caminho = pasta / nome
        if caminho.is_file():
            resumos.append(_resumir_tabela_minuto(caminho, prefixo))
    if (pasta / "sono.parquet").is_file():
        resumos.append(_resumir_sono(pasta / "sono.parquet"))
    if (pasta / "passos.parquet").is_file():
        resumos.append(_resumir_passos(pasta / "passos.parquet"))

    for resumo in resumos:
        if resumo.empty:
            continue
        tabela = tabela.merge(resumo, left_on="day_index", right_index=True, how="left")

    # Tabela ausente nao gera coluna de contagem; criar com zero deixa o esquema
    # igual para todas as sequencias (e o notebook nao quebra ao comparar).
    for prefixo in [nome for nome, _ in TABELAS_MINUTO] + ["passos"]:
        coluna = f"n_janelas_{prefixo}"
        if coluna not in tabela.columns:
            tabela[coluna] = 0
    contagens = [coluna for coluna in tabela.columns if coluna.startswith("n_janelas_")]
    tabela[contagens] = tabela[contagens].fillna(0).astype("int32")
    return tabela


def montar_tabela_track(raiz_track: Path) -> pd.DataFrame:
    """Monta a tabela diaria de todas as sequencias de uma track.

    Entradas: `raiz_track` (a pasta `track<N>` da saida processada).
    Saidas: DataFrame unico, com uma linha por (paciente, sequencia, dia).
    """
    pacientes = sorted(
        (pasta for pasta in raiz_track.glob("P*") if pasta.is_dir()),
        key=lambda pasta: int(pasta.name[1:]) if pasta.name[1:].isdigit() else 0,
    )
    partes: list[pd.DataFrame] = []
    for pasta_paciente in pacientes:
        for pasta_sequencia in sorted(
            pasta for pasta in pasta_paciente.iterdir() if pasta.is_dir()
        ):
            if not any(
                (pasta_sequencia / nome).is_file()
                for nome in ("rotulos.parquet", "rotulos_teste.parquet")
            ):
                continue
            partes.append(
                montar_tabela_sequencia(pasta_sequencia, pasta_paciente.name, pasta_sequencia.name)
            )
    if not partes:
        raise FileNotFoundError(f"Nenhuma sequencia processada encontrada em {raiz_track}")
    return pd.concat(partes, ignore_index=True)


def colunas_de_features(tabela: pd.DataFrame) -> list[str]:
    """Lista as colunas de features (tudo que nao e identificador nem rotulo)."""
    identificadores = {"paciente", "divisao", "sequencia", "day_index", "recaida", "tem_dados"}
    return [
        coluna
        for coluna in tabela.columns
        if coluna not in identificadores and not coluna.startswith("origem")
    ]


def resumo_de_faltantes(tabela: pd.DataFrame) -> pd.Series:
    """Devolve a fracao de valores ausentes por coluna, em ordem decrescente."""
    faltantes = tabela.isna().mean().sort_values(ascending=False)
    return faltantes[faltantes > 0]
