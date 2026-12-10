#!/usr/bin/env python3
"""¿Qué prácticas tienen cobertura P.M.O. y qué dice el Único de cada una?

El NBU 2026 trae la cobertura en la última columna de su tabla, rotulada
«Frecuencia»: dice **PMO** o **PE** para cada determinación (y GESTION en las
cuatro de gestión administrativa). El Nomenclador Único de VISITAR la trae por
otro lado: pegada al nombre de la práctica, entre paréntesis, como «(NO PMO AF
AA)» o «(PMO AA)». Son dos fuentes distintas que tienen que decir lo mismo y no
lo dicen: el UROCULTIVO figura en P.M.O. en el NBU desde antes de esta
actualización y el Único lo marca «NO PMO».

⚠️ Lo que este libro NO hace: cambiar el marcador. El marcador es texto literal
de la planilla del convenio, y si el convenio decidió que una práctica queda
fuera del P.M.O. eso no es un error de tipeo que se corrige solo. El libro
ordena los desajustes por su causa, que es lo que decide qué hacer con cada uno,
y deja la columna «Tu decisión» para que la respuesta venga del usuario.

    python3 scripts/verificar_pmo_2026.py [salida.xlsx]
"""
import json, sys, os, re, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from estilo_xlsx import (libro, hoja, pinta, banda, F, Font, Alignment,
                         TEAL, TEAL_INK, SOFT, TINTA, GRIS, AMBAR, AMBAR_TX,
                         ROJO, ROJO_TX, VERDE, VERDE_TX, AZUL, AZUL_TX, BLANCO,
                         SI, NO, sino, f2)

OUT = sys.argv[1] if len(sys.argv) > 1 else "docs/VERIFICACION_PMO_2026.xlsx"
OV = json.load(open("data/nbu_2026_overlay.json", encoding="utf-8"))
R = json.load(open("data/nbu_db.json", encoding="utf-8"))["codigos"]
# La base de antes de la actualización. Es la única forma de contestar la
# pregunta que decide todo: ¿la movió CUBRA en 2026, o el desajuste ya estaba?
BAK = json.load(open("data/nbu_db.json.bak", encoding="utf-8"))["codigos"] \
    if os.path.exists("data/nbu_db.json.bak") else {}
P26 = OV["nbu"]          # las 1.616 determinaciones del PDF 2026, con su sección

COB = {"PMO": "P.M.O.", "PE": "Práctica Especial", "GESTION": "Gestión Adm."}


def marcador(rec):
    """PMO / NO PMO según el marcador literal de la planilla del Único."""
    m = rec.get("marcador_unico") or ""
    if "NO PMO" in m:
        return "NO PMO"
    return "PMO" if m.startswith("PMO") else None


# Un destino «más amplio» que la práctica del Único: módulo, «c/u», «x cada»,
# screening o panel. Importa porque heredar el P.M.O. de un código que cubre un
# grupo entero no es lo mismo que leerlo de la práctica puntual: el nomenclador
# le da cobertura al grupo, y que la específica entre o no es interpretación.
AMPLIO = re.compile(r'\b(MODULO|MÓDULO|c/u|x\s*cada|screening|PANEL|varias|TOTAL(ES)?)\b', re.I)
compartido = collections.Counter(
    (r.get("equivalencia") or {}).get("code")
    for r in R.values() if r.get("unico_tipo") == "lab" and (r.get("equivalencia") or {}).get("code"))

A, B, C, D, E, SIN = [], [], [], [], [], []
for r in R.values():
    if r.get("unico_tipo") != "lab":
        continue
    uni = marcador(r)
    n = r.get("nbu2026") or {}
    eq = (r.get("equivalencia") or {}).get("code")
    sec = n.get("seccion")
    det = n.get("determinacion_2026")
    if not n.get("equivalente"):
        SIN.append([r["code"], r["nombre"], r.get("marcador_unico"), ""])
        continue
    if uni == "NO PMO" and sec == "PMO":
        eq_ant = r.get("equivalencia_edicion_anterior", eq)
        sec_ant = (BAK.get(eq_ant) or {}).get("seccion") if eq_ant else None
        amplio = sino(bool(AMPLIO.search(det or "")) or compartido[eq] > 1)
        fila = [r["code"], r["nombre"], r.get("marcador_unico"), eq, det,
                f2(n.get("ub_unico_2026")), n.get("pagina"), amplio, ""]
        if eq_ant != eq:
            B.append(fila[:7] + [eq_ant, COB.get(sec_ant, "—"), amplio, ""])
        elif eq not in BAK:
            D.append(fila)
        elif sec_ant == "PE":
            C.append(fila)
        else:
            A.append(fila)
    elif uni == "PMO" and sec in ("PE", "GESTION"):
        eq_ant = r.get("equivalencia_edicion_anterior", eq)
        sec_ant = (BAK.get(eq_ant) or {}).get("seccion") if eq_ant else None
        E.append([r["code"], r["nombre"], r.get("marcador_unico"), eq, det,
                  COB[sec], eq_ant if eq_ant != eq else "—",
                  COB.get(sec_ant, "—"),
                  # Lo que explica el caso: el número viejo sigue existiendo en
                  # 2026 pero nombrando OTRA práctica, así que la cobertura que
                  # el Único leía de él ya no es la de esta determinación.
                  ((P26.get(eq_ant) or {}).get("determinacion") or "(no está en 2026)")
                  if eq_ant and eq_ant != eq else "—",
                  n.get("pagina"), ""])
for lst in (A, B, C, D, E, SIN):
    lst.sort(key=lambda x: x[0])

wb = libro()

# ===================== 1. Resumen =====================
ws = wb.create_sheet("Resumen"); ws.sheet_view.showGridLines = False
ws.sheet_properties.tabColor = TEAL_INK[2:]
for col, w in (('A', 3), ('B', 50), ('C', 10), ('D', 92)):
    ws.column_dimensions[col].width = w
ws['B2'] = "Cobertura P.M.O. · NBU 2026 contra el Nomenclador Único"
ws['B2'].font = Font(name='Segoe UI Semibold', size=18, color=TEAL_INK)
ws['B3'] = ("El NBU 2026 trae la cobertura en la columna «Frecuencia» de su tabla (PMO / PE). "
            "El Único la trae pegada al nombre, entre paréntesis. Esto compara las dos.")
ws['B3'].font = Font(name='Segoe UI', size=10, color=GRIS)
ws.row_dimensions[2].height = 28


def bloque(fila, titulo, filas):
    ws.cell(row=fila, column=2, value=titulo).font = Font(
        name='Segoe UI Semibold', size=11, color=BLANCO)
    for col in (2, 3, 4):
        ws.cell(row=fila, column=col).fill = F(TEAL)
    ws.row_dimensions[fila].height = 20
    for i, (k, v, nota) in enumerate(filas, 1):
        rr = fila + i
        ws.cell(row=rr, column=2, value=k).font = Font(name='Segoe UI', size=10, color=TINTA)
        c = ws.cell(row=rr, column=3, value=v)
        c.font = Font(name='Segoe UI Semibold', size=11, color=TEAL_INK)
        c.alignment = Alignment(horizontal='center')
        ws.cell(row=rr, column=4, value=nota).font = Font(name='Segoe UI', size=9.5, color=GRIS)
        if i % 2:
            for col in (2, 3, 4):
                ws.cell(row=rr, column=col).fill = F('FFF7FAFA')
    return fila + len(filas) + 2


sec26 = collections.Counter(p["seccion"] for p in P26.values())
movidas = [(k, r["nombre"], (BAK.get(k) or {}).get("seccion"), r.get("seccion"))
           for k, r in R.items()
           if r.get("nomenclador") == "NBU" and (BAK.get(k) or {}).get("seccion")
           and r.get("seccion") and (BAK[k]["seccion"] != r["seccion"])]
lab = [r for r in R.values() if r.get("unico_tipo") == "lab"]
f = bloque(5, "  LA COBERTURA EN EL NBU 2026 (del PDF oficial)", [
    ("Determinaciones en P.M.O.", sec26["PMO"], "columna «Frecuencia» = PMO · hoja «NBU 2026 · las P.M.O.»"),
    ("Determinaciones en Prácticas Especiales", sec26["PE"], "columna «Frecuencia» = PE"),
    ("Gestión administrativa", sec26["GESTION"], "las cuatro del final del nomenclador"),
])
f = bloque(f, "  ⚠️ LO QUE LA ACTUALIZACIÓN 2026 CAMBIÓ DE LA COBERTURA", [
    ("Códigos que CUBRA movió entre P.M.O. y P.E.", len(movidas),
     "sobre %d determinaciones: la 2026 **no** rehizo el P.M.O." % len(P26)),
] + [("   · %s %s" % (k, (nom or "")[:40]), "%s → %s" % (a, b), "ese número cambió de sección en 2026")
     for k, nom, a, b in movidas[:5]])
f = bloque(f, "  EL MARCADOR DEL ÚNICO (planilla del convenio)", [
    ("Prácticas del Único de laboratorio", len(lab), "las mismas en el Excel y en la app: 0 divergencias"),
    ("Marcadas «PMO»", sum(1 for r in lab if marcador(r) == "PMO"), "PMO AA · PMO AM · PMO BF NC"),
    ("Marcadas «NO PMO»", sum(1 for r in lab if marcador(r) == "NO PMO"), "NO PMO BF NC · NO PMO AF AM · NO PMO AF AA"),
    ("Sin marcador", sum(1 for r in lab if marcador(r) is None), "la planilla no trae paréntesis en esas filas"),
])
f = bloque(f, "  LOS DESAJUSTES, ORDENADOS POR CAUSA", [
    ("A · Dice «NO PMO» y ya era P.M.O. antes de 2026", len(A),
     "el desajuste NO lo trajo la actualización: viene de la planilla del Único. Acá está el UROCULTIVO"),
    ("B · Dice «NO PMO» y el 2026 la reapuntó a un código P.M.O.", len(B),
     "la cobertura cambió por la reequivalencia, no porque CUBRA moviera la práctica"),
    ("C · Dice «NO PMO» y CUBRA la pasó de P.E. a P.M.O. en 2026", len(C),
     "el único caso en que la actualización, por sí sola, le da cobertura"),
    ("D · Dice «NO PMO» y su equivalente es nuevo en 2026", len(D),
     "no existía antes: no hay con qué comparar"),
    ("E · Dice «PMO» y el 2026 la pone fuera del P.M.O.", len(E),
     "el sentido inverso: la app podría estar informando cobertura que el nomenclador no da"),
    ("Sin equivalente en el NBU 2026", len(SIN),
     "no se puede verificar: el 2026 no trae un código para esa práctica del Único"),
])
ws.cell(row=f, column=2, value="  CÓMO SE LEE ESTO").font = Font(
    name='Segoe UI Semibold', size=11, color=BLANCO)
for col in (2, 3, 4):
    ws.cell(row=f, column=col).fill = F(TEAL)
nota = ("El marcador del Único NO se cambió. Es texto literal de la planilla del convenio, y que una "
        "práctica quede fuera del P.M.O. puede ser una decisión del financiador, no un error de tipeo. "
        "Escribí «SÍ» en «Tu decisión» de cada fila que haya que alinear al NBU 2026 y se aplica; lo que "
        "quede en blanco no se toca. Si el criterio es parejo —«todo lo que el NBU 2026 marca P.M.O. va "
        "P.M.O. en el Único»— alcanza con decirlo y se aplican las %d filas de A, B, C y D juntas."
        % (len(A) + len(B) + len(C) + len(D)))
c = ws.cell(row=f + 1, column=2, value=nota)
c.font = Font(name='Segoe UI', size=10, color=TINTA)
c.alignment = Alignment(wrap_text=True, vertical='top')
ws.merge_cells(start_row=f + 1, start_column=2, end_row=f + 4, end_column=4)

# ===================== 2. A · desajuste viejo =====================
ws, hr = hoja(wb, "A · ya era PMO antes",
              ["Código Único", "Práctica", "Marcador del Único", "Equivale al NBU",
               "Determinación 2026", "U.B.", "Pág. PDF",
               "¿El destino es más amplio?", "Tu decisión"], A,
              "Dice «NO PMO» y el NBU ya la tenía en P.M.O. antes de 2026",
              "%d prácticas. La actualización 2026 no tiene nada que ver: el desajuste viene de la "
              "planilla del Único. Son las más claras de corregir." % len(A),
              [13, 44, 17, 13, 42, 8, 9, 13, 14])
pinta(ws, hr, len(A), 8, {SI: (AMBAR, AMBAR_TX), NO: (VERDE, VERDE_TX)})
banda(ws, hr, len(A), 9)

# ===================== 3. B · cambió por la reequivalencia =====================
ws, hr = hoja(wb, "B · por la reequivalencia",
              ["Código Único", "Práctica", "Marcador del Único", "Equivale al NBU",
               "Determinación 2026", "U.B.", "Pág. PDF", "Antes equivalía a",
               "Y eso era…", "¿El destino es más amplio?", "Tu decisión"], B,
              "Dice «NO PMO» y el 2026 la reapuntó a un código que sí está en P.M.O.",
              "%d prácticas. La cobertura cambia por la reequivalencia, no porque CUBRA moviera la "
              "práctica. Mirar la columna «¿destino más amplio?»: heredar el P.M.O. de un código que "
              "cubre un grupo entero (un módulo, un «c/u», un screening) no es lo mismo que leerlo de "
              "la práctica puntual." % len(B),
              [13, 42, 17, 13, 40, 8, 9, 13, 15, 13, 14])
pinta(ws, hr, len(B), 10, {SI: (AMBAR, AMBAR_TX), NO: (VERDE, VERDE_TX)})
banda(ws, hr, len(B), 11)

# ===================== 4. C y D =====================
for nombre, filas, titulo, bajada in (
    ("C · CUBRA la movió", C,
     "Dice «NO PMO» y CUBRA la pasó de P.E. a P.M.O. en la edición 2026",
     "Las únicas en que la actualización, por sí sola, le da cobertura a la práctica."),
    ("D · equivalente nuevo", D,
     "Dice «NO PMO» y su equivalente del NBU es nuevo en 2026",
     "No existía en la edición anterior, así que no hay con qué comparar: la cobertura la fija el 2026."),
):
    ws, hr = hoja(wb, nombre,
                  ["Código Único", "Práctica", "Marcador del Único", "Equivale al NBU",
                   "Determinación 2026", "U.B.", "Pág. PDF",
                   "¿El destino es más amplio?", "Tu decisión"], filas,
                  titulo, "%d prácticas. %s" % (len(filas), bajada),
                  [13, 44, 17, 13, 42, 8, 9, 13, 14])
    if filas:
        pinta(ws, hr, len(filas), 8, {SI: (AMBAR, AMBAR_TX), NO: (VERDE, VERDE_TX)})
        banda(ws, hr, len(filas), 9)

# ===================== 5. E · el sentido inverso =====================
ws, hr = hoja(wb, "E · dice PMO y el 2026 no",
              ["Código Único", "Práctica", "Marcador del Único", "Equivale al NBU",
               "Determinación 2026", "El 2026 la pone en", "Antes equivalía a",
               "Y eso era…", "Ese número, en 2026, es", "Pág. PDF", "Tu decisión"], E,
              "Dice «PMO» y el NBU 2026 la deja fuera del P.M.O.",
              "%d práctica. Este sentido importa más que el otro: la app podría estar informando una "
              "cobertura que el nomenclador no da, y eso se ve en una autorización rechazada. Mirar la "
              "columna «ese número, en 2026, es»: el P.M.O. que el Único leía venía de un número que "
              "hoy nombra otra práctica." % len(E),
              [13, 38, 16, 13, 38, 16, 13, 14, 42, 9, 14])
if E:
    pinta(ws, hr, len(E), 6, {"Práctica Especial": (ROJO, ROJO_TX), "Gestión Adm.": (AZUL, AZUL_TX)})
    banda(ws, hr, len(E), 10)

# ===================== 6. las 392 del P.M.O. =====================
# Lo primero que se pidió: qué prácticas tienen cobertura P.M.O. en el 2026.
# Con la vuelta puesta —qué código del Único la apunta y cómo la marca—, que es
# lo que convierte la lista en algo con lo que se puede trabajar.
porNBU = collections.defaultdict(list)
for r in R.values():
    if r.get("unico_tipo") == "lab" and (r.get("equivalencia") or {}).get("code"):
        porNBU[r["equivalencia"]["code"]].append(r)
filas = []
for cod, p in sorted(P26.items()):
    if p["seccion"] != "PMO":
        continue
    us = porNBU.get(cod) or []
    marc = sorted({marcador(u) or "sin marcador" for u in us})
    filas.append([cod, p["determinacion"], f2(p.get("ub_2026")), p.get("pagina"),
                  ", ".join(u["code"] for u in us) or "—",
                  " / ".join(marc) if marc else "—",
                  SI if any(marcador(u) == "NO PMO" for u in us) else NO])
ws, hr = hoja(wb, "NBU 2026 · las P.M.O.",
              ["Código NBU", "Determinación 2026", "U.B.", "Pág. PDF",
               "Código(s) del Único", "Cómo los marca el Único", "¿Hay desajuste?"], filas,
              "Las %d determinaciones con cobertura P.M.O. en el NBU 2026" % len(filas),
              "Leídas de la columna «Frecuencia» del PDF oficial, con el código del Único que apunta "
              "a cada una y el marcador con que la planilla la clasifica.",
              [13, 56, 8, 9, 26, 24, 13])
pinta(ws, hr, len(filas), 7, {SI: (ROJO, ROJO_TX), NO: (VERDE, VERDE_TX)})
banda(ws, hr, len(filas), 7)

# ===================== 7. sin equivalente =====================
ws, hr = hoja(wb, "Sin equivalente 2026",
              ["Código Único", "Práctica", "Marcador del Único", "Tu decisión"], SIN,
              "Prácticas del Único que el NBU 2026 no trae",
              "%d prácticas. No se puede verificar la cobertura contra el 2026 porque no hay un código "
              "con el que compararla. Conservan su marcador." % len(SIN),
              [13, 56, 18, 16])
banda(ws, hr, len(SIN), 4)

wb.save(OUT)
print("%s · %d hojas: %s" % (OUT, len(wb.sheetnames), ", ".join(wb.sheetnames)), file=sys.stderr)
print("A=%d  B=%d  C=%d  D=%d  E=%d  sin equivalente=%d  ·  P.M.O. en el 2026=%d"
      % (len(A), len(B), len(C), len(D), len(E), len(SIN),
         sum(1 for p in P26.values() if p["seccion"] == "PMO")), file=sys.stderr)
