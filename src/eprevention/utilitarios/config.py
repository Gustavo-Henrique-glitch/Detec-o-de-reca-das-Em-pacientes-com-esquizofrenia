"""Carregamento dos parametros gerais do arquivo `configuracoes/base.yaml`.

Parametros gerais (semente, track, janelas, opcoes do Parquet) ficam no YAML;
caminhos do computador ficam no `.env` e sao lidos por `utilitarios.caminhos`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

import yaml
from pydantic import BaseModel, ConfigDict, Field

ARQUIVO_BASE: Final = Path("configuracoes") / "base.yaml"


class Resolucao(BaseModel):
    """Tamanho das janelas de agregacao dos sinais, em segundos."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    janela_aceleracao_segundos: int = Field(gt=0)
    janela_frequencia_cardiaca_segundos: int = Field(gt=0)


class OpcoesParquet(BaseModel):
    """Opcoes de escrita dos arquivos Parquet."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    compressao: str = "zstd"
    versao_formato: str = "2.6"


class ParametrosGerais(BaseModel):
    """Parametros gerais do projeto, sem nenhum caminho do computador."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    semente: int = Field(ge=0)
    track: int = Field(ge=1, le=2)
    nivel_log: str = "INFO"
    resolucao: Resolucao
    parquet: OpcoesParquet = OpcoesParquet()


def carregar_parametros(arquivo: Path | None = None) -> ParametrosGerais:
    """Le o YAML de parametros gerais e valida com pydantic.

    Entradas: `arquivo` (opcional); sem argumento, usa `configuracoes/base.yaml`
    a partir da pasta atual de execucao (rode os comandos na raiz do projeto).
    Saidas: `ParametrosGerais` validado.
    Levanta `FileNotFoundError` se o arquivo nao existir.
    """
    caminho = Path(arquivo) if arquivo is not None else ARQUIVO_BASE
    if not caminho.is_file():
        raise FileNotFoundError(f"Arquivo de configuracao nao encontrado: {caminho}")
    with caminho.open("r", encoding="utf-8") as arquivo_yaml:
        conteudo = yaml.safe_load(arquivo_yaml)
    return ParametrosGerais.model_validate(conteudo)
