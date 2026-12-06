"""Carregamento dos parametros gerais do arquivo `configuracoes/base.yaml`.

Parametros gerais (semente, track, janelas, opcoes do Parquet) ficam no YAML;
caminhos do computador ficam no `.env` e sao lidos por `utilitarios.caminhos`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

ARQUIVO_BASE: Final = Path("configuracoes") / "base.yaml"


class Resolucao(BaseModel):
    """Tamanho das janelas de agregacao dos sinais, em segundos."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    janela_aceleracao_segundos: int = Field(gt=0)
    janela_frequencia_cardiaca_segundos: int = Field(gt=0)


class FaixaValida(BaseModel):
    """Faixas usadas para separar leituras validas das invalidas."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    aceleracao: float = Field(gt=0)
    giroscopio: float = Field(gt=0)
    frequencia_cardiaca_minima: float = Field(ge=0)
    frequencia_cardiaca_maxima: float = Field(gt=0)
    rr_minimo_ms: float = Field(ge=0)
    rr_maximo_ms: float = Field(gt=0)

    @model_validator(mode="after")
    def _faixas_coerentes(self) -> FaixaValida:
        """Garante que o limite inferior seja menor que o superior."""
        if self.frequencia_cardiaca_minima >= self.frequencia_cardiaca_maxima:
            raise ValueError("frequencia cardiaca: minimo deve ser menor que o maximo")
        if self.rr_minimo_ms >= self.rr_maximo_ms:
            raise ValueError("RR: minimo deve ser menor que o maximo")
        return self


class Lomb(BaseModel):
    """Parametros do periodograma de Lomb-Scargle."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    faixa_hf_hz: tuple[float, float] = (0.15, 0.4)
    n_frequencias: int = Field(ge=8, le=4096)
    n_frequencias_oficial: int = Field(ge=8, le=4096)

    @model_validator(mode="after")
    def _faixa_crescente(self) -> Lomb:
        """Confere a ordem da faixa de frequencias."""
        minimo, maximo = self.faixa_hf_hz
        if not 0 < minimo < maximo:
            raise ValueError("lomb.faixa_hf_hz deve ser crescente e positiva")
        return self

    def frequencias(self) -> list[float]:
        """Devolve a grade de frequencias, em Hz."""
        minimo, maximo = self.faixa_hf_hz
        passo = (maximo - minimo) / (self.n_frequencias - 1)
        return [minimo + passo * indice for indice in range(self.n_frequencias)]


class LimitesSuspeita(BaseModel):
    """Limites acima dos quais uma amostra e marcada como suspeita."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    aceleracao: float = Field(gt=0)
    giroscopio: float = Field(gt=0)


class Limpeza(BaseModel):
    """Regras de limpeza e reducao dos dados."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    faixa_valida: FaixaValida
    minimo_rr_por_janela: int = Field(ge=2)
    lomb: Lomb
    limites_suspeita_escala: LimitesSuspeita
    espaco_minimo_livre_gb: float = Field(gt=0)
    tamanho_lote: int = Field(ge=100_000)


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
    limpeza: Limpeza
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
