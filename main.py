"""Roda o projeto inteiro com um comando: tratamento -> métricas -> relatório.

No final, copia os dados do app (Streamlit) e os gráficos do README para as
pastas que vão para o GitHub.

Uso:
    python main.py
"""

import shutil
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
ETAPAS = ["tratamento.py", "metricas.py", "relatorio.py"]


def publicar_arquivos() -> None:
    """Copia o que o app e o README usam para pastas versionadas no Git."""
    pasta_app = RAIZ / "dados_app"
    pasta_img = RAIZ / "docs" / "img"
    pasta_app.mkdir(exist_ok=True)
    pasta_img.mkdir(parents=True, exist_ok=True)
    for nome in ["metricas.csv", "cotas_ajustadas.csv"]:
        shutil.copy(RAIZ / "dados" / "processados" / nome, pasta_app / nome)
    for imagem in (RAIZ / "saida" / "graficos").glob("*.png"):
        shutil.copy(imagem, pasta_img / imagem.name)
    print("Dados do app copiados para dados_app/ e gráficos para docs/img/")


def main() -> None:
    inicio = time.time()
    for etapa in ETAPAS:
        print(f"\n{'=' * 70}\n>>> {etapa}\n{'=' * 70}")
        resultado = subprocess.run([sys.executable, str(RAIZ / "src" / etapa)])
        if resultado.returncode != 0:
            sys.exit(f"\nA etapa {etapa} falhou. Veja a mensagem de erro acima.")
    publicar_arquivos()
    print(f"\nPronto em {time.time() - inicio:.0f}s. O relatório está na pasta saida/.")


if __name__ == "__main__":
    main()