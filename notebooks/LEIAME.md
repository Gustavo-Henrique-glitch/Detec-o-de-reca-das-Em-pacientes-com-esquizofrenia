# notebooks/

Notebooks Jupyter usados **somente para exploracao**: olhar um sinal, testar uma
ideia, desenhar um grafico rapido. Tudo o que for reaproveitavel migra para um
modulo `.py` em `src/eprevention/`.

Os notebooks sao salvos **sem saidas** (o hook `nbstripout` remove as saidas).

**O que NUNCA deve entrar aqui:** dados reais ou previsoes de pacientes salvos
dentro do notebook (as saidas sao removidas justamente por isso), caminhos do
computador e logica que o projeto precise reutilizar.
