"""Tratamento: junta vários meses do informe diário e filtra os fundos do config.yaml."""

from pathlib import Path
import re

import pandas as pd
import requests
import yaml

from coleta import baixar_informe_diario, ler_informe_diario

RAIZ = Path(__file__).resolve().parent.parent
ARQUIVO_CONFIG = RAIZ / "config.yaml"
PASTA_PROCESSADOS = RAIZ / "dados" / "processados"
ARQUIVO_SAIDA = PASTA_PROCESSADOS / "informe_diario_fundos.csv"

COLUNAS_NUMERICAS = ["VL_TOTAL", "VL_QUOTA", "VL_PATRIM_LIQ", "CAPTC_DIA", "RESG_DIA"]
COLUNAS_SAIDA = ["NOME", "CNPJ", "ID_SUBCLASSE", "DT_COMPTC", "VL_QUOTA",
                 "VL_PATRIM_LIQ", "VL_TOTAL", "CAPTC_DIA", "RESG_DIA", "NR_COTST"]
# Arquivos mais antigos usam nomes de coluna anteriores à Resolução CVM 175
RENOMEAR = {"CNPJ_FUNDO": "CNPJ_FUNDO_CLASSE", "TP_FUNDO": "TP_FUNDO_CLASSE"}


def so_digitos(cnpj) -> str:
    """Padroniza o CNPJ: '00.017.024/0001-53' e '00017024000153' viram '00017024000153'."""
    return re.sub(r"\D", "", str(cnpj)).zfill(14)


def carregar_config(caminho: Path = ARQUIVO_CONFIG) -> dict:
    """Lê o config.yaml com a lista de fundos e o período."""
    with open(caminho, encoding="utf-8") as f:
        return yaml.safe_load(f)


def meses_do_periodo(inicio: str, fim: str) -> list:
    """'2024-12' até '2025-02' -> [(2024, 12), (2025, 1), (2025, 2)]"""
    return [(p.year, p.month) for p in pd.period_range(inicio, fim, freq="M")]


def processar_mes(ano: int, mes: int, cnpjs: set) -> pd.DataFrame | None:
    """Baixa (se preciso) e lê um mês, devolvendo só as linhas dos fundos escolhidos."""
    try:
        caminho = baixar_informe_diario(ano, mes)
    except requests.HTTPError as erro:
        print(f"  ! {ano}-{mes:02d} indisponível (erro {erro.response.status_code}), pulando.")
        return None

    df = ler_informe_diario(caminho).rename(columns=RENOMEAR)
    df["CNPJ"] = df["CNPJ_FUNDO_CLASSE"].map(so_digitos)
    return df[df["CNPJ"].isin(cnpjs)]


def converter_tipos(df: pd.DataFrame) -> pd.DataFrame:
    """Transforma texto em data e número, e trata a subclasse vazia."""
    df = df.copy()
    df["DT_COMPTC"] = pd.to_datetime(df["DT_COMPTC"])
    for coluna in COLUNAS_NUMERICAS:
        df[coluna] = pd.to_numeric(df[coluna], errors="coerce")
    df["NR_COTST"] = pd.to_numeric(df["NR_COTST"], errors="coerce").astype("Int64")
    if "ID_SUBCLASSE" not in df.columns:
        df["ID_SUBCLASSE"] = ""
    df["ID_SUBCLASSE"] = df["ID_SUBCLASSE"].fillna("")
    return df


def montar_base(config: dict) -> pd.DataFrame:
    """Junta todos os meses do período em uma única tabela limpa."""
    nomes = {so_digitos(f["cnpj"]): f["nome"] for f in config["fundos"]}
    meses = meses_do_periodo(config["periodo"]["inicio"], config["periodo"]["fim"])
    print(f"Processando {len(meses)} meses para {len(nomes)} fundos...\n")

    partes = []
    for ano, mes in meses:
        parte = processar_mes(ano, mes, set(nomes))
        if parte is not None:
            print(f"  {ano}-{mes:02d}: {len(parte)} linhas dos fundos escolhidos")
            partes.append(parte)

    if not partes:
        raise RuntimeError("Nenhum mês foi processado. Verifique o período no config.yaml.")

    base = converter_tipos(pd.concat(partes, ignore_index=True))
    base["NOME"] = base["CNPJ"].map(nomes)
    base = (
        base.drop_duplicates(subset=["CNPJ", "ID_SUBCLASSE", "DT_COMPTC"], keep="last")
        .sort_values(["NOME", "ID_SUBCLASSE", "DT_COMPTC"])
        .reset_index(drop=True)
    )
    return base[COLUNAS_SAIDA]


def mostrar_resumo(base: pd.DataFrame, config: dict) -> None:
    """Mostra, por fundo, o período coberto e os últimos valores."""
    resumo = base.groupby(["NOME", "ID_SUBCLASSE"]).agg(
        inicio=("DT_COMPTC", "min"),
        fim=("DT_COMPTC", "max"),
        dias=("DT_COMPTC", "count"),
        ultima_cota=("VL_QUOTA", "last"),
        pl_mi=("VL_PATRIM_LIQ", lambda s: s.iloc[-1] / 1e6),
    )
    resumo["inicio"] = resumo["inicio"].dt.date
    resumo["fim"] = resumo["fim"].dt.date
    print("\nResumo por fundo (PL em R$ milhões):")
    print(resumo.round(2).to_string())

    faltando = [f["nome"] for f in config["fundos"] if f["nome"] not in set(base["NOME"])]
    if faltando:
        print(f"\nATENÇÃO: sem dados para {faltando}. Confira o CNPJ no config.yaml.")


if __name__ == "__main__":
    config = carregar_config()
    base = montar_base(config)

    PASTA_PROCESSADOS.mkdir(parents=True, exist_ok=True)
    base.to_csv(ARQUIVO_SAIDA, index=False)
    print(f"\nSalvo em {ARQUIVO_SAIDA} ({len(base):,} linhas)")

    mostrar_resumo(base, config)