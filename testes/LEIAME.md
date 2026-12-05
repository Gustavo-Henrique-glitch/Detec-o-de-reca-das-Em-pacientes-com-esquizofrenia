# testes/

Testes automatizados com `pytest`. Rodam com `make testar` ou `uv run pytest`.

Regra central: os testes usam **apenas dados sinteticos**, criados dentro do
proprio teste em pastas temporarias (`tmp_path`). Eles nao precisam da base
e-Prevention nem do `.env` real, por isso a integracao continua roda em qualquer
maquina.

Arquivos atuais:

- `test_fumaca.py` - o pacote importa, o Python e 3.12 e o PyTorch e de CPU.
- `test_caminhos.py` - leitura do `.env` sintetico e os tres casos de erro.
- `test_gitignore.py` - confere com `git check-ignore` que dados, caches e o
  `.env` ficam fora do Git.

**O que NUNCA deve entrar aqui:** dados da base, o `.env` real, previsoes de
pacientes e arquivos grandes.
