"""Coleta de dados do Informe Diário de fundos de investimento (CVM)."""

from pathlib import Path
import zipfile

import pandas as pd
import requests

URL_BASE = "https://dados.cvm.gov.br/dados/FI/DOC/INF_DIARIO/DADOS"
PASTA_BRUTOS = Path(__file__).resolve().parent.parent / "dados" / "brutos"


def baixar_informe_diario(ano: int, mes: int, forcar: bool = False) -> Path:
    """Baixa o ZIP do informe diário de um mês. Se já existir, reaproveita."""
    nome = f"inf_diario_fi_{ano}{mes:02d}.zip"
    destino = PASTA_BRUTOS / nome

    if destino.exists() and not forcar:
        print(f"Já baixado: {nome}")
        return destino

    PASTA_BRUTOS.mkdir(parents=True, exist_ok=True)
    url = f"{URL_BASE}/{nome}"
    print(f"Baixando {url} ...")
    resposta = requests.get(url, timeout=120)
    resposta.raise_for_status()
    destino.write_bytes(resposta.content)
    print(f"Salvo em {destino} ({len(resposta.content) / 1e6:.1f} MB)")
    return destino


def ler_informe_diario(caminho_zip: Path) -> pd.DataFrame:
    """Lê o CSV que está dentro do ZIP e devolve uma tabela (DataFrame)."""
    with zipfile.ZipFile(caminho_zip) as z:
        nome_csv = next(n for n in z.namelist() if n.lower().endswith(".csv"))
        for encoding in ("utf-8", "latin-1"):
            try:
                with z.open(nome_csv) as f:
                    return pd.read_csv(f, sep=";", encoding=encoding, dtype=str)
            except UnicodeDecodeError:
                continue
    raise ValueError(f"Não foi possível ler {nome_csv}")


if __name__ == "__main__":
    caminho = baixar_informe_diario(2026, 11)
    df = ler_informe_diario(caminho)

    print(f"\n{len(df):,} linhas e {df.shape[1]} colunas")
    print("\nColunas:")
    for coluna in df.columns:
        print(f"  - {coluna}")
    print("\nPrimeiras linhas:")
    print(df.head().to_string())