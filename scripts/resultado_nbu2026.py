#!/usr/bin/env python3
"""El libro de resultado: qué quedó cargado en la app con la actualización 2026 del NBU.

No es el de verificación (`verificar_nbu2026.py`, que pedía decisiones). Éste cuenta
lo que YA se aplicó, para contrastarlo contra el nomenclador antes de usarlo en
producción, y deja una sola hoja con algo que decidir: los cruces marcados.

    python3 scripts/resultado_nbu2026.py [salida.xlsx]
"""
import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from estilo_xlsx import (libro, hoja, pinta, banda, F, Font, Alignment,
                         TEAL, TEAL_INK, SOFT, TINTA, GRIS, AMBAR, AMBAR_TX,
                         ROJO, ROJO_TX, VERDE, VERDE_TX, AZUL, AZUL_TX, BLANCO,
                         SI, NO, sino, f2)

OUT = sys.argv[1] if len(sys.argv) > 1 else "docs/RESULTADO_NBU_2026.xlsx"
OV = json.load(open("data/nbu_2026_overlay.json", encoding="utf-8"))
DB = json.load(open("data/nbu_db.json", encoding="utf-8"))
R = DB["codigos"]
BAK = json.load(open("data/nbu_db.json.bak", encoding="utf-8"))["codigos"] \
    if os.path.exists("data/nbu_db.json.bak") else {}
NORMAS = {n["codigo"]: n for n in json.load(
    open("data/nbu_2026_normas.json", encoding="utf-8"))["normas"]}

EST = {"vigente": "Vigente 2026", "sin_ub_propia": "Incluida en otro código",
       "presupuesto": "Por presupuesto", "desuso": "En desuso",
       "no_vigente_2026": "No vigente en 2026"}
COLOR_EST = {"Vigente 2026": (VERDE, VERDE_TX), "Incluida en otro código": (AZUL, AZUL_TX),
             "Por presupuesto": (AMBAR, AMBAR_TX), "En desuso": (ROJO, ROJO_TX),
             "No vigente en 2026": (ROJO, ROJO_TX)}
wb = libro()

# ===================== 1. Resumen =====================
res = OV["resumen"]
ws = wb.create_sheet("Resumen"); ws.sheet_view.showGridLines = False
ws.sheet_properties.tabColor = TEAL_INK[2:]
ws.column_dimensions['A'].width = 3
ws.column_dimensions['B'].width = 46
ws.column_dimensions['C'].width = 14
ws.column_dimensions['D'].width = 86
ws['B2'] = "NBU · Versión 2012 · Actualización 2026 (CUBRA)"
ws['B2'].font = Font(name='Segoe UI Semibold', size=18, color=TEAL_INK)
ws['B3'] = "Lo que quedó cargado en el Manual Inteligente. Contrastar contra el nomenclador antes de usarlo en producción."
ws['B3'].font = Font(name='Segoe UI', size=10, color=GRIS)
ws.row_dimensions[2].height = 28


def bloque(fila, titulo, filas):
    ws.cell(row=fila, column=2, value=titulo).font = Font(
        name='Segoe UI Semibold', size=11, color=BLANCO)
    for col in (2, 3, 4):
        ws.cell(row=fila, column=col).fill = F(TEAL)
    ws.row_dimensions[fila].height = 20
    for i, (k, v, nota) in enumerate(filas, 1):
        r = fila + i
        ws.cell(row=r, column=2, value=k).font = Font(name='Segoe UI', size=10, color=TINTA)
        c = ws.cell(row=r, column=3, value=v)
        c.font = Font(name='Segoe UI Semibold', size=11, color=TEAL_INK)
        c.alignment = Alignment(horizontal='center')
        ws.cell(row=r, column=4, value=nota).font = Font(name='Segoe UI', size=9.5, color=GRIS)
        if i % 2:
            for col in (2, 3, 4):
                ws.cell(row=r, column=col).fill = F('FFF7FAFA')
    return fila + len(filas) + 2


f = bloque(5, "  LA BASE", [
    ("Códigos en la app", len(R), "antes de la actualización eran %d" % (len(BAK) or 6478)),
    ("Prácticas leídas del PDF 2026", res["practicas_2026"], "PDF oficial de 131 páginas"),
    ("Normas con su interpretación", res["con_norma"], "son las que arman el Árbol de módulos"),
    ("Prácticas con módulo (incluye / incluida en)", res["con_relaciones"], "relaciones entre códigos"),
    ("Sinonimias", res["sinonimias"], "con qué otro nombre puede venir pedida"),
    ("Abreviaturas", res["abreviaturas"], "cómo puede aparecer escrita en la orden"),
    ("Normas legales citadas", res["normativa"], "leyes y resoluciones del anexo"),
])
f = bloque(f, "  NBU", [
    ("Actualizadas", res["ya_en_la_base"], "ya estaban y tomaron el dato 2026"),
    ("Nuevas en 2026", res["nuevos_para_la_base"], "no existían en la edición anterior"),
    ("Códigos reasignados", sum(1 for r in R.values() if (r.get("nbu2026") or {}).get("renumerada")),
     "el número quedó, la práctica cambió — hoja «NBU · reasignados»"),
    ("Fuera de la edición 2026", res["no_vigentes_2026"],
     "se conservan con su valor histórico y rotuladas; no se borraron"),
    ("Por presupuesto (PP) en 2026", res["estados"].get("presupuesto", 0), "sin U.B. de referencia"),
    ("Sin U.B. propia (0,0) en 2026", res["estados"].get("sin_ub_propia", 0),
     "se hacen pero no se facturan aparte: ya están incluidas en otro código"),
])
f = bloque(f, "  NOMENCLADOR ÚNICO (laboratorio)", [
    ("Prácticas", res["unico_codigos"], ""),
    ("U.B. actualizadas", len([1 for c, d in OV["unico"].items()
                               if d.get("ub") is not None and d.get("ub_app") != d["ub"]]),
     "con los valores que verificaste en el Excel"),
    ("Equivalencias reapuntadas", res["unico_cambian_equivalencia"],
     "ahora apuntan al código 2026 que corresponde, no al número heredado"),
    ("⚑ Cruces a revisar", res["unico_alertas"], "hoja «Cruces a revisar» — necesitan tu decisión"),
    ("✓ Cruces revisados y aceptados", res.get("unico_cruces_aceptados", 0),
     "los diste por buenos: sin marca, pero la observación queda escrita en la ficha"),
    ("Pendientes de criterio", res["unico_pendientes"], "sin tocar: conservan su U.B. y su equivalencia"),
])
bloque(f, "  LA REGLA DE VALOR QUE SE APLICÓ", [
    ("U.B. del 2026 con valor real", "se aplica", "es la que se factura"),
    ("El 2026 dice 0,0 o PP", "no se aplica", "el Único conserva la U.B. del convenio"),
])

# ===================== 2. Único · U.B. 2026 =====================
U = OV["unico"]
filas = []
for c, d in sorted(U.items()):
    rec = R.get("U" + c) or {}
    filas.append([c, rec.get("nombre"), f2(d.get("ub_app")), f2(d.get("ub")),
                  (round(float(d["ub"]) - float(d["ub_app"]), 4)
                   if d.get("ub") is not None and d.get("ub_app") is not None else None),
                  d.get("nbu2026"), d.get("nbu2026_det"),
                  EST.get((rec.get("nbu2026") or {}).get("estado"), ""),
                  d.get("origen"), SI if d.get("alerta") else NO])
ws, hr = hoja(wb, "Único · U.B. 2026",
              ["Código Único", "Práctica", "U.B. antes", "U.B. 2026", "Δ",
               "Equivale al NBU", "Determinación 2026", "Estado", "De dónde sale", "⚑"],
              filas, "Nomenclador Único · laboratorio",
              "Las %d prácticas, con la U.B. que quedó cargada y a qué código del NBU 2026 apuntan." % len(filas),
              [13, 48, 10, 10, 8, 13, 48, 20, 34, 5])
pinta(ws, hr, len(filas), 8, COLOR_EST)
banda(ws, hr, len(filas), 10)

# ===================== 3. Único · cambios de U.B. =====================
filas = [[x["unico"], x["practica"], f2(x["de"]), f2(x["a"]),
          round(float(x["a"]) - float(x["de"]), 4) if x["de"] is not None else None,
          x["nbu2026"], (OV["nbu"].get(x["nbu2026"]) or {}).get("determinacion")]
         for x in OV["unico_cambios_de_valor"]]
ws, hr = hoja(wb, "Único · cambió la U.B.",
              ["Código Único", "Práctica", "U.B. antes", "U.B. 2026", "Δ",
               "NBU 2026", "Determinación 2026"], filas,
              "Las U.B. que se movieron",
              "%d prácticas del Único cambian de valor con la actualización 2026." % len(filas),
              [13, 50, 10, 10, 8, 12, 52])
banda(ws, hr, len(filas), 7)

# ===================== 4. Único · equivalencias reapuntadas =====================
filas = [[x["unico"], x["practica"], x["de"],
          (BAK.get(x["de"]) or {}).get("nombre") if BAK else None,
          x["a"], x["det"], x["origen"]]
         for x in OV["unico_cambios_de_equivalencia"]]
ws, hr = hoja(wb, "Único · cambió el equivalente",
              ["Código Único", "Práctica", "Apuntaba al NBU", "Que era…",
               "Ahora apunta al NBU", "Que es…", "De dónde sale"], filas,
              "El cruce no es por número",
              "%d prácticas del Único quedaron apuntando a otro código del NBU: el 2026 renumeró." % len(filas),
              [13, 44, 14, 42, 15, 44, 32])
banda(ws, hr, len(filas), 7)

# ===================== 5. Cruces a revisar =====================
filas = [[x["unico"], x["practica"], x["nbu2026"], x["det"], f2(x["de"]), f2(x["a"]),
          SI if x["mueve_valor"] else NO, x["motivo"], x["candidato"] or "—", ""]
         for x in OV["unico_alertas"]]
ws, hr = hoja(wb, "⚑ Cruces a revisar",
              ["Código Único", "Práctica", "Apunta al NBU", "Que es…", "U.B. antes",
               "U.B. ahora", "¿Mueve plata?", "Por qué se marcó",
               "Candidato del NBU 2026", "Tu decisión"], filas,
              "Los cruces que conviene mirar de nuevo",
              "%d de %d. La U.B. que aprobaste se respeta: nada se revirtió solo. Escribí en «Tu decisión» y te lo aplico."
              % (len(filas), len(U)),
              [13, 36, 13, 36, 10, 10, 11, 62, 54, 30])
pinta(ws, hr, len(filas), 7, {SI: (ROJO, ROJO_TX), NO: (AMBAR, AMBAR_TX)})
for i in range(len(filas)):
    for col in (8, 9, 10):
        ws.cell(row=hr + 1 + i, column=col).alignment = Alignment(vertical='top', wrap_text=True)
    ws.row_dimensions[hr + 1 + i].height = 46
    ws.cell(row=hr + 1 + i, column=10).fill = F(SOFT)

# ===================== 5b. Cruces revisados y aceptados =====================
# No se borran de la vista: que un cruce raro haya sido aceptado es un dato de
# auditoría, y el que lo revise el año que viene tiene que poder ver cuál fue y
# cuándo se decidió, sin volver a abrir la discusión.
filas = [[x["unico"], x.get("practica"), x.get("nbu2026"), x.get("det"), f2(x.get("ub")),
          x.get("fecha"), x.get("motivo")]
         for x in OV.get("unico_cruces_aceptados", [])]
if filas:
    ws, hr = hoja(wb, "✓ Cruces aceptados",
                  ["Código Único", "Práctica", "Apunta al NBU", "Que es…", "U.B.",
                   "Aceptado el", "Lo que se había observado"], filas,
                  "Los cruces que revisaste y diste por buenos",
                  "%d de %d. Ya no llevan marca ⚑ ni salen en el filtro, pero la ficha sigue "
                  "diciendo qué se había observado y que quedó confirmado." % (len(filas), len(U)),
                  [13, 36, 13, 36, 10, 12, 78])
    banda(ws, hr, len(filas), 7)
    for i in range(len(filas)):
        c = ws.cell(row=hr + 1 + i, column=7)
        c.alignment = Alignment(vertical='top', wrap_text=True)
        ws.row_dimensions[hr + 1 + i].height = 42

# ===================== 6. Pendientes =====================
filas = [[x["unico"], x.get("practica"), x.get("motivo") or x.get("nota") or "", ""]
         for x in OV["unico_pendientes"]]
ws, hr = hoja(wb, "Pendientes", ["Código Único", "Práctica", "Por qué quedó pendiente", "Tu decisión"],
              filas, "Lo que quedó sin tocar",
              "Conservan su U.B. y su equivalencia anterior hasta que digas a qué código van.",
              [13, 46, 86, 30])
for i in range(len(filas)):
    ws.cell(row=hr + 1 + i, column=3).alignment = Alignment(vertical='top', wrap_text=True)
    ws.cell(row=hr + 1 + i, column=4).fill = F(SOFT)
    ws.row_dimensions[hr + 1 + i].height = 40

# ===================== 7. NBU · nuevas =====================
filas = [[c, d["determinacion"], f2(d["ub_2026"]), d["ub_texto"],
          {"PMO": "P.M.O.", "PE": "P.E.", "GESTION": "Gestión Adm."}.get(d["seccion"], d["seccion"]),
          EST[d["estado"]], sino(d["flags"]["urgencia"]), sino(d["flags"]["requiere_norma"]), d["pagina"]]
         for c, d in sorted(OV["nbu"].items()) if c not in BAK]
ws, hr = hoja(wb, "NBU · nuevas en 2026",
              ["Código NBU", "Determinación", "U.B.", "Tal cual el PDF", "Sección",
               "Estado", "Urgencia (U)", "Norma (N)", "Pág. PDF"], filas,
              "Prácticas que el 2026 incorpora",
              "%d códigos que no existían en la edición anterior. Si el convenio no los incorporó, no hay valor pactado." % len(filas),
              [13, 66, 9, 12, 13, 20, 11, 10, 9])
pinta(ws, hr, len(filas), 6, COLOR_EST)
banda(ws, hr, len(filas), 9)

# ===================== 8. NBU · reasignados =====================
filas = [[r["code"], r.get("nombre_edicion_anterior"), r["nombre"],
          f2((BAK.get(r["code"]) or {}).get("valor", {}).get("ub_vigente")),
          f2((r.get("valor") or {}).get("ub_2026")),
          EST.get((r.get("nbu2026") or {}).get("estado"), ""),
          (r.get("nbu2026") or {}).get("pagina")]
         for r in sorted(R.values(), key=lambda x: x.get("code") or "")
         if (r.get("nbu2026") or {}).get("renumerada")]
ws, hr = hoja(wb, "NBU · reasignados",
              ["Código NBU", "Era, en la edición anterior", "Es, en 2026",
               "U.B. que tenía", "U.B. 2026", "Estado", "Pág. PDF"], filas,
              "El número quedó, la práctica cambió",
              "%d códigos. Un pedido o una factura con el nombre viejo y este número no hablan de la misma práctica." % len(filas),
              [13, 54, 54, 12, 11, 20, 9])
pinta(ws, hr, len(filas), 6, COLOR_EST)
banda(ws, hr, len(filas), 7)

# ===================== 9. NBU · fuera de la edición =====================
filas = [[c, d["nombre"], f2(d["ub_historica"]),
          ", ".join(x["unico_code"] for x in (R.get(c, {}).get("equivalencia_unico") or [])) or NO]
         for c, d in sorted(OV["no_vigentes_2026"].items())]
ws, hr = hoja(wb, "NBU · fuera de 2026",
              ["Código NBU", "Práctica", "U.B. histórica", "Lo usa el Único"], filas,
              "Lo que el 2026 ya no lista",
              "%d códigos. NO se borraron: se conservan rotulados «no vigente en 2026» para poder leer facturación y expedientes anteriores." % len(filas),
              [13, 70, 13, 22])
banda(ws, hr, len(filas), 4)

# ===================== 10. Árbol de módulos =====================
filas = []
for c, d in sorted(OV["nbu"].items()):
    rel = d["relaciones"]
    if not any(rel.values()):
        continue
    filas.append([c, d["determinacion"], f2(d["ub_2026"]),
                  ", ".join(rel["incluye"]) or NO,
                  ", ".join(rel["incluido_en"]) or NO,
                  ", ".join(rel["no_incluye"]) or NO,
                  ", ".join(rel["anula"]) or NO])
ws, hr = hoja(wb, "Árbol de módulos 2026",
              ["Código NBU", "Determinación", "U.B. 2026", "Incluye (no facturar aparte)",
               "Incluida en", "No incluye (se factura aparte)", "Anula"], filas,
              "Qué comprende cada módulo, según el 2026",
              "%d prácticas con relaciones. Es lo que alimenta el módulo «Árbol de módulos» de la app y la auditoría de facturación." % len(filas),
              [13, 52, 11, 38, 22, 34, 16])
banda(ws, hr, len(filas), 7)

# ===================== 11. Normas e interpretaciones =====================
filas = [[c, n["practica"], n["norma"], n["interpretacion"], n["seccion"], n["pagina"]]
         for c, n in sorted(NORMAS.items())]
ws, hr = hoja(wb, "Normas 2026",
              ["Código NBU", "Práctica", "Norma mínima de trabajo", "Interpretación",
               "Sección", "Pág. PDF"], filas,
              "Normas e interpretaciones de la edición 2026",
              "%d normas leídas del PDF. Son las que la auditoría de autorizaciones manda a verificar antes de autorizar." % len(filas),
              [13, 40, 76, 76, 12, 9])
for i in range(len(filas)):
    for col in (3, 4):
        ws.cell(row=hr + 1 + i, column=col).alignment = Alignment(vertical='top', wrap_text=True)
    ws.row_dimensions[hr + 1 + i].height = 58
banda(ws, hr, len(filas), 6)

wb.save(OUT)
print(OUT, "·", len(wb.sheetnames), "hojas:", ", ".join(wb.sheetnames))
