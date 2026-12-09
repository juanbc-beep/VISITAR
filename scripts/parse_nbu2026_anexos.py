#!/usr/bin/env python3
"""Lee los tres anexos del NBU 2026 (CUBRA): sinonimias, abreviaturas y normativa.

- ANEXO DE SINONIMIAS (págs. 97-106) usa la MISMA tabla que el cuerpo del
  nomenclador —CÓDIGO · DETERMINACIONES · Urgencia · Ref. · U.B. · Frecuencia—
  pero la determinación es un nombre alternativo de un código que ya existe.
  Por eso se lee con el mismo anclaje en bloques que `parse_nbu2026.py`.
- ANEXO DE ABREVIATURAS (págs. 107-122): CÓDIGO · DETERMINACIONES · Abreviatura.
- LEYES, RESOLUCIONES, DECRETOS (págs. 123-126): número, título, fechas y el
  texto del artículo, que la ficha usa como respaldo normativo.

Uso:
    pdftotext -layout data/nbu2026.pdf /tmp/nbu2026.txt
    python3 scripts/parse_nbu2026_anexos.py /tmp/nbu2026.txt data/nbu_2026_anexos.json
"""
import json, re, sys
from collections import defaultdict
import pdfplumber

SRC = sys.argv[1] if len(sys.argv) > 1 else "nbu2026.txt"
OUT = sys.argv[2] if len(sys.argv) > 2 else "data/nbu_2026_anexos.json"
PDF = sys.argv[3] if len(sys.argv) > 3 else "data/nbu2026.pdf"
PAGS_ABREV = range(106, 122)          # 0-indexadas: págs. 107 a 122 del PDF
C_DET, C_ABREV = 90, 400              # arranque de cada columna, medido sobre el texto

COD = re.compile(r"^\s*(6[0-9]{5})\b")
COLA_PRACT = re.compile(r"\s(?:(?:[UN]\s+|\(#\)\s+|N\s*\d{4}\s+)*)"
                        r"(?:\d+(?:[.,]\d+)?|PP)\s+(?:PMO|PE|GA)\s*$")
RUIDO = lambda s: (not s) or s.startswith("CUBRA -") or "DETERMINACIONES" in s \
                  or s.startswith("ANEXO DE") or s.startswith("Nomenclador") \
                  or s.startswith("Bioquímico Único") or s.startswith("Versión 2012")


def tramo(lineas, abre, cierra, desde=0):
    i = next(k for k, l in enumerate(lineas[desde:], desde)
             if l.replace("\f", "").strip() == abre)
    j = next(k for k, l in enumerate(lineas[i + 1:], i + 1)
             if l.replace("\f", "").strip() == cierra)
    return i, j


def bloques(lineas, ini, fin):
    b = []
    for i in range(ini, fin):
        ln = lineas[i].replace("\f", "").rstrip()
        if RUIDO(ln.strip()):
            if b:
                yield b
                b = []
            continue
        b.append(ln)
    if b:
        yield b


LIGADURAS = str.maketrans({"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl",
                           "\ufb03": "ffi", "\ufb04": "ffl", "\ufb05": "st", "\ufb06": "st"})


def junta(partes):
    t = " ".join(p.strip() for p in partes if p.strip())
    return re.sub(r"\s+", " ", t).translate(LIGADURAS).strip()


def por_codigo(bl):
    """Reparte las líneas de un bloque entre los códigos que contiene.

    El anexo de abreviaturas apila filas de una sola línea sin dejar blanco
    entre ellas, así que un «bloque» puede traer diez filas. Cada línea suelta
    va al código más cercano; en empate, al de arriba, que es como se arma una
    determinación que se parte en dos renglones.
    """
    idx = [k for k, l in enumerate(bl) if COD.match(l)]
    if not idx:
        return []
    suelta = {k: [] for k in idx}
    for k in range(len(bl)):
        if k not in suelta:
            suelta[min(idx, key=lambda j: (abs(j - k), j))].append(k)
    return [(k, sorted(suelta[k])) for k in idx]


def sinonimias(lineas, ini, fin):
    """Cada bloque es una fila; la determinación es el sinónimo del código."""
    out = []
    for bl in bloques(lineas, ini, fin):
        for k, otras in por_codigo(bl):
            cab = COLA_PRACT.sub("", COD.sub("", bl[k], 1))
            nombre = junta([bl[i] for i in otras if i < k] + [cab]
                           + [bl[i] for i in otras if i > k])
            if nombre:
                out.append({"codigo": COD.match(bl[k]).group(1), "sinonimo": nombre})
    return out


def abreviaturas():
    """CÓDIGO · DETERMINACIONES · Abreviatura, leídas por coordenada.

    No sirve cortar por espacios: cuando la determinación ocupa dos renglones,
    la línea del código trae SÓLO la abreviatura, y cuando ocupa uno la trae
    pegada al nombre. Son tres columnas con posiciones fijas —45, 95 y 410— así
    que cada palabra se asigna por su x y cada fila se ancla en su código.
    """
    out = []
    with pdfplumber.open(PDF) as pdf:
        for pi in PAGS_ABREV:
            words = pdf.pages[pi].extract_words()
            # El título de la sección y el encabezado de columnas quedan por
            # encima de «CÓDIGO»: sin este piso, la primera fila de la página se
            # los come (660001 terminaba con «ANEXO DE ABREVIATURAS» adentro).
            hdr = [w for w in words if w["text"] == "CÓDIGO" and w["x0"] < C_DET]
            piso = (hdr[0]["top"] + 14) if hdr else 120
            words = [w for w in words if w["top"] >= piso]
            codigos = sorted((w for w in words
                              if w["x0"] < C_DET and COD.match(w["text"])),
                             key=lambda w: w["top"])
            if not codigos:
                continue
            # Acá la fila va CENTRADA respecto de su código: la abreviatura puede
            # empezar un renglón más arriba que el número. Con renglones cada 6
            # puntos, cortar «desde el código menos un margen» le roba la última
            # línea a la fila de arriba. Por eso cada renglón se asigna al código
            # vertical más cercano, que es como lo lee el ojo.
            reng = defaultdict(list)
            for w in words:
                if w is not None and not (w["x0"] < C_DET and COD.match(w["text"])):
                    reng[round(w["top"] / 3)].append(w)
            dueño = defaultdict(list)
            for key, ws in reng.items():
                y = sum(w["top"] for w in ws) / len(ws)
                dueño[min(codigos, key=lambda c: abs(c["top"] - y))["text"]].append((y, ws))
            for c in codigos:
                filas = sorted(dueño.get(c["text"], []))
                col = lambda x0, x1: junta([" ".join(
                    w["text"] for w in sorted((u for u in ws if x0 <= u["x0"] < x1),
                                              key=lambda u: u["x0"]))
                    for _, ws in filas])
                abrev = col(C_ABREV, 10 ** 6)
                if abrev:
                    out.append({"codigo": c["text"],
                                "determinacion": col(C_DET, C_ABREV),
                                "abreviatura": abrev,
                                "abreviaturas": [x.strip() for x in
                                                 re.split(r"\s*[–/]\s*|\s+-\s+", abrev)
                                                 if x.strip()]})
    return out


ENTRADA = re.compile(r"^\s*N°\s*([\d./\s]+?)\s{2,}(.+?)\s{2,}(\d{2}/\d{2}/\d{4})"
                     r"(?:\s{2,}(\d{2}/\d{2}/\d{4}))?\s*$")


def normativa(lineas, ini, fin):
    """Número, título, fechas y el texto que viene debajo, hasta la entrada siguiente."""
    out, tipo = [], "Ley"
    for i in range(ini, fin):
        ln = lineas[i].replace("\f", "").rstrip()
        s = ln.strip()
        if not s or s.startswith("CUBRA -"):
            continue
        if re.match(r"^RESOLUCI[ÓO]N\s+FECHA$", re.sub(r"\s{2,}", " ", s), re.I):
            tipo = "Resolución"; continue
        if re.match(r"^DECRETOS?\s+FECHA$", re.sub(r"\s{2,}", " ", s), re.I):
            tipo = "Decreto"; continue
        if re.match(r"^LEY\s+SANCIONADA\s+PROMULGADA$", re.sub(r"\s{2,}", " ", s), re.I):
            tipo = "Ley"; continue
        m = ENTRADA.match(ln)
        if m:
            out.append({"tipo": tipo, "numero": "N° " + re.sub(r"\s+", "", m.group(1)),
                        "titulo": m.group(2).strip(),
                        "sancionada": m.group(3), "promulgada": m.group(4), "texto": []})
        elif out:
            out[-1]["texto"].append(s)
    for e in out:
        # El PDF corta palabras con guión al final del renglón: «entendién- dose».
        e["texto"] = re.sub(r"(\w)-\s(\w)", r"\1\2", junta(e["texto"]))
        e["titulo"] = junta([e["titulo"]])
    return out


def main():
    lineas = open(SRC, encoding="utf-8").read().split("\n")
    i1, j1 = tramo(lineas, "ANEXO DE SINONIMIAS", "REFERENCIAS")
    _, j2 = tramo(lineas, "ANEXO DE ABREVIATURAS", "LEYES - RESOLUCIONES")
    i3 = j2
    j3 = next(k for k, l in enumerate(lineas[i3:], i3)
              if l.replace("\f", "").strip() == "PRÁCTICAS EN DESUSO")
    sin = sinonimias(lineas, i1, j1)
    abr = abreviaturas()
    nor = normativa(lineas, i3, j3)

    por_cod = defaultdict(list)
    for s in sin:
        if s["sinonimo"] not in por_cod[s["codigo"]]:
            por_cod[s["codigo"]].append(s["sinonimo"])

    json.dump({"rotulo": "NBU — Versión 2012 · Actualización 2026 · CUBRA",
               "sinonimias": por_cod,
               "abreviaturas": abr,
               "normativa": nor},
              open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{OUT}: sinonimias {len(sin)} en {len(por_cod)} códigos · "
          f"abreviaturas {len(abr)} · normativa {len(nor)}", file=sys.stderr)


if __name__ == "__main__":
    main()
