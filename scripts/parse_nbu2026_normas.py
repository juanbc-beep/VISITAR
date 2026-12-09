#!/usr/bin/env python3
"""Lee NORMAS ESPECÍFICAS e INTERPRETACIONES del NBU 2026 (CUBRA) desde el PDF.

Es una tabla de cuatro columnas —ITEM (el código) · PRÁCTICA BIOQUÍMICA · NORMA
MÍNIMA de TRABAJO · INTERPRETACIÓN— y leerla como texto corrido entrelaza las
cuatro: una celda alta ocupa quince líneas mientras la de al lado ocupa dos.

Igual que `parse_nbu_normas.py` (edición 2012), cada fila se ancla en la
**posición vertical del código** y la columna se decide por la coordenada
horizontal de cada palabra. Una fila va desde su código hasta el siguiente;
lo que queda arriba del primer código de una página es la cola de la fila que
venía de la página anterior.

De la interpretación salen además los códigos que arman el **árbol de módulos**:
«Incluye los códigos: …» / «No incluye …» / «Incluido en el código: …».

Uso:
    python3 scripts/parse_nbu2026_normas.py [data/nbu2026.pdf] [data/nbu_2026_normas.json]
"""
import json, re, sys
from collections import defaultdict
import pdfplumber

SRC = sys.argv[1] if len(sys.argv) > 1 else "data/nbu2026.pdf"
OUT = sys.argv[2] if len(sys.argv) > 2 else "data/nbu_2026_normas.json"

# Páginas (0-indexadas) de cada una de las tres tablas de normas del PDF.
TABLAS = [(68, 94, "PMO/PE"), (95, 95, "GESTION"), (129, 130, "DESUSO")]

# Límites de columna. NO se miden sobre los encabezados, que están centrados:
# se miden sobre el texto. El histograma de x0 del contenido da cuatro arranques
# netos —48 (ITEM) · 95 (PRÁCTICA) · 250 (NORMA) · 405 (INTERPRETACIÓN)— con
# huecos vacíos entre ellos, y el corte va en el hueco. Tomar el x del
# encabezado «INTERPRETACIÓN» (437) parte la última columna al medio y le
# mete media interpretación a la norma.
C_PRACTICA, C_NORMA, C_INTERP = 90, 235, 395

# pdftotext devuelve las ligaduras tipográficas del PDF tal cual («notiﬁcación»,
# «conﬁrmatorio»): un solo carácter que no es «fi» y que rompe cualquier
# búsqueda en la app.
LIGADURAS = str.maketrans({"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl",
                           "\ufb03": "ffi", "\ufb04": "ffl", "\ufb05": "st", "\ufb06": "st"})

COD = re.compile(r"^6[0-9]{5}$")


def lineas(words, x0, x1):
    """Une las palabras de una columna en renglones, por coordenada vertical."""
    ws = [w for w in words if x0 <= w["x0"] < x1]
    filas = defaultdict(list)
    for w in sorted(ws, key=lambda w: (round(w["top"] / 3), w["x0"])):
        filas[round(w["top"] / 3)].append(w["text"])
    return [" ".join(v) for _, v in sorted(filas.items())]


def texto(ls):
    """Junta renglones deshaciendo los cortes de guión del PDF."""
    out = ""
    for l in ls:
        l = l.strip()
        if not l:
            continue
        if out.endswith("-") and not out.endswith(" -"):
            out = out[:-1] + l
        else:
            out = (out + " " + l) if out else l
    return re.sub(r"\s+", " ", out).translate(LIGADURAS).strip()


# «Incluye los códigos: 660412, 660543.» / «Incluido en código: 660005.» /
# «No incluye las determinaciones … 660191» / «anula al Cód. 660475»
#
# El corte de la frase NO puede ser el punto a secas: el PDF abrevia «Cód.» y
# «Su facturación anula al Cód. 660475» se cortaba justo antes del código. Se
# corta donde empieza una oración nueva —punto y mayúscula— que es donde de
# verdad termina la regla. El espacio después del punto es opcional porque el
# PDF a veces no lo pone («660532.Incluido en el código: 660187»), y sin eso
# «No incluye» se tragaba la frase siguiente entera.
FIN = r".{0,400}?(?=\.\s*[A-ZÁÉÍÓÚÑ(]|\.$|$)"
RE_NO_INC = re.compile(r"no\s+incluye" + FIN, re.I | re.S)
RE_INC    = re.compile(r"(?<!no\s)incluye\s+(?:el|los)?\s*c[óo]digos?" + FIN, re.I | re.S)
RE_EN     = re.compile(r"incluid[oa]s?\s+en(?:\s+(?:el|la|los))?\s*c[óo]digos?" + FIN, re.I | re.S)
RE_ANULA  = re.compile(r"anula" + FIN, re.I | re.S)
RE_COD    = re.compile(r"\b(6[0-9]{5})\b")
# «660409/410/466/470»: el PDF abrevia la familia escribiendo sólo los tres
# últimos dígitos de los que siguen. Sin expandirlo, el árbol de módulos pierde
# tres de los cuatro códigos de esa lista.
RE_FAMILIA = re.compile(r"\b(6[0-9]{5})((?:/\d{3})+)")


def expandir(txt):
    def _f(m):
        base = m.group(1)
        hijos = [base[:3] + x for x in m.group(2).strip("/").split("/")]
        return base + " " + " ".join(hijos)
    return RE_FAMILIA.sub(_f, txt)


def relaciones(txt):
    """Saca del texto los códigos de incluye / no incluye / incluido en."""
    txt = expandir(txt)
    no_inc, resto = [], txt
    for m in RE_NO_INC.finditer(txt):
        no_inc += RE_COD.findall(m.group(0))
        resto = resto.replace(m.group(0), " ")
    inc = [c for m in RE_INC.finditer(resto) for c in RE_COD.findall(m.group(0))]
    en  = [c for m in RE_EN.finditer(resto)  for c in RE_COD.findall(m.group(0))]
    ded = lambda xs: sorted(dict.fromkeys(xs))
    inc = [c for c in ded(inc) if c not in en]
    anula = [c for m in RE_ANULA.finditer(txt) for c in RE_COD.findall(m.group(0))]
    return ded(inc), ded(no_inc), ded(en), ded(anula)


def main():
    normas, orden = {}, []
    with pdfplumber.open(SRC) as pdf:
        for ini, fin, seccion in TABLAS:
            actual = None                      # fila abierta, puede cruzar de página
            for pi in range(ini, fin + 1):
                words = pdf.pages[pi].extract_words()
                # todo lo que está por encima del encabezado ITEM —título de
                # sección, pie «CUBRA -», número de página— no es tabla.
                hdr = [w for w in words if w["text"] == "ITEM" and w["x0"] < C_PRACTICA]
                piso = (hdr[0]["top"] + 14) if hdr else 0
                words = [w for w in words if w["top"] >= piso]
                codigos = sorted((w for w in words
                                  if w["x0"] < C_PRACTICA and COD.match(w["text"])),
                                 key=lambda w: w["top"])
                # El código se dibuja 1 o 2 puntos POR DEBAJO de la primera línea
                # de su fila, y los renglones van cada ~11 puntos. El corte va a
                # media línea por encima del código: con un margen de 2 puntos,
                # un redondeo de nada le pasa una línea entera a la fila vecina.
                cortes = [w["top"] - 6 for w in codigos] + [10 ** 6]
                # cola de la fila anterior: lo que está por encima del primer código
                if actual:
                    tope = cortes[0]
                    arriba = [w for w in words if w["top"] < tope]
                    actual["practica"] += " " + texto(lineas(arriba, C_PRACTICA, C_NORMA))
                    actual["norma"]    += " " + texto(lineas(arriba, C_NORMA, C_INTERP))
                    actual["interpretacion"] += " " + texto(lineas(arriba, C_INTERP, 10 ** 6))
                for k, w in enumerate(codigos):
                    dentro = [x for x in words if cortes[k] <= x["top"] < cortes[k + 1]]
                    code = w["text"]
                    if code in normas:
                        # El PDF repite las normas de Gestión Administrativa: una
                        # vez dentro de la tabla general y otra en su sección
                        # propia. Es la misma norma escrita dos veces, así que se
                        # conserva la primera y se anota dónde vuelve a aparecer;
                        # concatenarlas dejaba la ficha con el texto duplicado.
                        normas[code].setdefault("repetida_en", []).append(pi + 1)
                        actual = None
                        continue
                    actual = normas.setdefault(code, {
                        "codigo": code, "practica": "", "norma": "",
                        "interpretacion": "", "seccion": seccion,
                        "pagina": pi + 1})
                    orden.append(code)
                    actual["practica"] += " " + texto(lineas(dentro, C_PRACTICA, C_NORMA))
                    actual["norma"]    += " " + texto(lineas(dentro, C_NORMA, C_INTERP))
                    actual["interpretacion"] += " " + texto(lineas(dentro, C_INTERP, 10 ** 6))

    for n in normas.values():
        for k in ("practica", "norma", "interpretacion"):
            n[k] = re.sub(r"\s+", " ", n[k]).strip()
        inc, no_inc, en, anula = relaciones(n["norma"] + " " + n["interpretacion"])
        n["incluye"] = [c for c in inc if c != n["codigo"]]
        n["no_incluye"] = [c for c in no_inc if c != n["codigo"]]
        n["incluido_en"] = [c for c in en if c != n["codigo"]]
        # «Su facturación anula al Cód. X»: no es inclusión, es incompatibilidad
        # de facturación. La auditoría de facturación la necesita aparte.
        n["anula"] = [c for c in anula if c != n["codigo"]]

    json.dump({"rotulo": "NBU — Versión 2012 · Actualización 2026 · CUBRA",
               "fuente": "Normas específicas e interpretaciones (P.M.O. y P.E., "
                         "Gestión Administrativa y Prácticas en desuso)",
               "normas": [normas[c] for c in orden]},
              open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    con = lambda k: sum(1 for n in normas.values() if n[k])
    print(f"{OUT}: {len(normas)} normas · incluye {con('incluye')} · "
          f"no_incluye {con('no_incluye')} · incluido_en {con('incluido_en')} · "
          f"anula {con('anula')}", file=sys.stderr)


if __name__ == "__main__":
    main()
