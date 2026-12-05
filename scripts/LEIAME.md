# scripts/

Pontos de entrada de linha de comando do projeto: scripts curtos que apenas
chamam funcoes do pacote `eprevention`. Toda a logica fica em `src/eprevention/`.

Aqui tambem vive o hook local do pre-commit, `bloquear_dados.py`, que impede
subir arquivos de dados e o `.env`.

**O que NUNCA deve entrar aqui:** logica de negocio duplicada do pacote,
caminhos do computador fixos no codigo e dados de pacientes.
