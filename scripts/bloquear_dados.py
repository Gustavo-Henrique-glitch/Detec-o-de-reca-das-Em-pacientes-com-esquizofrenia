#!/usr/bin/env python3
"""Hook do pre-commit: bloqueia dados da base e o `.env` real.

O pre-commit passa como argumentos os arquivos que serao incluidos no commit.
Se algum deles for um arquivo de dados (parquet, csv, zip, npy, pkl, h5, pt,
pth, ckpt) fora de uma pasta de teste sintetico, ou o proprio `.env`, o hook
sai com codigo 1 e explica em portugues o que remover.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Final

EXTENSOES_PROIBIDAS: Final = frozenset(
    {
        ".parquet",
        ".csv",
        ".zip",
        ".npy",
        ".npz",
        ".pkl",
        ".joblib",
        ".h5",
        ".pt",
        ".pth",
        ".ckpt",
        ".db",
    }
)
PASTAS_SINTETICAS: Final = frozenset(
    {"testes", "tests", "fixtures", "dados_sinteticos", "sinteticos"}
)
NOME_PROIBIDO: Final = ".env"


def _em_pasta_sintetica(caminho: Path) -> bool:
    """Diz se o arquivo esta dentro de uma pasta de teste com dados sinteticos."""
    return any(parte in PASTAS_SINTETICAS for parte in caminho.parts[:-1])


def verificar(arquivos: list[str]) -> list[str]:
    """Devolve a lista de problemas encontrados nos arquivos recebidos."""
    problemas: list[str] = []
    for nome in arquivos:
        caminho = Path(nome)
        if caminho.name == NOME_PROIBIDO:
            problemas.append(
                f"{nome}: o arquivo .env guarda caminhos do computador e nunca vai para o Git "
                "(use o .env.exemplo com valores genericos)"
            )
            continue
        if caminho.suffix.lower() in EXTENSOES_PROIBIDAS and not _em_pasta_sintetica(caminho):
            problemas.append(
                f"{nome}: extensao de dados proibida no repositorio publico "
                "(so pastas de teste sintetico podem ter arquivos assim)"
            )
    return problemas


def main(arquivos: list[str]) -> int:
    """Ponto de entrada do hook; devolve 0 quando esta tudo certo."""
    problemas = verificar(arquivos)
    if not problemas:
        return 0
    print("Hook de protecao de dados: os arquivos abaixo nao podem ir para o Git.")
    for problema in problemas:
        print(f"  - {problema}")
    print("Tire esses arquivos do commit. Dados da base nao entram no repositorio.")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
