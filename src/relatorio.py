"""Relatório: gera os gráficos (PNG) e o Excel formatado a partir das métricas."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # gera imagens sem abrir janelas
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import PercentFormatter
from openpyxl import load_workbook
from openpyxl.drawing.image import Image
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from tratamento import carregar_config

RAIZ = Path(__file__).resolve().parent.parent
PASTA_PROCESSADOS = RAIZ / "dados" / "processados"
PASTA_SAIDA = RAIZ / "saida"
PASTA_GRAFICOS = PASTA_SAIDA / "graficos"
BENCHMARKS = ["CDI", "Ibovespa"]
DIAS_UTEIS_ANO = 252
LIMITE_ALERTA = 0.10

# Paleta (fundos em azul; Ibovespa em laranja; CDI em cinza tracejado)
COR_FUNDO = "#257de0"
COR_IBOV = "#f47230"
COR_CDI = "#666666"
TINTA = "#191919"
TINTA_2 = "#666666"
GRADE = "#e7e7e7"
EIXO = "#c2c2c2"

COLUNAS = {
    "ret_mes": ("Mês", "pct"),
    "ret_ano": ("Ano", "pct"),
    "ret_12m": ("12 meses", "pct"),
    "ret_periodo": ("Período", "pct"),
    "vol_anual": ("Volatilidade (a.a.)", "pct"),
    "drawdown_max": ("Drawdown máx.", "pct"),
    "sharpe": ("Sharpe", "dec"),
    "beta_ibov": ("Beta (Ibov)", "dec"),
    "alfa_anual": ("Alfa (a.a.)", "pct"),
    "pl_mi": ("PL (R$ mi)", "mi"),
    "cotistas": ("Cotistas", "int"),
    "captacao_liq_12m_mi": ("Captação líq. 12m (R$ mi)", "mi"),
}
FORMATOS = {"pct": "0.0%;[Red]-0.0%", "dec": "0.00;[Red]-0.00", "mi": "#,##0.0;[Red]-#,##0.0", "int": "#,##0"}


# ----------------------------------------------------------------------------
# Leitura e preparação
# ----------------------------------------------------------------------------

def carregar_dados() -> tuple[pd.DataFrame, pd.DataFrame]:
    metricas = pd.read_csv(PASTA_PROCESSADOS / "metricas.csv", index_col="nome")
    cotas = pd.read_csv(PASTA_PROCESSADOS / "cotas_ajustadas.csv", index_col=0, parse_dates=True)
    return metricas, cotas


def retorno_anualizado(cotas: pd.DataFrame) -> pd.Series:
    """Retorno no período convertido para taxa ao ano (base 252 dias úteis)."""
    dias = cotas.notna().sum()
    final = cotas.ffill().iloc[-1]
    return final ** (DIAS_UTEIS_ANO / dias) - 1


def ordenar(metricas: pd.DataFrame) -> pd.DataFrame:
    """Fundos do melhor para o pior em 12 meses; benchmarks no final."""
    fundos = metricas.drop(index=BENCHMARKS, errors="ignore").sort_values("ret_12m", ascending=False)
    return pd.concat([fundos, metricas.loc[metricas.index.intersection(BENCHMARKS)]])


def listar_alertas(cotas: pd.DataFrame) -> pd.DataFrame:
    """Variações diárias acima do limite, para a aba de eventos."""
    retornos = cotas.drop(columns=BENCHMARKS, errors="ignore").pct_change()
    pilha = retornos.stack()
    pilha = pilha[pilha.abs() > LIMITE_ALERTA]
    return pd.DataFrame({
        "Data": pilha.index.get_level_values(0).date,
        "Fundo": pilha.index.get_level_values(1),
        "Variação no dia": pilha.values,
    }).sort_values(["Data", "Fundo"])


# ----------------------------------------------------------------------------
# Gráficos
# ----------------------------------------------------------------------------

def pct_br(valor: float) -> str:
    """0.1234 -> '12,3%'"""
    return f"{valor:.1%}".replace(".", ",")


def _afastar_rotulos(fig, rotulos: list, passos: int = 200) -> None:
    """Empurra na vertical os rótulos que se sobrepõem, até não haver colisão."""
    renderer = fig.canvas.get_renderer()
    for _ in range(passos):
        caixas = [r.get_window_extent(renderer).expanded(1.02, 1.15) for r in rotulos]
        colidiu = False
        for i in range(len(rotulos)):
            for j in range(i + 1, len(rotulos)):
                if caixas[i].overlaps(caixas[j]):
                    colidiu = True
                    baixo, cima = (i, j) if caixas[i].y0 <= caixas[j].y0 else (j, i)
                    for k, passo in ((baixo, -1.5), (cima, 1.5)):
                        x, y = rotulos[k].get_position()
                        rotulos[k].set_position((x, y + passo))
        if not colidiu:
            break


def _estilo_eixo(ax) -> None:
    ax.set_facecolor("white")
    for lado in ("top", "right"):
        ax.spines[lado].set_visible(False)
    for lado in ("left", "bottom"):
        ax.spines[lado].set_color(EIXO)
    ax.tick_params(colors=TINTA_2, labelsize=9)
    ax.grid(True, color=GRADE, linewidth=0.8)
    ax.set_axisbelow(True)


def grafico_ranking(metricas: pd.DataFrame, destino: Path, periodo: str) -> None:
    """Barras horizontais com o retorno em 12 meses, com CDI e Ibovespa como referência."""
    fundos = metricas.drop(index=BENCHMARKS, errors="ignore")["ret_12m"].sort_values()
    fig, ax = plt.subplots(figsize=(9, 0.45 * len(fundos) + 1.6), dpi=150)
    _estilo_eixo(ax)
    ax.grid(axis="y", visible=False)

    ax.barh(fundos.index, fundos.values, color=COR_FUNDO, height=0.6)
    ax.axvline(0, color=EIXO, linewidth=1)
    for nome, cor, estilo in [("CDI", COR_CDI, "--"), ("Ibovespa", COR_IBOV, "-")]:
        if nome in metricas.index:
            valor = metricas.loc[nome, "ret_12m"]
            ax.axvline(valor, color=cor, linewidth=1.5, linestyle=estilo, label=f"{nome}: {pct_br(valor)}")
    ax.legend(loc="best", frameon=False, fontsize=9, labelcolor=TINTA)

    ax.xaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax.tick_params(axis="y", labelcolor=TINTA, labelsize=10)
    ax.set_title(f"Retorno em 12 meses até {periodo}", loc="left", fontsize=12, color=TINTA, pad=10)
    fig.tight_layout()
    fig.savefig(destino, facecolor="white")
    plt.close(fig)


def grafico_risco_retorno(metricas: pd.DataFrame, ret_anual: pd.Series, destino: Path) -> None:
    """Dispersão: volatilidade (x) contra retorno anualizado (y)."""
    fig, ax = plt.subplots(figsize=(9, 6), dpi=150)
    _estilo_eixo(ax)

    rotulos = []
    for nome in metricas.index:
        x, y = metricas.loc[nome, "vol_anual"], ret_anual.get(nome, np.nan)
        if pd.isna(y):
            continue
        cor = {"CDI": COR_CDI, "Ibovespa": COR_IBOV}.get(nome, COR_FUNDO)
        ax.scatter(x, y, s=60, color=cor, edgecolor="white", linewidth=1.5, zorder=3)
        rotulos.append(ax.annotate(nome, (x, y), xytext=(7, 0), textcoords="offset points",
                                   fontsize=9, color=TINTA, va="center"))

    ax.axhline(0, color=EIXO, linewidth=1)
    ax.xaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax.set_xlabel("Volatilidade anualizada", color=TINTA_2, fontsize=10)
    ax.set_ylabel("Retorno anualizado", color=TINTA_2, fontsize=10)
    ax.set_xlim(left=-0.01)
    ax.set_title("Risco x retorno no período", loc="left", fontsize=12, color=TINTA)
    fig.tight_layout()
    _afastar_rotulos(fig, rotulos)
    fig.savefig(destino, facecolor="white")
    plt.close(fig)


def grafico_acumulado(cotas: pd.DataFrame, ordem: list, destino: Path) -> None:
    """Pequenos múltiplos: cada fundo contra Ibovespa e CDI, na mesma escala."""
    acumulado = cotas.ffill() - 1
    fundos = [f for f in ordem if f in acumulado.columns and f not in BENCHMARKS]
    colunas = 2 if len(fundos) <= 4 else 3 if len(fundos) <= 9 else 4
    linhas = int(np.ceil(len(fundos) / colunas))

    fig, eixos = plt.subplots(linhas, colunas, figsize=(4 * colunas, 2.6 * linhas + 0.8),
                              dpi=150, sharex=True, sharey=True, squeeze=False)
    for ax, nome in zip(eixos.flat, fundos):
        _estilo_eixo(ax)
        if "CDI" in acumulado:
            ax.plot(acumulado.index, acumulado["CDI"], color=COR_CDI, linewidth=1.2, linestyle="--")
        if "Ibovespa" in acumulado:
            ax.plot(acumulado.index, acumulado["Ibovespa"], color=COR_IBOV, linewidth=1.2)
        ax.plot(acumulado.index, acumulado[nome], color=COR_FUNDO, linewidth=2)
        ax.set_title(nome, loc="left", fontsize=10, color=TINTA)
        ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
        ax.tick_params(axis="x", labelrotation=0, labelsize=8)
    for ax in list(eixos.flat)[len(fundos):]:
        ax.set_visible(False)
    for i, ax in enumerate(eixos.flat):
        ax.xaxis.set_major_locator(matplotlib.dates.MonthLocator(bymonth=[1, 7]))
        ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%m/%y"))
        if i < len(fundos) and i + colunas >= len(fundos):  # último painel da coluna
            ax.tick_params(axis="x", labelbottom=True)

    legenda = [plt.Line2D([], [], color=COR_FUNDO, linewidth=2, label="Fundo"),
               plt.Line2D([], [], color=COR_IBOV, linewidth=1.2, label="Ibovespa"),
               plt.Line2D([], [], color=COR_CDI, linewidth=1.2, linestyle="--", label="CDI")]
    fig.legend(handles=legenda, loc="upper right", ncol=3, frameon=False, fontsize=9,
               labelcolor=TINTA_2, bbox_to_anchor=(0.99, 0.995))
    fig.suptitle("Rentabilidade acumulada no período", x=0.01, ha="left", fontsize=12, color=TINTA)
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    fig.savefig(destino, facecolor="white")
    plt.close(fig)


# ----------------------------------------------------------------------------
# Excel
# ----------------------------------------------------------------------------

def formatar_tabela(ws, linha_cab: int, n_linhas: int, formatos: list, largura_1: int = 28) -> None:
    """Cabeçalho destacado, formatos numéricos, larguras e painel congelado."""
    cab_fill = PatternFill("solid", fgColor="1F3A5F")
    for celula in ws[linha_cab]:
        celula.font = Font(bold=True, color="FFFFFF")
        celula.fill = cab_fill
        celula.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[linha_cab].height = 32

    for i, fmt in enumerate(formatos, start=2):
        for linha in range(linha_cab + 1, linha_cab + 1 + n_linhas):
            ws.cell(linha, i).number_format = fmt
            ws.cell(linha, i).alignment = Alignment(horizontal="right")
        ws.column_dimensions[get_column_letter(i)].width = 14
    ws.column_dimensions["A"].width = largura_1
    ws.freeze_panes = ws.cell(linha_cab + 1, 2)


def gerar_excel(metricas: pd.DataFrame, cotas: pd.DataFrame, alertas: pd.DataFrame,
                config: dict, graficos: list, destino: Path, inicio: str, fim: str) -> None:
    tabela = metricas[list(COLUNAS)].rename(columns={k: v[0] for k, v in COLUNAS.items()})
    tabela.index.name = "Fundo"
    ajustes = pd.DataFrame(config.get("ajustes") or [], columns=["fundo", "data", "motivo"])
    ajustes.columns = ["Fundo", "Data", "Motivo"]

    linha_tabela = 4
    with pd.ExcelWriter(destino, engine="openpyxl") as escritor:
        tabela.to_excel(escritor, sheet_name="Resumo", startrow=linha_tabela - 1)
        cotas.to_excel(escritor, sheet_name="Cotas (base 1)", index_label="Data")
        alertas.to_excel(escritor, sheet_name="Eventos", index=False, startrow=1)
        ajustes.to_excel(escritor, sheet_name="Eventos", index=False,
                         startrow=len(alertas) + 5)

    wb = load_workbook(destino)

    ws = wb["Resumo"]
    ws["A1"] = "Comparativo de fundos de ações"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = (f"Período: {inicio} a {fim}. Fontes: CVM (informe diário), Banco Central (CDI), "
                "Yahoo Finance (Ibovespa). Retornos pela cota, líquidos de taxas e brutos de impostos.")
    ws["A2"].font = Font(italic=True, color="666666")
    formatar_tabela(ws, linha_tabela, len(tabela), [FORMATOS[v[1]] for v in COLUNAS.values()])
    for linha in range(linha_tabela + 1, linha_tabela + 1 + len(tabela)):
        if ws.cell(linha, 1).value in BENCHMARKS:
            for celula in ws[linha]:
                celula.font = Font(italic=True, color="666666")
                celula.fill = PatternFill("solid", fgColor="F2F2F2")

    ws = wb["Cotas (base 1)"]
    formatar_tabela(ws, 1, len(cotas), ["0.0000"] * cotas.shape[1], largura_1=12)
    for linha in range(2, len(cotas) + 2):
        ws.cell(linha, 1).number_format = "dd/mm/yyyy"

    ws = wb["Eventos"]
    ws["A1"] = f"Variações diárias acima de ±{LIMITE_ALERTA:.0%} (conferir se há evento de mercado ou do fundo)"
    ws["A1"].font = Font(bold=True)
    formatar_tabela(ws, 2, len(alertas), ["@", "0.0%;[Red]-0.0%"], largura_1=12)
    ws.column_dimensions["B"].width = 28
    for linha in range(3, len(alertas) + 3):
        ws.cell(linha, 1).number_format = "dd/mm/yyyy"
    linha_aj = len(alertas) + 5
    ws.cell(linha_aj, 1, "Ajustes aplicados no cálculo (retorno do dia neutralizado)").font = Font(bold=True)
    formatar_tabela(ws, linha_aj + 1, len(ajustes), ["@", "@"], largura_1=12)
    ws.column_dimensions["C"].width = 80
    ws.freeze_panes = None

    ws = wb.create_sheet("Gráficos", 1)
    linha = 1
    for caminho in graficos:
        imagem = Image(str(caminho))
        escala = 720 / imagem.width
        imagem.width, imagem.height = imagem.width * escala, imagem.height * escala
        ws.add_image(imagem, f"A{linha}")
        linha += int(imagem.height / 20) + 2

    wb.save(destino)


# ----------------------------------------------------------------------------

def main() -> None:
    config = carregar_config()
    metricas, cotas = carregar_dados()
    metricas = ordenar(metricas)
    inicio = (cotas.index[0] - pd.offsets.BDay(1)).strftime("%d/%m/%Y")
    fim = cotas.index[-1].strftime("%d/%m/%Y")
    periodo = cotas.index[-1].strftime("%m/%Y")

    PASTA_GRAFICOS.mkdir(parents=True, exist_ok=True)
    graficos = [PASTA_GRAFICOS / "1_retorno_12m.png",
                PASTA_GRAFICOS / "2_rentabilidade_acumulada.png",
                PASTA_GRAFICOS / "3_risco_retorno.png"]
    grafico_ranking(metricas, graficos[0], periodo)
    grafico_acumulado(cotas, list(metricas.index), graficos[1])
    grafico_risco_retorno(metricas, retorno_anualizado(cotas), graficos[2])
    print(f"Gráficos salvos em {PASTA_GRAFICOS}")

    destino = PASTA_SAIDA / f"relatorio_fundos_{cotas.index[-1]:%Y-%m}.xlsx"
    gerar_excel(metricas, cotas, listar_alertas(cotas), config, graficos, destino, inicio, fim)
    print(f"Relatório salvo em {destino}")


if __name__ == "__main__":
    main()