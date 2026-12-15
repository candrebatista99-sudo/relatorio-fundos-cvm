"""Busca fundos no cadastro da CVM pelo nome, para descobrir o CNPJ.

Uso:
    python src/buscar_fundos.py "drys equitas" "asgard" "safra multidividendos"

Cada termo entre aspas é uma busca separada. Dentro de uma busca, todas as
palavras precisam aparecer no nome do fundo (sem diferenciar acento ou caixa).
"""

import sys
import unicodedata
import zipfile
from pathlib import Path

import pandas as pd
import requests

URL_CADASTRO = "https://dados.cvm.gov.br/dados/FI/CAD/DADOS/registro_fundo_classe.zip"
PASTA_BRUTOS = Path(__file__).resolve().parent.parent / "dados" / "brutos"
ARQUIVO = PASTA_BRUTOS / "registro_fundo_classe.zip"

CNPJ_IGNORAR = ("ADMIN", "GESTOR", "AUDITOR", "CUSTOD", "CONTROL")
MAX_RESULTADOS = 10


def normalizar(texto) -> str:
    """Remove acentos e deixa em maiúsculas: 'Drýs Ações' -> 'DRYS ACOES'."""
    texto = unicodedata.normalize("NFKD", str(texto))
    return "".join(c for c in texto if not unicodedata.combining(c)).upper()


def baixar_cadastro(forcar: bool = False) -> Path:
    """Baixa o cadastro de fundos, classes e subclasses. Reaproveita se já existir."""
    if ARQUIVO.exists() and not forcar:
        return ARQUIVO
    PASTA_BRUTOS.mkdir(parents=True, exist_ok=True)
    print("Baixando cadastro de fundos da CVM ...")
    resposta = requests.get(URL_CADASTRO, timeout=300)
    resposta.raise_for_status()
    ARQUIVO.write_bytes(resposta.content)
    print(f"Salvo em {ARQUIVO} ({len(resposta.content) / 1e6:.1f} MB)\n")
    return ARQUIVO


def ler_tabelas(caminho_zip: Path) -> dict:
    """Lê todos os CSVs de dentro do ZIP. Devolve {nome_do_arquivo: tabela}."""
    tabelas = {}
    with zipfile.ZipFile(caminho_zip) as z:
        for nome in z.namelist():
            if not nome.lower().endswith(".csv"):
                continue
            for encoding in ("utf-8", "latin-1"):
                try:
                    with z.open(nome) as f:
                        tabelas[nome] = pd.read_csv(f, sep=";", encoding=encoding, dtype=str)
                    break
                except UnicodeDecodeError:
                    continue
    return tabelas


def colunas_para_mostrar(df: pd.DataFrame, col_nome: str) -> list:
    """Escolhe as colunas úteis: CNPJ do próprio fundo/classe, nome, situação e tipo."""
    cnpjs = [
        c for c in df.columns
        if "CNPJ" in c.upper() and not any(k in c.upper() for k in CNPJ_IGNORAR)
    ]
    extras = [c for c in df.columns if any(k in c.upper() for k in ("SITUACAO", "TIPO"))]
    return cnpjs + [col_nome] + extras


def buscar(tabelas: dict, busca: str) -> None:
    """Procura uma busca em todas as tabelas e imprime o que encontrar."""
    palavras = [normalizar(p) for p in busca.split()]
    print("=" * 80)
    print(f"BUSCA: {busca}")
    encontrou = False

    for nome_tabela, df in tabelas.items():
        cols_nome = [c for c in df.columns if "DENOMINA" in c.upper()]
        if not cols_nome:
            continue
        col_nome = cols_nome[0]
        nomes = df[col_nome].map(normalizar)

        filtro = pd.Series(True, index=df.index)
        for palavra in palavras:
            filtro &= nomes.str.contains(palavra, regex=False)

        if "Situacao" in df.columns:
            filtro &= df["Situacao"].eq("Em Funcionamento Normal")

        achados = df.loc[filtro, colunas_para_mostrar(df, col_nome)]
        if achados.empty:
            continue

        encontrou = True
        print(f"\n  [{nome_tabela}] {len(achados)} resultado(s)")
        print(achados.head(MAX_RESULTADOS).to_string(index=False))
        if len(achados) > MAX_RESULTADOS:
            print(f"  ... e mais {len(achados) - MAX_RESULTADOS}. Refine a busca.")

    if not encontrou:
        print("  Nada encontrado. Tente menos palavras ou outra grafia.")
    print()


if __name__ == "__main__":
    buscas = sys.argv[1:]
    if not buscas:
        print(__doc__)
        sys.exit(1)

    tabelas = ler_tabelas(baixar_cadastro())
    for busca in buscas:
        buscar(tabelas, busca)