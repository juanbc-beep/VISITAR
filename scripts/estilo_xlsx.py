#!/usr/bin/env python3
"""La marca de VISITAR en los libros de Excel que se le mandan al usuario.

Estaba escrita dentro de `verificar_nbu2026.py` y el segundo libro la iba a copiar:
dos copias del mismo teal que se separan en el primer retoque. Acá vive una sola vez.

Un libro de estos se abre en el teléfono, se imprime y se reenvía, así que: sin
líneas de grilla, título y bajada en las dos primeras filas (qué es y de dónde sale),
encabezado fijo con autofiltro, y el estado en una columna de color propio para que
se encuentre de un vistazo sin leer fila por fila.
"""
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

TEAL = 'FF0D7A86'; TEAL_INK = 'FF0A5A63'; SOFT = 'FFD6ECEE'
TINTA = 'FF1B2A2E'; GRIS = 'FF6B7A7E'
AMBAR = 'FFFFF4D6'; AMBAR_TX = 'FF8A5A00'
ROJO = 'FFFDE7E9'; ROJO_TX = 'FF9B1C2E'
VERDE = 'FFE8F5EC'; VERDE_TX = 'FF14612F'
AZUL = 'FFEAF2FB'; AZUL_TX = 'FF1A4E8A'
BLANCO = 'FFFFFFFF'; LINEA = 'FFDCE4E6'; BANDA = 'FFF7FAFA'

F = lambda c: PatternFill('solid', fgColor=c)
_thin = Side(style='thin', color=LINEA)
BOX = Border(left=_thin, right=_thin, top=_thin, bottom=_thin)
BOT = Border(bottom=_thin)

SI = 'Sí'; NO = '—'
sino = lambda b: SI if b else NO
f2 = lambda v: None if v is None else float(v)


def libro():
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    return wb


def hoja(wb, nombre, cols, filas, titulo, bajada, anchos=None, congelar='A5'):
    ws = wb.create_sheet(nombre)
    ws.sheet_properties.tabColor = TEAL[2:]
    ws.sheet_view.showGridLines = False
    ws['A1'] = titulo; ws['A1'].font = Font(name='Segoe UI Semibold', size=15, color=TEAL_INK)
    ws['A2'] = bajada; ws['A2'].font = Font(name='Segoe UI', size=9.5, color=GRIS)
    ws.row_dimensions[1].height = 24; ws.row_dimensions[2].height = 16
    ws.row_dimensions[3].height = 6
    hr = 4
    for j, c in enumerate(cols, 1):
        cel = ws.cell(row=hr, column=j, value=c)
        cel.font = Font(name='Segoe UI Semibold', size=9.5, color=BLANCO)
        cel.fill = F(TEAL)
        cel.alignment = Alignment(vertical='center', horizontal='center', wrap_text=True)
        cel.border = BOX
    ws.row_dimensions[hr].height = 30
    for i, fila in enumerate(filas):
        for j, v in enumerate(fila, 1):
            cel = ws.cell(row=hr + 1 + i, column=j, value=v)
            cel.font = Font(name='Segoe UI', size=9.5, color=TINTA)
            cel.border = BOX
            cel.alignment = Alignment(vertical='center', wrap_text=False)
            if isinstance(v, float):
                cel.number_format = '0.##'
    if anchos:
        for j, w in enumerate(anchos, 1):
            ws.column_dimensions[get_column_letter(j)].width = w
    ws.freeze_panes = congelar
    if filas:
        ws.auto_filter.ref = f'A{hr}:{get_column_letter(len(cols))}{hr + len(filas)}'
    return ws, hr


def pinta(ws, hr, nfilas, col, mapa):
    """Colorea una columna según su texto: el estado se ve sin leer la fila."""
    for i in range(nfilas):
        cel = ws.cell(row=hr + 1 + i, column=col)
        if cel.value in mapa:
            bg, tx = mapa[cel.value]
            cel.fill = F(bg)
            cel.font = Font(name='Segoe UI Semibold', size=9, color=tx)
            cel.alignment = Alignment(vertical='center', horizontal='center', wrap_text=True)


def banda(ws, hr, nfilas, ncols):
    for i in range(nfilas):
        if i % 2:
            for j in range(1, ncols + 1):
                c = ws.cell(row=hr + 1 + i, column=j)
                if c.fill.fgColor.rgb in (None, '00000000'):
                    c.fill = F(BANDA)
