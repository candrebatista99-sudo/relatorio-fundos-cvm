"""Roda o projeto inteiro com um comando: tratamento -> métricas -> relatório.

Uso:
    python main.py
"""

import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
ETAPAS = ["tratamento.py", "metricas.py", "relatorio.py"]


def main() -> None:
    inicio = time.time()
    for etapa in ETAPAS:
        print(f"\n{'=' * 70}\n>>> {etapa}\n{'=' * 70}")
        resultado = subprocess.run([sys.executable, str(RAIZ / "src" / etapa)])
        if resultado.returncode != 0:
            sys.exit(f"\nA etapa {etapa} falhou. Veja a mensagem de erro acima.")
    print(f"\nPronto em {time.time() - inicio:.0f}s. O relatório está na pasta saida/.")


if __name__ == "__main__":
    main()