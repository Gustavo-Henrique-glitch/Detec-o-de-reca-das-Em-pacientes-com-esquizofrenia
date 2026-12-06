"""Funcoes auxiliares da limpeza: leitura em lotes, janelas e escrita atomica.

Nada aqui conhece caminhos do computador nem nomes de pacientes: as funcoes
recebem `Path` prontos e devolvem tabelas do pyarrow.
"""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import Final

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

US_POR_SEGUNDO: Final = 1_000_000
SEGUNDOS_POR_DIA: Final = 86_400
# Cada dia cabe em 10.000 chaves de janela: 1.440 minutos ou 288 janelas de 5 min.
CHAVES_POR_DIA: Final = 10_000
TAMANHO_LOTE_PADRAO: Final = 5_000_000


def ler_lotes(
    arquivo: Path, colunas: list[str], tamanho_lote: int = TAMANHO_LOTE_PADRAO
) -> Iterator[pa.RecordBatch]:
    """Le um Parquet em lotes, um row group por vez, com selecao de colunas.

    Entradas: `arquivo` (Parquet), `colunas` (nomes a ler), `tamanho_lote`.
    Saidas: gerador de `RecordBatch`. Nunca carrega o arquivo inteiro.
    """
    parquet = pq.ParquetFile(arquivo)
    yield from parquet.iter_batches(batch_size=tamanho_lote, columns=colunas)


def segundos_do_dia(coluna: pa.Array) -> np.ndarray:
    """Converte uma coluna `time` (hora do dia) em segundos desde a meia-noite.

    Entradas: coluna pyarrow do tipo time64 ou similar.
    Saidas: vetor float64 em segundos.
    """
    microssegundos = coluna.cast(pa.int64(), safe=False).to_numpy(zero_copy_only=False)
    return microssegundos.astype(np.float64) / US_POR_SEGUNDO


def chave_da_janela(dia: np.ndarray, segundos: np.ndarray, largura: float) -> np.ndarray:
    """Monta a chave (dia, indice da janela) usada para agrupar amostras.

    Entradas: `dia` (vetor de day_index), `segundos` (hora do dia), `largura`.
    Saidas: vetor int64 com `dia * 10.000 + indice_da_janela`.
    """
    indice = np.floor(segundos / largura).astype(np.int64)
    return dia.astype(np.int64) * CHAVES_POR_DIA + indice


def limites_das_janelas(chaves: np.ndarray) -> np.ndarray:
    """Devolve as posicoes onde cada chave distinta comeca (chaves ordenadas).

    Entradas: `chaves` ordenada de forma estavel.
    Saidas: vetor de posicoes iniciais; a janela `i` vai de `bordas[i]` a
    `bordas[i+1]` (ou ao fim do vetor).
    """
    if chaves.size == 0:
        return np.empty(0, dtype=np.int64)
    return np.flatnonzero(np.r_[True, chaves[1:] != chaves[:-1]])


def espaco_livre_gb(caminho: Path) -> float:
    """Devolve o espaco livre, em GB, do disco que contem `caminho`."""
    uso = shutil.disk_usage(caminho)
    return uso.free / 1e9


def escrever_parquet_atomico(
    tabela: pa.Table, destino: Path, compressao: str = "zstd", versao: str = "2.6"
) -> None:
    """Grava um Parquet de forma atomica (arquivo temporario e `replace`).

    Entradas: `tabela`, `destino`, `compressao`, `versao` do formato.
    Saidas: nenhuma. Se a gravacao falhar, o destino anterior fica intacto.
    """
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporario = destino.with_suffix(destino.suffix + ".parcial")
    pq.write_table(tabela, temporario, compression=compressao, version=versao)
    temporario.replace(destino)


def coluna(tabela_ou_lote: pa.Table | pa.RecordBatch, nome: str) -> np.ndarray:
    """Extrai uma coluna como `numpy` sem copiar mais do que o necessario."""
    return tabela_ou_lote.column(nome).to_numpy(zero_copy_only=False)
