# scripts/

Pontos de entrada de linha de comando: scripts curtos que apenas chamam funcoes
do pacote `eprevention`. Toda a logica fica em `src/eprevention/`.

Aqui tambem vive o hook local do pre-commit, `bloquear_dados.py`, que impede
subir arquivos de dados e o `.env`.
