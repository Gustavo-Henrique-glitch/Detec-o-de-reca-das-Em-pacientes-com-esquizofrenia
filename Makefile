# Atalhos do projeto. Rode `make` na raiz do repositorio.
# Todos os comandos usam o ambiente virtual criado pelo uv (.venv).
.PHONY: preparar formatar verificar testar tudo

# Cria o ambiente virtual e instala as dependencias (PyTorch de CPU).
preparar:
	uv sync

# Corrige o estilo e a formatacao dos arquivos Python.
formatar:
	uv run ruff check --fix src testes scripts
	uv run ruff format src testes scripts

# Confere o estilo e a formatacao sem alterar arquivos.
verificar:
	uv run ruff check src testes scripts
	uv run ruff format --check src testes scripts

# Roda os testes automatizados (so com dados sinteticos, sem a base real).
testar:
	uv run pytest

# Tudo: formata, verifica e testa.
tudo: formatar verificar testar
