"""Gerencia a planilha financeira em Excel (.xlsx).

Duas abas:
  - "Registros": cada lançamento (PIX, cartão, salário) em uma linha.
  - "Resumo": totais de receitas, despesas, saldo e por categoria.

Tudo formatado (cabeçalhos em destaque, moeda em Real, colunas ajustadas).
"""

from datetime import datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

CAMINHO_PADRAO = "financas.xlsx"

COLUNAS = [
    "Data/Hora",
    "Tipo",
    "Categoria",
    "Natureza",
    "Valor (R$)",
    "Parcelamento",
    "Forma",
    "Observação",
]

CABECALHO_FILL = PatternFill("solid", fgColor="1F4E78")
CABECALHO_FONT = Font(bold=True, color="FFFFFF", size=11)
RECEITA_FILL = PatternFill("solid", fgColor="E2EFDA")
DESPESA_FILL = PatternFill("solid", fgColor="FCE4E4")
BORDA = Border(*[Side(style="thin", color="D9D9D9")] * 4)
CENTRO = Alignment(horizontal="center", vertical="center")
ESQUERDA = Alignment(horizontal="left", vertical="center")


def garantir_planilha(caminho: str = CAMINHO_PADRAO) -> None:
    caminho = Path(caminho)
    if caminho.exists():
        return
    wb = Workbook()
    ws = wb.active
    ws.title = "Registros"
    for col, nome in enumerate(COLUNAS, start=1):
        cell = ws.cell(row=1, column=col, value=nome)
        cell.fill = CABECALHO_FILL
        cell.font = CABECALHO_FONT
        cell.alignment = CENTRO
        cell.border = BORDA
    ws.freeze_panes = "A2"

    resumo = wb.create_sheet("Resumo")
    resumo["A1"] = "Resumo Financeiro"
    resumo["A1"].font = Font(bold=True, size=14, color="1F4E78")
    wb.save(caminho)


def _linha_vazia(ws) -> int:
    return ws.max_row + 1


def registrar(caminho: str, dados: dict) -> None:
    """Adiciona um lançamento e recalcula o Resumo.

    dados: tipo, categoria, natureza, valor, parcelamento, forma, observacao
    """
    garantir_planilha(caminho)
    wb = load_workbook(caminho)
    ws = wb["Registros"]

    linha = _linha_vazia(ws)
    valores = [
        datetime.now().strftime("%d/%m/%Y %H:%M"),
        dados["tipo"],
        dados["categoria"],
        dados["natureza"],
        round(float(dados["valor"]), 2),
        dados.get("parcelamento", "-"),
        dados.get("forma", "-"),
        dados.get("observacao", ""),
    ]
    for col, val in enumerate(valores, start=1):
        cell = ws.cell(row=linha, column=col, value=val)
        cell.border = BORDA
        cell.alignment = ESQUERDA if col in (3, 8) else CENTRO
        if col == 5:
            cell.number_format = 'R$ #,##0.00'
        if col == 4:
            cell.fill = RECEITA_FILL if val == "Receita" else DESPESA_FILL

    # larguras
    larguras = [18, 10, 24, 11, 14, 14, 12, 30]
    for i, larg in enumerate(larguras, start=1):
        ws.column_dimensions[get_column_letter(i)].width = larg

    _montar_resumo(wb)
    wb.save(caminho)


def _montar_resumo(wb) -> None:
    ws = wb["Registros"]
    resumo = wb["Resumo"]

    receitas = 0.0
    despesas = 0.0
    por_categoria = {}

    for row in ws.iter_rows(min_row=2, values_only=True):
        if not row or row[0] is None:
            continue
        natureza = row[3]
        valor = float(row[4] or 0)
        categoria = row[2]
        if natureza == "Receita":
            receitas += valor
        else:
            despesas += valor
        por_categoria[categoria] = por_categoria.get(categoria, 0.0) + valor

    # limpa a aba resumo (mantém título em A1)
    for row in resumo.iter_rows(min_row=2):
        for cell in row:
            cell.value = None

    saldo = receitas - despesas

    linhas = [
        ("Total de Receitas", receitas, RECEITA_FILL),
        ("Total de Despesas", despesas, DESPESA_FILL),
        ("Saldo", saldo, None),
    ]
    r = 3
    for nome, valor, fill in linhas:
        resumo.cell(row=r, column=1, value=nome).font = Font(bold=True)
        c = resumo.cell(row=r, column=2, value=round(valor, 2))
        c.number_format = 'R$ #,##0.00'
        if fill:
            resumo.cell(row=r, column=1).fill = fill
            c.fill = fill
        r += 1

    r += 1
    resumo.cell(row=r, column=1, value="Por categoria").font = Font(bold=True, size=12, color="1F4E78")
    r += 1
    resumo.cell(row=r, column=1, value="Categoria").font = CABECALHO_FONT
    resumo.cell(row=r, column=1).fill = CABECALHO_FILL
    resumo.cell(row=r, column=2, value="Total (R$)").font = CABECALHO_FONT
    resumo.cell(row=r, column=2).fill = CABECALHO_FILL
    r += 1
    for cat, total in sorted(por_categoria.items(), key=lambda x: -x[1]):
        resumo.cell(row=r, column=1, value=cat)
        cell = resumo.cell(row=r, column=2, value=round(total, 2))
        cell.number_format = 'R$ #,##0.00'
        r += 1

    resumo.column_dimensions["A"].width = 24
    resumo.column_dimensions["B"].width = 16
