"""Resumo da frequencia cardiaca em janelas de 1 e de 5 minutos.

O arquivo `hrm.parquet` e lido uma unica vez e alimenta as duas tabelas:
- `frequencia_cardiaca_1min`: estatisticas simples da frequencia cardiaca e
  contagem de leituras de RR invalidas;
- `frequencia_cardiaca_5min`: medidas de variabilidade (RR medio, SDNN, RMSSD,
  pNN50) e potencia de alta frequencia por Lomb-Scargle.

Duas potencias sao guardadas de proposito:
- `hf_potencia`: faixa fisica de 0,15 a 0,4 Hz, tempo em segundos;
- `lomb_oficial`: repete a conta do baseline oficial (extract_features.py),
  que usa o indice da amostra como tempo e a faixa 0,15*pi/2 a 0,4*pi/2.
Nenhum valor e imputado: janela com poucos RR validos fica com metricas nulas
e as contagens preenchidas.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pyarrow as pa
from scipy.signal import lombscargle

from eprevention.limpeza.comum import (
    TAMANHO_LOTE_PADRAO,
    chave_da_janela,
    ler_lotes,
    limites_das_janelas,
    segundos_do_dia,
)

COLUNAS_DE_ENTRADA = ["day_index", "time", "heartRate", "rRInterval"]


@dataclass
class JanelaCurta:
    """Acumulador de 1 minuto."""

    n_leituras: int = 0
    # Leituras cujo `rRInterval` ficou fora da faixa valida. Nao e contagem de
    # frequencia cardiaca invalida; o nome da coluna foi mantido para nao
    # reescrever os 828 MB ja gerados.
    n_invalidas: int = 0
    fc_soma: float = 0.0
    fc_n: int = 0
    fc_minimo: float = np.inf
    fc_maximo: float = -np.inf


@dataclass
class JanelaLonga:
    """Acumulador de 5 minutos, com os RR validos para as medidas de variabilidade."""

    n_leituras: int = 0
    fc_soma: float = 0.0
    fc_n: int = 0
    rr: list[np.ndarray] = field(default_factory=list)
    tempo: list[np.ndarray] = field(default_factory=list)
    n_validos: int = 0


def _potencia_hf(rr: np.ndarray, tempo: np.ndarray, frequencias: np.ndarray) -> float:
    """Integra o periodograma de Lomb-Scargle na faixa pedida (tempo em segundos)."""
    if rr.size < 2:
        return float("nan")
    omega = 2.0 * np.pi * frequencias
    with np.errstate(divide="ignore", invalid="ignore"):
        potencia = lombscargle(tempo, rr, omega, normalize=True)
    return float(np.trapezoid(potencia, frequencias))


def _potencia_oficial(rr: np.ndarray, n_frequencias: int) -> float:
    """Repete a conta do baseline oficial: indice da amostra e omega em pi/2."""
    if rr.size < 2:
        return float("nan")
    omega = np.linspace(0.15 * np.pi / 2, 0.4 * np.pi / 2, n_frequencias)
    tempo = np.arange(rr.size, dtype=np.float64)
    with np.errstate(divide="ignore", invalid="ignore"):
        potencia = lombscargle(tempo, rr, omega, normalize=True)
    return float(np.trapezoid(potencia, omega))


def _inteiro_com_nulo(valores: np.ndarray) -> pa.Array:
    """Converte floats em int16, deixando nulo onde o valor nao existe."""
    vazio = np.isnan(valores)
    dados = np.where(vazio, 0, valores).astype(np.int16)
    return pa.array(dados, pa.int16(), mask=vazio)


def _medidas(rr: np.ndarray) -> tuple[float, float, float, float]:
    """Devolve (media, SDNN, RMSSD, pNN50) de uma serie de RR validos."""
    if rr.size < 2:
        return (
            float(rr.mean()) if rr.size else float("nan"),
            float("nan"),
            float("nan"),
            float("nan"),
        )
    media = float(rr.mean())
    sdnn = float(rr.std(ddof=1))
    diferencas = np.diff(rr)
    rmssd = float(np.sqrt(np.mean(diferencas * diferencas)))
    pnn50 = float(np.mean(np.abs(diferencas) > 50.0) * 100.0)
    return media, sdnn, rmssd, pnn50


def resumir_frequencia_cardiaca(
    arquivo: Path,
    largura_curta: float,
    largura_longa: float,
    rr_minimo: float,
    rr_maximo: float,
    fc_minimo: float,
    fc_maximo: float,
    minimo_rr_por_janela: int,
    frequencias_hf: np.ndarray,
    n_frequencias_oficial: int,
    tamanho_lote: int = TAMANHO_LOTE_PADRAO,
) -> tuple[pa.Table, pa.Table, dict[str, object]]:
    """Le o arquivo de FC e devolve as tabelas de 1 min e de 5 min.

    Entradas: arquivo Parquet, larguras das janelas, faixas de validade de RR e
    de frequencia cardiaca, minimo de RR validos e as frequencias do Lomb.
    Saidas: (`tabela_1min`, `tabela_5min`, resumo com contagens).
    """
    curtas: dict[int, JanelaCurta] = {}
    longas: dict[int, JanelaLonga] = {}
    linhas = 0

    for lote in ler_lotes(arquivo, COLUNAS_DE_ENTRADA, tamanho_lote):
        dia = lote.column("day_index").to_numpy(zero_copy_only=False)
        segundos = segundos_do_dia(lote.column("time"))
        frequencia = lote.column("heartRate").to_numpy(zero_copy_only=False).astype(np.float64)
        rr = lote.column("rRInterval").to_numpy(zero_copy_only=False).astype(np.float64)
        linhas += len(dia)

        fc_valida = (frequencia > fc_minimo) & (frequencia <= fc_maximo)
        rr_valido = (rr >= rr_minimo) & (rr <= rr_maximo)

        _acumular_curtas(dia, segundos, frequencia, fc_valida, rr_valido, largura_curta, curtas)
        _acumular_longas(dia, segundos, frequencia, fc_valida, rr, rr_valido, largura_longa, longas)

    tabela_curta = _montar_curta(curtas)
    tabela_longa = _montar_longa(
        longas, minimo_rr_por_janela, frequencias_hf, n_frequencias_oficial
    )
    resumo: dict[str, object] = {
        "linhas_brutas": linhas,
        "janelas_1min": len(curtas),
        "janelas_5min": len(longas),
        "rr_validos": int(sum(j.n_validos for j in longas.values())),
        "janelas_sem_rr_suficiente": int(
            sum(1 for j in longas.values() if j.n_validos < minimo_rr_por_janela)
        ),
    }
    return tabela_curta, tabela_longa, resumo


def _acumular_curtas(
    dia: np.ndarray,
    segundos: np.ndarray,
    frequencia: np.ndarray,
    fc_valida: np.ndarray,
    rr_valido: np.ndarray,
    largura: float,
    curtas: dict[int, JanelaCurta],
) -> None:
    """Soma um lote nos acumuladores de 1 minuto."""
    chaves = chave_da_janela(dia, segundos, largura)
    ordem = np.argsort(chaves, kind="stable")
    bordas = limites_das_janelas(chaves[ordem])
    chaves_ordenadas = chaves[ordem]

    for posicao, inicio in enumerate(bordas):
        fim = bordas[posicao + 1] if posicao + 1 < len(bordas) else len(chaves_ordenadas)
        indices = ordem[inicio:fim]
        valores = frequencia[indices]
        validos = fc_valida[indices]

        chave = int(chaves_ordenadas[inicio])
        janela = curtas.setdefault(chave, JanelaCurta())
        janela.n_leituras += len(indices)
        janela.n_invalidas += int((~rr_valido[indices]).sum())
        if validos.any():
            janela.fc_soma += float(valores[validos].sum())
            janela.fc_n += int(validos.sum())
            janela.fc_minimo = min(janela.fc_minimo, float(valores[validos].min()))
            janela.fc_maximo = max(janela.fc_maximo, float(valores[validos].max()))


def _acumular_longas(
    dia: np.ndarray,
    segundos: np.ndarray,
    frequencia: np.ndarray,
    fc_valida: np.ndarray,
    rr: np.ndarray,
    rr_valido: np.ndarray,
    largura: float,
    longas: dict[int, JanelaLonga],
) -> None:
    """Soma um lote nos acumuladores de 5 minutos, guardando os RR validos."""
    chaves = chave_da_janela(dia, segundos, largura)
    ordem = np.argsort(chaves, kind="stable")
    bordas = limites_das_janelas(chaves[ordem])
    chaves_ordenadas = chaves[ordem]

    for posicao, inicio in enumerate(bordas):
        fim = bordas[posicao + 1] if posicao + 1 < len(bordas) else len(chaves_ordenadas)
        indices = ordem[inicio:fim]
        chave = int(chaves_ordenadas[inicio])
        janela = longas.setdefault(chave, JanelaLonga())
        janela.n_leituras += len(indices)

        validos_fc = fc_valida[indices]
        if validos_fc.any():
            janela.fc_soma += float(frequencia[indices][validos_fc].sum())
            janela.fc_n += int(validos_fc.sum())

        validos = rr_valido[indices]
        if validos.any():
            janela.rr.append(rr[indices][validos])
            janela.tempo.append(segundos[indices][validos])
            janela.n_validos += int(validos.sum())


def _montar_curta(curtas: dict[int, JanelaCurta]) -> pa.Table:
    """Monta a tabela de 1 minuto."""
    chaves = np.array(sorted(curtas), dtype=np.int64)
    n = len(chaves)
    fc_media = np.full(n, np.nan)
    fc_minimo = np.full(n, np.nan)
    fc_maximo = np.full(n, np.nan)
    n_leituras = np.zeros(n, dtype=np.int64)
    n_invalidas = np.zeros(n, dtype=np.int64)

    for posicao, chave in enumerate(chaves):
        janela = curtas[int(chave)]
        n_leituras[posicao] = janela.n_leituras
        n_invalidas[posicao] = janela.n_invalidas
        if janela.fc_n:
            fc_media[posicao] = janela.fc_soma / janela.fc_n
            fc_minimo[posicao] = janela.fc_minimo
            fc_maximo[posicao] = janela.fc_maximo

    return pa.table(
        {
            "day_index": (chaves // 10_000).astype(np.int32),
            "minuto": (chaves % 10_000).astype(np.int16),
            "fc_media": fc_media.astype(np.float32),
            "fc_min": _inteiro_com_nulo(fc_minimo),
            "fc_max": _inteiro_com_nulo(fc_maximo),
            "n_leituras": n_leituras.astype(np.int16),
            "n_invalidas": n_invalidas.astype(np.int16),
        }
    )


def _montar_longa(
    longas: dict[int, JanelaLonga],
    minimo_rr: int,
    frequencias_hf: np.ndarray,
    n_frequencias_oficial: int,
) -> pa.Table:
    """Monta a tabela de 5 minutos, calculando as medidas de variabilidade."""
    chaves = np.array(sorted(longas), dtype=np.int64)
    n = len(chaves)
    colunas = {nome: np.full(n, np.nan) for nome in ("rr_medio", "sdnn", "rmssd", "pnn50")}
    hf = np.full(n, np.nan)
    oficial = np.full(n, np.nan)
    fc_media = np.full(n, np.nan)
    n_validos = np.zeros(n, dtype=np.int64)
    n_invalidos = np.zeros(n, dtype=np.int64)

    for posicao, chave in enumerate(chaves):
        janela = longas[int(chave)]
        n_validos[posicao] = janela.n_validos
        n_invalidos[posicao] = janela.n_leituras - janela.n_validos
        if janela.fc_n:
            fc_media[posicao] = janela.fc_soma / janela.fc_n
        if janela.n_validos < minimo_rr or not janela.rr:
            continue

        rr = janela.rr[0] if len(janela.rr) == 1 else np.concatenate(janela.rr)
        tempo = janela.tempo[0] if len(janela.tempo) == 1 else np.concatenate(janela.tempo)
        media, sdnn, rmssd, pnn50 = _medidas(rr)
        colunas["rr_medio"][posicao] = media
        colunas["sdnn"][posicao] = sdnn
        colunas["rmssd"][posicao] = rmssd
        colunas["pnn50"][posicao] = pnn50
        hf[posicao] = _potencia_hf(rr - media, tempo - tempo.mean(), frequencias_hf)
        oficial[posicao] = _potencia_oficial(rr, n_frequencias_oficial)

    return pa.table(
        {
            "day_index": (chaves // 10_000).astype(np.int32),
            "janela": (chaves % 10_000).astype(np.int16),
            "rr_medio_ms": colunas["rr_medio"].astype(np.float32),
            "sdnn_ms": colunas["sdnn"].astype(np.float32),
            "rmssd_ms": colunas["rmssd"].astype(np.float32),
            "pnn50_pct": colunas["pnn50"].astype(np.float32),
            "hf_potencia": hf.astype(np.float32),
            "lomb_oficial": oficial.astype(np.float32),
            "fc_media": fc_media.astype(np.float32),
            "n_rr_validos": n_validos.astype(np.int16),
            "n_rr_invalidos": n_invalidos.astype(np.int16),
        }
    )
