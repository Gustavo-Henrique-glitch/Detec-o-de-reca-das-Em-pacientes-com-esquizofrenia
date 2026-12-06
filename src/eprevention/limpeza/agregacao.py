"""Agregacao de aceleracao e giroscopio em janelas de 1 minuto.

Regras (decididas com o usuario e conferidas no baseline oficial):
- nenhuma amostra e removida: valores fora da faixa continuam entrando nas
  medias, desvios, minimos e maximos;
- `n_fora_limite` conta as amostras com algum eixo acima de
  `limites_suspeita_escala`, para identificar depois janelas contaminadas;
- `n_na_faixa` e `norma_media_na_faixa` reproduzem a limpeza do baseline
  oficial, que descarta a amostra inteira quando algum eixo sai da faixa
  valida (|x| < limite para aceleracao e giroscopio);
- `norma_media` e `norma_mediana` usam todas as amostras.
A leitura e feita em lotes; a memoria cresce com as normas do arquivo atual.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pyarrow as pa

from eprevention.limpeza.comum import (
    TAMANHO_LOTE_PADRAO,
    chave_da_janela,
    ler_lotes,
    limites_das_janelas,
    segundos_do_dia,
)

COLUNAS_DE_ENTRADA = ["day_index", "time", "X", "Y", "Z"]


@dataclass
class Resumo:
    """Acumulador parcial de uma janela, mesclavel entre lotes."""

    n: int = 0
    soma: np.ndarray = field(default_factory=lambda: np.zeros(3, dtype=np.float64))
    soma2: np.ndarray = field(default_factory=lambda: np.zeros(3, dtype=np.float64))
    minimo: np.ndarray = field(default_factory=lambda: np.full(3, np.inf))
    maximo: np.ndarray = field(default_factory=lambda: np.full(3, -np.inf))
    soma_norma: float = 0.0
    n_faixa: int = 0
    soma_norma_faixa: float = 0.0
    n_fora: int = 0
    normas: list[np.ndarray] = field(default_factory=list)

    def mesclar(self, outro: Resumo) -> None:
        """Soma outro acumulador da mesma janela."""
        self.n += outro.n
        self.soma += outro.soma
        self.soma2 += outro.soma2
        self.minimo = np.minimum(self.minimo, outro.minimo)
        self.maximo = np.maximum(self.maximo, outro.maximo)
        self.soma_norma += outro.soma_norma
        self.n_faixa += outro.n_faixa
        self.soma_norma_faixa += outro.soma_norma_faixa
        self.n_fora += outro.n_fora
        self.normas.extend(outro.normas)


def _resumir_lote(
    dia: np.ndarray,
    segundos: np.ndarray,
    eixos: np.ndarray,
    largura: float,
    limite_faixa: float,
    limite_suspeita: float,
    resumos: dict[int, Resumo],
    suspeitos: dict[int, list[float]],
) -> None:
    """Agrega um lote dentro dos acumuladores das janelas."""
    x, y, z = eixos[:, 0], eixos[:, 1], eixos[:, 2]
    norma = np.sqrt(x * x + y * y + z * z)
    maior_eixo = np.maximum(np.maximum(np.abs(x), np.abs(y)), np.abs(z))

    fora = maior_eixo > limite_suspeita
    if fora.any():
        for dia_fora, valor in zip(dia[fora], maior_eixo[fora], strict=True):
            registro = suspeitos.setdefault(int(dia_fora), [0, float(valor)])
            registro[0] += 1
            registro[1] = max(registro[1], float(valor))

    dentro = np.all(np.abs(eixos) < limite_faixa, axis=1)
    chaves = chave_da_janela(dia, segundos, largura)
    ordem = np.argsort(chaves, kind="stable")
    bordas = limites_das_janelas(chaves[ordem])
    chaves_ordenadas = chaves[ordem]

    for posicao, inicio in enumerate(bordas):
        fim = bordas[posicao + 1] if posicao + 1 < len(bordas) else len(chaves_ordenadas)
        indices = ordem[inicio:fim]
        valores = eixos[indices]
        norma_janela = norma[indices]
        dentro_janela = dentro[indices]

        parcial = Resumo(
            n=len(indices),
            soma=valores.sum(axis=0),
            soma2=(valores * valores).sum(axis=0),
            minimo=valores.min(axis=0),
            maximo=valores.max(axis=0),
            soma_norma=float(norma_janela.sum()),
            n_faixa=int(dentro_janela.sum()),
            soma_norma_faixa=float(norma_janela[dentro_janela].sum()),
            n_fora=int((maior_eixo[indices] > limite_suspeita).sum()),
            normas=[norma_janela],
        )
        chave = int(chaves_ordenadas[inicio])
        if chave in resumos:
            resumos[chave].mesclar(parcial)
        else:
            resumos[chave] = parcial


def resumir_sinal(
    arquivo: Path,
    largura_segundos: float,
    limite_faixa: float,
    limite_suspeita: float,
    tamanho_lote: int = TAMANHO_LOTE_PADRAO,
) -> tuple[pa.Table, dict[str, object]]:
    """Resume aceleracao ou giroscopio em janelas de `largura_segundos`.

    Entradas: `arquivo` (Parquet com day_index, time, X, Y, Z), largura da
    janela em segundos, limite da faixa valida e limite de suspeita.
    Saidas: (`tabela` agregada, resumo com linhas lidas e dias suspeitos).
    """
    resumos: dict[int, Resumo] = {}
    suspeitos: dict[int, list[float]] = {}
    linhas = 0

    for lote in ler_lotes(arquivo, COLUNAS_DE_ENTRADA, tamanho_lote):
        dia = lote.column("day_index").to_numpy(zero_copy_only=False)
        segundos = segundos_do_dia(lote.column("time"))
        eixos = np.column_stack(
            [
                lote.column("X").to_numpy(zero_copy_only=False).astype(np.float64),
                lote.column("Y").to_numpy(zero_copy_only=False).astype(np.float64),
                lote.column("Z").to_numpy(zero_copy_only=False).astype(np.float64),
            ]
        )
        linhas += len(dia)
        _resumir_lote(
            dia,
            segundos,
            eixos,
            largura_segundos,
            limite_faixa,
            limite_suspeita,
            resumos,
            suspeitos,
        )

    tabela = _montar_tabela(resumos)
    resumo: dict[str, object] = {
        "linhas_brutas": linhas,
        "janelas": len(resumos),
        "dias_suspeitos": {
            str(dia): {"amostras": registro[0], "maximo": registro[1]}
            for dia, registro in sorted(suspeitos.items())
        },
        "n_fora_limite_total": int(sum(r.n_fora for r in resumos.values())),
    }
    return tabela, resumo


def _montar_tabela(resumos: dict[int, Resumo]) -> pa.Table:
    """Converte os acumuladores em uma tabela pyarrow com tipos reduzidos."""
    chaves = np.array(sorted(resumos), dtype=np.int64)
    n = len(chaves)
    colunas: dict[str, np.ndarray] = {
        "day_index": (chaves // 10_000).astype(np.int32),
        "minuto": (chaves % 10_000).astype(np.int16),
    }
    nomes = ("x", "y", "z")
    variaveis = {nome: np.zeros(n, dtype=np.float64) for nome in nomes}
    medias = {nome: np.zeros(n, dtype=np.float64) for nome in nomes}
    minimos = {nome: np.zeros(n, dtype=np.float64) for nome in nomes}
    maximos = {nome: np.zeros(n, dtype=np.float64) for nome in nomes}
    norma_media = np.zeros(n, dtype=np.float64)
    norma_mediana = np.zeros(n, dtype=np.float64)
    norma_media_faixa = np.full(n, np.nan, dtype=np.float64)
    n_amostras = np.zeros(n, dtype=np.int64)
    n_fora = np.zeros(n, dtype=np.int64)
    n_faixa = np.zeros(n, dtype=np.int64)

    for posicao, chave in enumerate(chaves):
        resumo = resumos[int(chave)]
        contagem = max(resumo.n, 1)
        for eixo, nome in enumerate(nomes):
            media = resumo.soma[eixo] / contagem
            variancia = max(resumo.soma2[eixo] / contagem - media * media, 0.0)
            medias[nome][posicao] = media
            variaveis[nome][posicao] = np.sqrt(variancia)
            minimos[nome][posicao] = resumo.minimo[eixo]
            maximos[nome][posicao] = resumo.maximo[eixo]
        norma_media[posicao] = resumo.soma_norma / contagem
        normas = (
            resumo.normas[0] if len(resumo.normas) == 1 else np.concatenate(resumo.normas)  # type: ignore[arg-type]
        )
        norma_mediana[posicao] = float(np.median(normas))
        if resumo.n_faixa:
            norma_media_faixa[posicao] = resumo.soma_norma_faixa / resumo.n_faixa
        n_amostras[posicao] = resumo.n
        n_fora[posicao] = resumo.n_fora
        n_faixa[posicao] = resumo.n_faixa

    for nome in nomes:
        colunas[f"{nome}_media"] = medias[nome].astype(np.float32)
        colunas[f"{nome}_desvio"] = variaveis[nome].astype(np.float32)
        colunas[f"{nome}_min"] = minimos[nome].astype(np.float32)
        colunas[f"{nome}_max"] = maximos[nome].astype(np.float32)
    colunas["norma_media"] = norma_media.astype(np.float32)
    colunas["norma_mediana"] = norma_mediana.astype(np.float32)
    colunas["norma_media_na_faixa"] = norma_media_faixa.astype(np.float32)
    colunas["n_amostras"] = n_amostras.astype(np.int16)
    colunas["n_fora_limite"] = n_fora.astype(np.int16)
    colunas["n_na_faixa"] = n_faixa.astype(np.int16)

    ordem = [
        "day_index",
        "minuto",
        "x_media",
        "y_media",
        "z_media",
        "x_desvio",
        "y_desvio",
        "z_desvio",
        "x_min",
        "x_max",
        "y_min",
        "y_max",
        "z_min",
        "z_max",
        "norma_media",
        "norma_mediana",
        "norma_media_na_faixa",
        "n_amostras",
        "n_fora_limite",
        "n_na_faixa",
    ]
    return pa.table({nome: colunas[nome] for nome in ordem})
