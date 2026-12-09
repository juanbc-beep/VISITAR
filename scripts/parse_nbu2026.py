#!/usr/bin/env python3
"""Lee la tabla de prácticas del PDF «NBU — Versión 2012 · Actualización 2026» (CUBRA).

La tabla tiene cinco columnas: CÓDIGO · DETERMINACIONES · Urgencia · Ref. · U.B. ·
Frecuencia. El nombre de la práctica se parte en varias líneas y el código queda
centrado verticalmente, así que leer renglón por renglón mezcla filas vecinas.

`pdftotext -layout` separa cada fila con una línea en blanco, y eso es lo que acá
se usa como ancla: cada BLOQUE entre blancos es una fila. El código, la U.B. y la
frecuencia salen siempre de la misma línea (la del código); el nombre es el bloque
entero menos esa cola. Cuando un bloque trae dos códigos —pasa 6 veces en 1.616
filas— cada línea suelta se asigna al código más cercano.

U.B. «PP» significa por presupuesto: queda en None, no en 0. U.B. 0,0 sí es un
valor real del nomenclador y quiere decir que la práctica no se factura aparte
porque quedó incluida dentro de otro código.

Uso:
    pdftotext -layout nbu2026.pdf nbu2026.txt
    python3 scripts/parse_nbu2026.py nbu2026.txt data/nbu_2026.json
"""
import json, re, sys
from collections import Counter

SRC = sys.argv[1] if len(sys.argv) > 1 else "nbu2026.txt"
OUT = sys.argv[2] if len(sys.argv) > 2 else "data/nbu_2026.json"

# Tramos del texto que son tabla de prácticas. El resto del PDF son normas,
# sinonimias, abreviaturas y leyes, que tienen sus propios extractores.
TRAMOS = [("P.M.O. Y PRÁCTICAS ESPECIALES", "  REFERENCIAS", "vigente"),
          ("  PRÁCTICAS EN DESUSO",         "  REFERENCIAS", "desuso")]

# pdftotext devuelve las ligaduras tipográficas del PDF tal cual («notiﬁcación»,
# «conﬁrmatorio»): un solo carácter que no es «fi» y que rompe cualquier
# búsqueda en la app.
LIGADURAS = str.maketrans({"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl",
                           "\ufb03": "ffi", "\ufb04": "ffl", "\ufb05": "st", "\ufb06": "st"})

COD  = re.compile(r"^\s*(6[0-9]{5})\b")
COLA = re.compile(r"\s(?P<flags>(?:[UN]\s+|\(#\)\s+|N\s*\d{4}\s+)*)"
                  r"(?P<ub>\d+(?:[.,]\d+)?|PP)\s+(?P<frec>PMO|PE|GA)\s*$")
RUIDO = lambda s: (not s) or s.startswith("CUBRA -") or ("CÓDIGO" in s and "DETERMINACIONES" in s)


def tramos(lineas):
    """Devuelve (inicio, fin, sección) de cada tabla de prácticas del PDF."""
    usados, out = set(), []
    for ini_txt, fin_txt, sec in TRAMOS:
        i = next(k for k, l in enumerate(lineas)
                 if l.rstrip("\n").replace("\f", "").rstrip() == ini_txt and k not in usados and k > 200)
        j = next(k for k, l in enumerate(lineas[i:], i)
                 if l.replace("\f", "").rstrip() == fin_txt)
        usados.add(i)
        out.append((i, j, sec))
    return out


def bloques(lineas, ini, fin, pagina):
    """Agrupa las líneas de un tramo en bloques: un bloque = una fila de la tabla."""
    b = []
    for i in range(ini, fin):
        ln = lineas[i].replace("\f", "").rstrip()
        if RUIDO(ln.strip()):
            if b:
                yield b
                b = []
            continue
        b.append((i, ln))
    if b:
        yield b


def main():
    lineas = open(SRC, encoding="utf-8").read().split("\n")
    pagina, p = [], 1                      # pdftotext marca el salto de página con \f
    for ln in lineas:
        if ln.startswith("\f"):
            p += 1
        pagina.append(p)

    filas = []
    for ini, fin, sec in tramos(lineas):
        for bl in bloques(lineas, ini, fin, pagina):
            idx = [k for k, (_, l) in enumerate(bl) if COD.match(l)]
            if not idx:
                continue
            # cada línea sin código va al código más cercano; empate, al de arriba
            suelta = {k: [] for k in idx}
            for k in range(len(bl)):
                if k not in suelta:
                    suelta[min(idx, key=lambda j: (abs(j - k), j))].append(k)
            for k in idx:
                n_cod, l_cod = bl[k]
                t = COLA.search(l_cod)
                if not t:
                    continue
                partes = []
                for kk in sorted(suelta[k] + [k]):
                    _, l = bl[kk]
                    partes.append((COD.sub("", l[:t.start()], 1) if kk == k else l).strip())
                ub = t.group("ub")
                crudo = t.group("flags")
                # «N 8332» no es la marca N a secas: remite a la norma general
                # 668332. Se guarda el número para que la ficha pueda enlazarla.
                refs = [m.group(1) for m in re.finditer(r"N\s*(\d{4})", crudo)]
                flags = re.sub(r"N\s*\d{4}", " ", crudo).split()
                filas.append({
                    "codigo": COD.match(l_cod).group(1),
                    "determinacion": re.sub(r"\s+", " ", " ".join(x for x in partes if x)).strip().translate(LIGADURAS),
                    "ub": None if ub == "PP" else float(ub.replace(",", ".")),
                    "ub_texto": ub,
                    "urgencia": "U" in flags,
                    "requiere_norma": ("N" in flags) or bool(refs),
                    "ref_nums": refs,
                    "presupuesto": "(#)" in flags,
                    "frecuencia": t.group("frec"),
                    "seccion": sec,
                    "pagina": pagina[n_cod],
                })

    c = Counter(f["codigo"] for f in filas)
    json.dump({
        "rotulo": "NBU — Versión 2012 · Actualización 2026 · CUBRA",
        "fuente": "Nomenclador Bioquímico Único, Comisión Técnica NBU-CUBRA (PDF oficial)",
        "practicas": filas,
    }, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print(f"{OUT}: {len(filas)} filas · {len(c)} códigos · "
          f"{sum(1 for f in filas if f['ub'] is None)} por presupuesto · "
          f"{sum(1 for f in filas if f['seccion']=='desuso')} en desuso", file=sys.stderr)
    dup = [k for k, v in c.items() if v > 1]
    if dup:
        print(f"  códigos en las dos tablas (vigente y desuso): {', '.join(sorted(dup))}", file=sys.stderr)


if __name__ == "__main__":
    main()
