"""Metricas oficiais de avaliacao: PR-AUC e ROC-AUC por paciente.

Regras do protocolo de avaliacao:
1. calcular PR-AUC e ROC-AUC dos escores diarios de **cada paciente**;
2. tirar a media de cada metrica entre os pacientes;
3. metrica final = media das duas medias.

Escore ausente (NaN) vai para o fim do ranking (recebe o menor escore valido do
paciente), porque o protocolo exige um escore para todo dia, inclusive os sem
dados. Paciente com uma unica classe nos rotulos nao tem AUC definida: a
metrica dele fica NaN e sai da media (o valor e reportado mesmo assim).

O teste deve ser usado uma unica vez, no final. A sequencia de teste da track 1
traz um dia extra no fim dos rotulos por erro dos organizadores; quem chama
esta funcao precisa remover esse dia antes.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score


@dataclass(frozen=True)
class ResultadoAvaliacao:
    """Resultado completo da avaliacao de uma track."""

    por_paciente: dict[str, dict[str, float | int]]
    media_pr_auc: float
    media_roc_auc: float
    metrica_final: float


def _sem_nulos(escores: np.ndarray) -> np.ndarray:
    """Troca escores ausentes pelo menor escore valido (vai para o fim do ranking)."""
    valores = np.asarray(escores, dtype="float64").copy()
    ausentes = ~np.isfinite(valores)
    if ausentes.any():
        validos = valores[~ausentes]
        if validos.size:
            # Uma folga relativa garante que o ausente fique estritamente abaixo
            # do menor escore valido, mesmo quando todos os validos empatam.
            folga = max(1e-12, float(np.ptp(validos)) * 1e-6)
            valores[ausentes] = float(validos.min()) - folga
        else:
            valores[ausentes] = 0.0
    return valores


def pr_auc(rotulos: np.ndarray, escores: np.ndarray) -> float:
    """Calcula a PR-AUC; devolve NaN quando falta uma das duas classes."""
    alvo = np.asarray(rotulos, dtype="int8")
    if alvo.size == 0 or alvo.min() == alvo.max():
        return float("nan")
    return float(average_precision_score(alvo, _sem_nulos(escores)))


def roc_auc(rotulos: np.ndarray, escores: np.ndarray) -> float:
    """Calcula a ROC-AUC; devolve NaN quando falta uma das duas classes."""
    alvo = np.asarray(rotulos, dtype="int8")
    if alvo.size == 0 or alvo.min() == alvo.max():
        return float("nan")
    return float(roc_auc_score(alvo, _sem_nulos(escores)))


def _media(valores: list[float]) -> float:
    """Media dos valores definidos; NaN quando nenhum paciente tem metrica."""
    definidos = np.array([valor for valor in valores if np.isfinite(valor)], dtype="float64")
    if definidos.size == 0:
        return float("nan")
    return float(definidos.mean())


def avaliar_por_paciente(
    tabela: pd.DataFrame,
    coluna_escore: str,
    coluna_rotulo: str = "recaida",
    coluna_paciente: str = "paciente",
) -> ResultadoAvaliacao:
    """Avalia os escores diarios de cada paciente e devolve as medias.

    Entradas: tabela diaria, nome da coluna de escore e nomes das colunas de
    rotulo e de paciente.
    Saidas: `ResultadoAvaliacao` com PR-AUC e ROC-AUC por paciente, a media de
    cada uma e a metrica final (media das duas medias).
    """
    if coluna_escore not in tabela.columns:
        raise KeyError(f"Coluna de escore ausente: {coluna_escore}")

    por_paciente: dict[str, dict[str, float | int]] = {}
    for paciente, grupo in tabela.groupby(coluna_paciente, sort=True):
        rotulos = grupo[coluna_rotulo].to_numpy()
        escores = grupo[coluna_escore].to_numpy()
        por_paciente[str(paciente)] = {
            "pr_auc": pr_auc(rotulos, escores),
            "roc_auc": roc_auc(rotulos, escores),
            "dias": len(grupo),
            "dias_recaida": int(np.asarray(rotulos, dtype="int8").sum()),
            "prevalencia": float(np.asarray(rotulos, dtype="float64").mean()),
        }

    media_pr = _media([item["pr_auc"] for item in por_paciente.values()])
    media_roc = _media([item["roc_auc"] for item in por_paciente.values()])
    return ResultadoAvaliacao(
        por_paciente=por_paciente,
        media_pr_auc=media_pr,
        media_roc_auc=media_roc,
        metrica_final=float((media_pr + media_roc) / 2.0),
    )


def tabela_do_resultado(resultado: ResultadoAvaliacao) -> pd.DataFrame:
    """Converte o resultado em uma tabela, uma linha por paciente."""
    linhas = [
        {"paciente": paciente, **valores} for paciente, valores in resultado.por_paciente.items()
    ]
    return pd.DataFrame(linhas)
