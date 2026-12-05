"""Leitura dos caminhos do computador a partir do arquivo `.env`.

Este e o unico modulo do projeto que conhece caminhos do computador. Todo o
resto do codigo faz `from eprevention.utilitarios.caminhos import caminhos` e
usa, por exemplo, `caminhos.track1_bruto`. Nenhum caminho fica escrito no codigo.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Final, cast

from dotenv import dotenv_values
from pydantic import ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

PREFIXO: Final = "EPREVENTION_"
NOME_ARQUIVO_ENV: Final = ".env"
NOME_ARQUIVO_EXEMPLO: Final = ".env.exemplo"
MENSAGEM_AJUDA: Final = (
    "Copie o arquivo .env.exemplo para .env na raiz do projeto e preencha "
    "o caminho de cada pasta no seu computador."
)

# Nome do campo na configuracao -> nome da variavel dentro do arquivo .env.
VARIAVEIS: Final[dict[str, str]] = {
    "raiz_dados": f"{PREFIXO}RAIZ_DADOS",
    "track1_bruto": f"{PREFIXO}TRACK1_BRUTO",
    "track2_bruto": f"{PREFIXO}TRACK2_BRUTO",
    "anotacoes": f"{PREFIXO}ANOTACOES",
    "saida_processado": f"{PREFIXO}SAIDA_PROCESSADO",
}


class ErroDeCaminho(RuntimeError):
    """Erro de configuracao dos caminhos do computador, com mensagem em portugues."""


class ConfiguracaoDeCaminhos(BaseSettings):
    """Caminhos do computador lidos do arquivo `.env`.

    Cada variavel `EPREVENTION_*` do arquivo vira um atributo do tipo `Path`.
    """

    model_config = SettingsConfigDict(env_prefix=PREFIXO, env_file_encoding="utf-8", extra="ignore")

    raiz_dados: Path
    track1_bruto: Path
    track2_bruto: Path
    anotacoes: Path
    saida_processado: Path


@dataclass(frozen=True)
class ResultadoVerificacao:
    """Resultado da verificacao de uma variavel do `.env`."""

    variavel: str
    valor: str
    detalhe: str
    ok: bool


def localizar_arquivo_env(arquivo_env: Path | None = None) -> Path:
    """Devolve o caminho do `.env`; sem argumento, usa o `.env` da pasta atual."""
    if arquivo_env is not None:
        return Path(arquivo_env)
    return Path.cwd() / NOME_ARQUIVO_ENV


def _pastas_ausentes(configuracao: ConfiguracaoDeCaminhos) -> list[str]:
    """Lista as variaveis cujo caminho nao existe ou nao e uma pasta."""
    ausentes: list[str] = []
    for campo, variavel in VARIAVEIS.items():
        if not getattr(configuracao, campo).is_dir():
            ausentes.append(variavel)
    return ausentes


def _variaveis_com_problema(erro: ValidationError) -> list[str]:
    """Traduz os erros de validacao para os nomes das variaveis do `.env`."""
    campos = {str(item["loc"][0]) for item in erro.errors() if item.get("loc")}
    return sorted(VARIAVEIS[campo] for campo in campos if campo in VARIAVEIS)


def carregar_caminhos(arquivo_env: Path | None = None) -> ConfiguracaoDeCaminhos:
    """Le e valida o `.env`, devolvendo os caminhos do computador.

    Entradas: `arquivo_env` (opcional), caminho do arquivo `.env`.
    Saidas: `ConfiguracaoDeCaminhos` com todos os caminhos como `Path`.
    Levanta `ErroDeCaminho` quando o arquivo nao existe, quando falta alguma
    variavel ou quando a pasta indicada nao existe no computador.
    """
    arquivo = localizar_arquivo_env(arquivo_env)
    if not arquivo.is_file():
        raise ErroDeCaminho(
            f"Arquivo {NOME_ARQUIVO_ENV} nao encontrado em {arquivo.parent}. {MENSAGEM_AJUDA}"
        )

    try:
        configuracao = ConfiguracaoDeCaminhos(_env_file=arquivo)
    except ValidationError as erro:
        problemas = _variaveis_com_problema(erro)
        lista = ", ".join(problemas) if problemas else "uma ou mais variaveis"
        raise ErroDeCaminho(
            f"O arquivo {NOME_ARQUIVO_ENV} esta incompleto ou com valor invalido: {lista}. "
            f"{MENSAGEM_AJUDA}"
        ) from erro

    ausentes = _pastas_ausentes(configuracao)
    if ausentes:
        lista = ", ".join(ausentes)
        raise ErroDeCaminho(
            f"A pasta indicada em {lista} nao existe no computador. {MENSAGEM_AJUDA}"
        )
    return configuracao


def conferir_caminhos(arquivo_env: Path | None = None) -> list[ResultadoVerificacao]:
    """Confere apenas se cada pasta do `.env` existe.

    Nao lista, nao le e nao altera o conteudo dos dados: verifica somente se o
    caminho existe e se e uma pasta.

    Entradas: `arquivo_env` (opcional), caminho do arquivo `.env`.
    Saidas: lista de `ResultadoVerificacao`, uma por variavel esperada.
    """
    arquivo = localizar_arquivo_env(arquivo_env)
    if not arquivo.is_file():
        return [
            ResultadoVerificacao(
                NOME_ARQUIVO_ENV,
                str(arquivo),
                f"arquivo nao encontrado. {MENSAGEM_AJUDA}",
                False,
            )
        ]

    valores = dotenv_values(arquivo)
    resultados: list[ResultadoVerificacao] = []
    for variavel in VARIAVEIS.values():
        bruto = valores.get(variavel) or os.environ.get(variavel) or ""
        valor = str(bruto).strip()
        if not valor:
            resultados.append(
                ResultadoVerificacao(
                    variavel, "", "variavel ausente ou vazia no arquivo .env", False
                )
            )
            continue

        caminho = Path(valor).expanduser()
        if caminho.is_dir():
            detalhe, ok = "pasta encontrada", True
        elif caminho.exists():
            detalhe, ok = "o caminho existe mas nao e uma pasta", False
        else:
            detalhe, ok = "pasta nao encontrada no computador", False
        resultados.append(ResultadoVerificacao(variavel, valor, detalhe, ok))
    return resultados


class _CaminhosPreguicosos:
    """Objeto que carrega o `.env` so no primeiro acesso a um caminho.

    Assim, importar o pacote nunca falha por falta de `.env` (os testes e a
    integracao continua rodam sem dados), mas qualquer uso real de um caminho
    para com a mensagem em portugues se o arquivo nao estiver configurado.
    """

    def __init__(self) -> None:
        self._configuracao: ConfiguracaoDeCaminhos | None = None

    def _carregar(self) -> ConfiguracaoDeCaminhos:
        if self._configuracao is None:
            self._configuracao = carregar_caminhos()
        return self._configuracao

    def __getattr__(self, nome: str) -> Path:
        return cast(Path, getattr(self._carregar(), nome))

    def recarregar(self) -> None:
        """Descarta o cache; a proxima leitura le o `.env` de novo."""
        self._configuracao = None


caminhos = _CaminhosPreguicosos()
