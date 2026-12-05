"""Testes que conferem se o `.gitignore` bloqueia dados, caches e o `.env`.

Usa `git check-ignore`, que apenas consulta as regras e nao altera nada.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]

pytestmark = pytest.mark.skipif(
    shutil.which("git") is None or not (RAIZ / ".git").exists(),
    reason="git indisponivel ou diretorio .git ausente",
)

CAMINHOS_IGNORADOS = [
    "dados/bruto/arquivo_teste_sintetico.txt",
    "dados/intermediario/tabela.parquet",
    "dados/processado/saida.csv",
    "resultados/execucoes/20260101-000000_teste/metricas.json",
    "fora_das_pastas.parquet",
    "fora_das_pastas.csv",
    "arquivo.zip",
    "matriz.npy",
    "objeto.pkl",
    "modelo.pt",
    "modelo.pth",
    "checkpoint.ckpt",
    "dados_brutos.h5",
    "banco.db",
    ".env",
    ".venv/lib/python3.12/site-packages/pacote/arquivo.py",
    "__pycache__/modulo.cpython-312.pyc",
    ".pytest_cache/v/cache/lastfailed",
    ".ruff_cache/conteudo",
    "notebooks/.ipynb_checkpoints/teste.ipynb",
    "mlruns/0/meta.yaml",
    "registro_execucao.log",
]

CAMINHOS_LIVRES = [
    ".env.exemplo",
    "src/eprevention/__init__.py",
    "testes/test_fumaca.py",
    "resultados/LEIAME.md",
    "resultados/publicavel/tabela_metricas.md",
]


def _ignorado(caminho: str) -> bool:
    """Consulta o git (somente leitura) sobre um caminho do repositorio."""
    resultado = subprocess.run(
        ["git", "check-ignore", "-q", caminho],
        cwd=RAIZ,
        check=False,
        capture_output=True,
    )
    return resultado.returncode == 0


@pytest.mark.parametrize("caminho", CAMINHOS_IGNORADOS)
def test_deve_ser_ignorado(caminho: str) -> None:
    """Dados, caches, resultados e o `.env` real nunca entram no Git."""
    assert _ignorado(caminho) is True


@pytest.mark.parametrize("caminho", CAMINHOS_LIVRES)
def test_nao_deve_ser_ignorado(caminho: str) -> None:
    """Codigo, testes, `.env.exemplo` e a pasta publicavel continuam versionados."""
    assert _ignorado(caminho) is False
