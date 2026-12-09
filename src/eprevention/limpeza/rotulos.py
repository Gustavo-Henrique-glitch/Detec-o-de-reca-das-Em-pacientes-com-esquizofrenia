"""Montagem dos rotulos por dia, a partir das anotacoes oficiais.

Regras decididas:
- treino e validacao vao para `rotulos.parquet`; teste vai para
  `rotulos_teste.parquet`, separado, para nao haver vazamento por engano;
- o rotulo oficial vem sempre das anotacoes (os arquivos de teste da base nem
  trazem a coluna `relapse`);
- `recaida` fica preenchida em todos os dias, mesmo os sem sensor;
- `tem_dados` diz se o dia tem ao menos uma janela nas tabelas que cobrem o dia
  inteiro (aceleracao ou frequencia cardiaca de 1 min); o giroscopio nao entra,
  porque o pipeline gera as duas tabelas juntas; nenhum dia e removido nem
  preenchido.
"""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np
import pyarrow as pa

ORIGEM = "anotacoes"


def ler_rotulos(arquivo: Path) -> dict[int, int]:
    """Le um `relapses.csv` e devolve dia -> recaida (0 ou 1).

    Aceita tanto o arquivo com as colunas `relapse,day_index` quanto o das
    sequencias de teste, que traz apenas `day_index` (nesse caso o arquivo nao
    serve como fonte de rotulos).
    """
    with arquivo.open("r", encoding="utf-8-sig", newline="") as manipulador:
        linhas = list(csv.DictReader(manipulador))
    if not linhas:
        return {}
    if "relapse" not in linhas[0]:
        raise ValueError(f"{arquivo} nao tem a coluna 'relapse'")
    return {int(float(linha["day_index"])): int(float(linha["relapse"])) for linha in linhas}


def tem_coluna_recaida(arquivo: Path) -> bool:
    """Diz se o CSV traz a coluna `relapse` (os de teste nao trazem)."""
    with arquivo.open("r", encoding="utf-8-sig", newline="") as manipulador:
        cabecalho = manipulador.readline().strip()
    return cabecalho.startswith("\ufeffrelapse") or cabecalho.startswith("relapse")


def montar_rotulos(
    anotacoes: Path, dias_com_dados: set[int], testar: bool
) -> tuple[pa.Table, dict[str, object]]:
    """Monta a tabela de rotulos de uma sequencia.

    Entradas: `anotacoes` (relapses.csv oficial), `dias_com_dados` (dias que tem
    alguma amostra de sensor) e `testar` (se a sequencia e de teste).
    Saidas: (`tabela` com day_index, recaida, tem_dados, origem, resumo).
    """
    rotulos = ler_rotulos(anotacoes)
    dias = np.array(sorted(rotulos), dtype=np.int32)
    recaida = np.array([rotulos[int(dia)] for dia in dias], dtype=np.int8)
    tem_dados = np.array([int(dia) in dias_com_dados for dia in dias], dtype=bool)

    tabela = pa.table(
        {
            "day_index": dias,
            "recaida": recaida,
            "tem_dados": tem_dados,
            "origem": pa.array([ORIGEM] * len(dias), pa.string()),
        }
    )
    resumo: dict[str, object] = {
        "dias_rotulados": int(len(dias)),
        "dias_recaida": int(recaida.sum()),
        "dias_com_dados": int(tem_dados.sum()),
        "dias_rotulados_sem_dados": int((~tem_dados).sum()),
        "origem": ORIGEM,
        "arquivo_destino": "rotulos_teste.parquet" if testar else "rotulos.parquet",
    }
    return tabela, resumo
