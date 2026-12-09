"""Testes da tabela diaria e das metricas oficiais, com dados sinteticos."""

from __future__ import annotations

from datetime import time

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from eprevention.avaliacao.metricas import avaliar_por_paciente, pr_auc, roc_auc
from eprevention.treino.base_diaria import montar_tabela_sequencia


def _escrever(caminho, dados) -> None:
    """Grava um Parquet sintetico a partir de um dicionario de colunas."""
    pq.write_table(pa.table(dados), caminho)


@pytest.fixture
def sequencia_sintetica(tmp_path):
    """Monta uma sequencia com dois dias, uma tabela de cada tipo."""
    pasta = tmp_path / "P1" / "train_0"
    pasta.mkdir(parents=True)
    _escrever(
        pasta / "rotulos.parquet",
        {
            "day_index": pa.array([0, 1], pa.int32()),
            "recaida": pa.array([0, 1], pa.int8()),
            "tem_dados": pa.array([True, False]),
            "origem": pa.array(["anotacoes", "anotacoes"]),
        },
    )
    _escrever(
        pasta / "aceleracao_1min.parquet",
        {
            "day_index": pa.array([0, 0, 1], pa.int32()),
            "minuto": pa.array([0, 1, 0], pa.int16()),
            "x_media": pa.array([1.0, 3.0, 5.0]),
            "norma_media": pa.array([2.0, 4.0, 6.0]),
            "n_amostras": pa.array([10, 30, 5], pa.int16()),
        },
    )
    _escrever(
        pasta / "sono.parquet",
        {
            "start_time": pa.array([time(22, 0)], pa.time64("us")),
            "end_time": pa.array([time(2, 0)], pa.time64("us")),
            "start_date_index": pa.array([0], pa.int64()),
            "end_date_index": pa.array([1], pa.int64()),
        },
    )
    _escrever(
        pasta / "passos.parquet",
        {
            "totalSteps": pa.array([10, 20], pa.int16()),
            "distance": pa.array([7.0, 14.0]),
            "start_date_index": pa.array([0, 0], pa.int64()),
            "end_date_index": pa.array([0, 0], pa.int64()),
        },
    )
    return pasta


def test_tabela_diaria_soma_contagens_e_media_medidas(sequencia_sintetica):
    tabela = montar_tabela_sequencia(sequencia_sintetica, "P1", "train_0")

    assert list(tabela["paciente"]) == ["P1", "P1"]
    assert list(tabela["divisao"]) == ["train", "train"]
    assert list(tabela["sequencia"]) == ["train_0", "train_0"]

    assert tabela.loc[0, "aceleracao_norma_media_media"] == pytest.approx(3.0)
    assert tabela.loc[0, "aceleracao_n_amostras_soma"] == 40
    assert tabela.loc[0, "n_janelas_aceleracao"] == 2
    assert tabela.loc[1, "n_janelas_aceleracao"] == 1

    # Sono que atravessa a meia-noite: 22h -> 2h = 4 horas.
    assert tabela.loc[0, "sono_horas"] == pytest.approx(4.0)
    assert tabela.loc[0, "n_segmentos_sono"] == 1

    assert tabela.loc[0, "passos_totalSteps_soma"] == 30
    assert tabela.loc[0, "n_janelas_passos"] == 2

    # Tabela ausente nao quebra a montagem: a contagem fica em zero.
    assert tabela.loc[0, "n_janelas_fc_1min"] == 0
    assert not tabela.loc[1, "tem_dados"]


def test_tabela_diaria_exige_arquivo_de_rotulos(tmp_path):
    pasta = tmp_path / "P1" / "train_0"
    pasta.mkdir(parents=True)

    with pytest.raises(FileNotFoundError):
        montar_tabela_sequencia(pasta, "P1", "train_0")


def test_metricas_com_separacao_perfeita():
    rotulos = np.array([0, 0, 1, 1])
    escores = np.array([0.1, 0.2, 0.8, 0.9])

    assert pr_auc(rotulos, escores) == pytest.approx(1.0)
    assert roc_auc(rotulos, escores) == pytest.approx(1.0)


def test_metricas_indefinidas_com_uma_unica_classe():
    rotulos = np.zeros(4, dtype="int8")

    assert np.isnan(pr_auc(rotulos, np.arange(4)))
    assert np.isnan(roc_auc(rotulos, np.arange(4)))


def test_escore_ausente_vai_para_o_fim_do_ranking():
    rotulos = np.array([0, 1])
    escores = np.array([np.nan, 1.0])

    assert pr_auc(rotulos, escores) == pytest.approx(1.0)
    assert roc_auc(rotulos, escores) == pytest.approx(1.0)


def test_avaliacao_por_paciente_faz_media_das_medias():
    tabela = pd.DataFrame(
        {
            "paciente": ["P1"] * 4 + ["P2"] * 3 + ["P3"] * 2,
            "recaida": [0, 0, 1, 1, 0, 1, 1, 0, 0],
            "escore": [0.1, 0.2, 0.8, 0.9, 0.5, 0.6, 0.9, 0.1, 0.2],
        }
    )

    resultado = avaliar_por_paciente(tabela, "escore")

    assert resultado.por_paciente["P1"]["pr_auc"] == pytest.approx(1.0)
    assert resultado.por_paciente["P2"]["prevalencia"] == pytest.approx(2 / 3)
    # Paciente com uma unica classe fica sem metrica e sai da media.
    assert np.isnan(resultado.por_paciente["P3"]["pr_auc"])
    assert resultado.media_pr_auc > 0.9
    assert resultado.metrica_final == pytest.approx(
        (resultado.media_pr_auc + resultado.media_roc_auc) / 2.0
    )
