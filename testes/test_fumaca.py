"""Teste de fumaca: o pacote importa, o Python e 3.12 e o PyTorch e de CPU."""

from __future__ import annotations

import sys

import torch

import eprevention
from eprevention.utilitarios import caminhos as modulo_caminhos


def test_pacote_importavel() -> None:
    """O pacote eprevention importa e informa a versao."""
    assert eprevention.__version__


def test_versao_do_python() -> None:
    """O projeto exige Python 3.12."""
    assert sys.version_info[:2] == (3, 12)


def test_torch_e_da_versao_de_cpu() -> None:
    """A instalacao do PyTorch nao enxerga GPU (a maquina nao tem e nao deve baixar CUDA)."""
    assert torch.cuda.is_available() is False


def test_importar_caminhos_nao_exige_env() -> None:
    """Importar o modulo de caminhos nao le `.env` nem toca em dados."""
    assert hasattr(modulo_caminhos, "caminhos")
