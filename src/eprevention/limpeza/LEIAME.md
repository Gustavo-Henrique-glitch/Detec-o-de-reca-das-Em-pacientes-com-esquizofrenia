# src/eprevention/limpeza/

Codigo que le os arquivos brutos da base, reduz o volume e grava Parquet com
compressao zstd. Aceleracao e giroscopio entram em janelas de 1 minuto (media,
desvio padrao, minimo, maximo, norma e contagem de amostras); frequencia
cardiaca e intervalo RR ficam prontos para as metricas de janelas de 5 minutos.
Processa um paciente e um arquivo por vez e e retomavel pelo manifesto.
