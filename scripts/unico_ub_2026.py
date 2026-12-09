#!/usr/bin/env python3
"""Arma la U.B. 2026 y la equivalencia corregida de cada práctica del Único.

Tres fuentes, en este orden de autoridad:

1. `data/decisiones_nbu2026.xlsx` — el libro de verificación con las decisiones
   que escribió el usuario (hoja «7 · Único · a revisar», columna «Tu decisión»,
   y los códigos que corrigió a mano en la hoja «8 · Único · sin par en 2026»).
2. `data/unico_ub_2026.xlsx` — el Único con la U.B. 2026 ya aplicada; su hoja
   «Cambios aplicados» trae el código NBU 2026 explícito por fila.
3. `data/nbu_db.json` — la equivalencia NBU↔Único ya curada en la app.

⚠️ Nunca el número: el NBU 2026 renumeró prácticas y el sufijo del código del
Único ya no es su código en el NBU (ver HANDOFF 4.13).

REGLA DE VALOR, la misma que viene usando el Excel de punta a punta:
la U.B. del NBU 2026 se aplica al Único **sólo cuando es un valor real**. Si el
2026 dice `0,0` (la práctica dejó de facturarse aparte porque quedó incluida en
otro código) o `PP` (por presupuesto), el Único conserva la U.B. del convenio:
el NBU no la está valorizando, no la está poniendo en cero.

Uso:
    python3 scripts/unico_ub_2026.py [data/unico_ub_2026.json]
"""
import json, re, sys, unicodedata
import openpyxl

OUT   = sys.argv[1] if len(sys.argv) > 1 else "data/unico_ub_2026.json"
XL    = "data/unico_ub_2026.xlsx"
DEC   = "data/decisiones_nbu2026.xlsx"
NBU26 = "data/nbu_2026.json"
DB    = "data/nbu_db.json"

# Cuando el usuario marcó «Corregir el código» sin que el candidato 1 fuera el
# correcto, acá queda cuál eligió y por qué. Es dato curado: se revisó contra la
# tabla 2026 práctica por práctica (ver HANDOFF 4.14).
CODIGO_ELEGIDO = {
    "64662277": ("662279", "ÁCIDO MUCÓNICO: en 2026 el 662277 pasó a ser ÁCIDO MICOFENÓLICO."),
    "64664367": ("664363", "DENGUE Ac. IgM: en 2026 el 664367 pasó a ser DENGUE Ag. NS1."),
    "64665537": ("665529", "GANGLIÓSIDO ASIALO GM1: el 665537 es el GM1 (IgG+IgM), otra determinación."),
    "64666230": ("666225", "HISTAMINA urinaria: el 666230 es HISTAMINA N-Metil-TRANSFERASA."),
    "64662410": ("662405", "ACTINA Ac. Anti-: el 662410 es ACUAPORINA 4. La única actina del 2026 es el 662405."),
    "64669699": ("669647", "TRIQUINOSIS Ac. IgG: el 2026 la nombra TRICHINELLA SPIRALIS. "
                           "Código escrito por el usuario en la hoja 7."),
}

# Renumeraciones que el usuario escribió a mano en la hoja «8 · Único · sin par
# en 2026», pisando el candidato que proponía el libro. Son SÓLO estas seis: las
# demás filas de esa hoja quedaron como estaban y no cambian nada.
RENUMERADAS_HOJA8 = {
    "64665153": ("660337", "FENILALANINA, prueba de sobrecarga → FENILALANINA confirmatorio (HPLC)."),
    "64665794": ("665785", "HEMOCROMATOSIS Gen HH → HEMOCROMATOSIS, Gen HFE - PCR."),
    "64668041": ("668139", "Parainfluenza 1, Ag."),
    "64668067": ("668146", "Parainfluenza 2, Ag."),
    "64668093": ("668153", "Parainfluenza 3, Ag."),
    "64668101": ("668156", "Para-nitrofenol → PARANITROFENOL."),
}


# Las correcciones que el usuario escribió en el libro de resultado
# (`docs/RESULTADO_NBU_2026.xlsx`, hojas «⚑ Cruces a revisar» y «Pendientes»), al
# revisar lo que ya estaba cargado. Es la autoridad más alta: le gana a todo lo
# anterior, incluido el Excel original, porque es su decisión mirando el resultado.
#
# El valor va escrito sólo donde él lo escribió. Donde puso `None` se aplica la
# regla de siempre —la U.B. del 2026 cuando es un valor real— y queda anotado
# acá, porque no es lo mismo «lo decidió él» que «lo resolvió la regla».
#
# Marcarlas como decisión suya además APAGA la alerta de cruce: cuatro de estas
# seis mandan dos códigos del Único al mismo código 2026, que es justamente lo
# que la alerta detecta. Ya lo miró; volver a marcárselo sería ruido.
DECISIONES_RESULTADO = {
    "60660307": ("660017", 10.0,
                 "«Etanol tóxico en sangre» no es metanol: va a ALCOHOL ETÍLICO - sangre "
                 "(ALCOHOLEMIA), 10 U.B. Apuntaba al 667435 METANOL - sangre por el Excel. "
                 "Comparte destino con U60660017 «Alcoholemia»: en el Único la misma "
                 "determinación está dos veces."),
    "64662692": ("661050", None,
                 "ANFETAMINAS urinarias: confirmado en DROGAS de ABUSO screening, "
                 "que es donde el 2026 juntó las drogas de abuso una por una."),
    "64663555": ("667614", None,
                 "CÉLULAS PARIETALES Ac. Anti-: confirmado en MUCOSA GÁSTRICA Ac. Anti- "
                 "(IFI), que es la misma determinación con el nombre del 2026."),
    "64664204": ("664204", None,
                 "CROSS MATCH, DONANTE → por citometría de flujo. ⚠️ La U.B. la resuelve "
                 "la regla: 412 → 230, que es lo que el 2026 le pone al 664204."),
    "64668588": ("667289", 30.0,
                 "PROLACTINA FORMAS MOLECULARES → MACROPROLACTINEMIA, 30 U.B. El 668588 "
                 "del 2026 es PROPAZINA, un herbicida."),
    "64669930": ("663158", 0.0,
                 "WRIGHT Test → BRUCELLA ABORTUS, REACCIÓN DE WRIGHT. El 2026 le pone "
                 "0,0: se hace, pero no se factura aparte. El 669930 es VLDL-colesterol."),
}


def leer_decisiones():
    """Lee la columna «Tu decisión» de la hoja 7 del libro que devolvió el usuario."""
    wb = openpyxl.load_workbook(DEC, data_only=True)
    h7 = {}
    ws = wb["7 · Único · a revisar"]
    for r in ws.iter_rows(min_row=5, values_only=True):
        if r[0] is None:
            continue
        h7[str(r[0])] = {"decision": (r[11] or "").strip(),
                         "asignado": str(r[3]), "ub2026": r[5], "practica": r[1]}
    return h7


# ---------------------------------------------------------------- alertas de cruce
# El cruce Único→NBU 2026 puede salir correcto en el número y equivocado en la
# práctica: el 2026 renumeró y hay códigos del Único que quedan apuntando a una
# determinación distinta. Dos señales lo delatan, y son objetivas:
#
#   1. DESTINO COMPARTIDO: dos códigos del Único apuntan al mismo código 2026 y
#      uno de los dos coincide con su nombre casi palabra por palabra. El otro
#      está de prestado: facturaría la práctica del vecino.
#   2. SIN PALABRAS EN COMÚN: el nombre del Único y la determinación 2026 no
#      comparten ni un término significativo.
#
# Lo que NO se hace acá es cambiar el valor. Las U.B. que el usuario aprobó en su
# Excel quedan como él las dejó; la alerta viaja con el código hasta la ficha y la
# auditoría de la app, con el candidato que el 2026 sugiere, para que la decisión
# siga siendo suya.
# Fuera del comparador: artículos, y las palabras que nombran el material o el método
# en vez de la determinación. «Citometría de flujo» o «plasmático» aparecen en cientos
# de prácticas distintas: dejarlas puntuar hace que cualquier par parezca parecido.
STOP = set("DE DEL LA EL LOS LAS Y O EN POR CON ANTI AC IGG IGM IGA PARA SANGRE "
           "SERICO SERICA SANGUINEO URINARIO URINARIA URINARIAS TOTAL TOTALES "
           "PLASMA PLASMATICO PLASMATICA SUERO ORINA SEMEN LIQUIDO LIQUIDOS "
           "BIOLOGICOS MATERIAL CITOMETRIA FLUJO IFI ELISA HPLC CLIA "
           "CUALITATIVA CUANTITATIVA CUALITATIVO SCREENING PANEL PERFIL BASICO "
           "BASICA VARIAS CADA ANALITO DETERMINACION PRUEBA CELULA CELULAS".split())
# «Uricemia» y «ÚRICO ÁCIDO - sérico» son la misma práctica escrita de dos maneras:
# el Único nombra en una palabra lo que el NBU describe en varias. Comparar las
# palabras enteras daría falsos positivos a cada paso, así que se comparan raíces:
# se tira el «ANTI-» del principio y el «-EMIA/-URIA» del final (que son el material,
# no la determinación), y dos palabras se dan por la misma si una empieza a la otra.
# Lo que queda flotando después de eso sí es sospechoso: ETANOL contra METANOL,
# OXIHEMOGLOBINA contra CARBOXIHEMOGLOBINA, STRESS contra STREPTOCOCCUS.
SUF = ("SURIA", "URIA", "EMIA")


def _raiz(t):
    for pf in ("ANTI", "PARA"):
        if t.startswith(pf) and len(t) > 7:
            t = t[4:]
    for sf in SUF:
        if t.endswith(sf) and len(t) - len(sf) >= 2:
            return t[:-len(sf)]
    return t


def _tok(s):
    s = unicodedata.normalize("NFD", s or "").encode("ascii", "ignore").decode().upper()
    s = re.sub(r"[^A-Z0-9]+", " ", s)
    s = re.sub(r"\b(?:[A-Z]\s+){1,5}[A-Z]\b", lambda m: m.group(0).replace(" ", ""), s)
    return {_raiz(t) for t in s.split() if len(t) > 1 and t not in STOP}


def _primera(s):
    """La primera raíz del nombre: en estos dos nomencladores es la determinación."""
    for t in _tok_ord(s):
        return t
    return None


def _tok_ord(s):
    s = unicodedata.normalize("NFD", s or "").encode("ascii", "ignore").decode().upper()
    s = re.sub(r"[^A-Z0-9]+", " ", s)
    s = re.sub(r"\b(?:[A-Z]\s+){1,5}[A-Z]\b", lambda m: m.group(0).replace(" ", ""), s)
    return [_raiz(t) for t in s.split() if len(t) > 1 and t not in STOP]


def _misma(a, b):
    """¿Dos conjuntos de raíces hablan de la misma práctica? Basta una raíz en común."""
    for x in a:
        for y in b:
            if x == y or x.startswith(y) or y.startswith(x):
                return True
            i = 0
            while i < min(len(x), len(y)) and x[i] == y[i]:
                i += 1
            if i >= 5:
                return True
    return False


# Los cruces que el usuario revisó en el libro de resultado y dio por aceptados
# (9/12/2026). Se anota el destino que aceptó, no sólo el código: si mañana la
# equivalencia se mueve a otro número, el cruce ya no es el que él miró y la alerta
# tiene que volver. La aceptación saca la marca, no la historia: la ficha sigue
# diciendo que el nombre del Único y la determinación 2026 no coinciden y que eso
# quedó revisado, porque el facturista que lo vea mañana merece la misma
# advertencia que tuvo él, con la respuesta al lado.
#
# ⚠️ No lleva justificación técnica inventada: él dijo que las acepta, no por qué.
ALERTAS_ACEPTADAS = {
    "64662743": "662743",   # Antimicograma levaduras CIM 1 droga
    "64665127": "665127",   # Famgur
    "64665649": "665649",   # Glomérulo, Ac. Anti-
    "64665657": "665657",   # Glucagón plasmático
    "64667614": "667614",   # MPO, citometría de flujo
    "64667626": "667626",   # Multirresistencia, vigilancia de bacterias
    "64667879": "661050",   # Opiáceos
    "64667956": "663375",   # Oxihemoglobina
    "64668306": "668306",   # Perfil metabólico mínimo en orina
    "64669170": "669170",   # Stress oxidativo perfil básico
    "64669638": "669637",   # Traslocación t(8;21) AML1/ETO
    "64669639": "669637",   # Traslocación TEL/AML t(12;21)
}


def marcar_alertas(codigos, nombres, practicas):
    """Anota «alerta» en los códigos cuyo cruce con el 2026 no se sostiene."""
    por_destino = {}
    for c, v in codigos.items():
        if v["nbu2026"]:
            por_destino.setdefault(v["nbu2026"], []).append(c)
    alertas = []
    for c, v in codigos.items():
        nb = v["nbu2026"]
        if not nb or nb not in practicas:
            continue
        a, b = _tok(nombres.get(c)), _tok(practicas[nb]["determinacion"])
        if not a or not b or _misma(a, b):
            continue
        if "Decisión del usuario" in (v.get("origen") or ""):
            continue                      # ya lo resolvió a mano: no se le discute
        hermanos = [x for x in por_destino[nb] if x != c]
        dueño = next((x for x in hermanos
                      if _misma(_tok(nombres.get(x)), b)), None)
        motivo = None
        if dueño:
            motivo = ("El código 2026 %s «%s» ya es el equivalente de U%s «%s». "
                      "Esta práctica quedaría facturada con la determinación de la otra."
                      % (nb, practicas[nb]["determinacion"], dueño, nombres.get(dueño)))
        else:
            motivo = ("El nombre del Único y la determinación 2026 %s «%s» no comparten "
                      "ningún término: el cruce es por número, no por práctica."
                      % (nb, practicas[nb]["determinacion"]))
        if not motivo:
            continue
        # Candidato: la determinación 2026 que mejor se parece al nombre del Único.
        # Sugerir cualquier cosa sería peor que no sugerir nada —una pista floja se
        # copia igual—, así que hace falta puntaje: cada raíz compartida vale 2 y
        # tener alguna raíz en común vale 1. Por debajo de 2 no se ofrece candidato.
        prim = _primera(nombres.get(c))

        def _puntaje(q):
            comunes = a & _tok(q["determinacion"])
            if len(comunes) >= 2:
                return 2 + len(comunes)
            # Una sola palabra en común alcanza si es la determinación misma: la
            # primera de los dos nombres, y lo bastante larga para no ser un prefijo.
            if (len(comunes) == 1 and len(next(iter(comunes))) >= 6
                    and prim and prim == _primera(q["determinacion"])):
                return 3
            return 0
        pt, kk, qq = max(((_puntaje(q), k, q) for k, q in practicas.items()),
                         key=lambda t: (t[0], -abs(int(t[1]) - int(nb))))
        cand = "%s %s (U.B. %s)" % (kk, qq["determinacion"], qq["ub"]) if pt else None
        if ALERTAS_ACEPTADAS.get(c) == nb:
            # Revisado y aceptado: sin marca, pero la observación queda escrita.
            v["cruce_aceptado"] = {"motivo": motivo, "ub_conservada": v["ub"],
                                   "fecha": "9/12/2026"}
            continue
        v["alerta"] = {"motivo": motivo, "candidato": cand,
                       "ub_conservada": v["ub"], "ub_anterior": v["ub_app"]}
        alertas.append({"unico": c, "practica": nombres.get(c), "nbu2026": nb,
                        "det": practicas[nb]["determinacion"], "de": v["ub_app"],
                        "a": v["ub"], "motivo": motivo, "candidato": cand,
                        "mueve_valor": v["ub_app"] != v["ub"]})
    alertas.sort(key=lambda x: (not x["mueve_valor"], x["unico"]))
    return alertas


def main():
    pdf = {}
    for x in json.load(open(NBU26, encoding="utf-8"))["practicas"]:
        if x["codigo"] in pdf and x["seccion"] == "desuso":
            continue
        pdf[x["codigo"]] = x
    db = json.load(open(DB, encoding="utf-8"))["codigos"]
    unico = {k[1:]: v for k, v in db.items() if v.get("unico_tipo") == "lab"}

    wb = openpyxl.load_workbook(XL, data_only=True)
    hoja1, camb = {}, {}
    for r in wb["Nomenclador Único 2026"].iter_rows(min_row=2, values_only=True):
        if r[0] is not None:
            hoja1[str(int(r[0]))] = r[2]
    for r in wb["Cambios aplicados"].iter_rows(min_row=2, values_only=True):
        if r[1] is not None:
            camb[str(int(r[1]))] = {"ub2026": r[4],
                                    "nbu": str(int(r[6])) if r[6] is not None else None,
                                    "origen": r[8]}
    h7 = leer_decisiones()

    codigos, pendientes, cambios_valor, cambios_codigo = {}, [], [], []
    for c, rec in sorted(unico.items()):
        # El punto de partida es SIEMPRE el estado anterior a la actualización 2026.
        # Si la base ya está actualizada —correr el pipeline dos veces es normal—,
        # `valor.ub` y la equivalencia son los nuevos, y comparar contra ellos daría
        # «0 cambian de U.B.»: el script se quedaría mudo justo cuando hay que
        # revisar. `aplicar_nbu2026.py` deja el valor viejo en `ub_edicion_anterior`
        # y el código viejo en `equivalencia_edicion_anterior`, así que se leen de ahí.
        val = rec.get("valor") or {}
        ub_app = val["ub_edicion_anterior"] if "ub_edicion_anterior" in val else val.get("ub")
        equ = (rec["equivalencia_edicion_anterior"]
               if "equivalencia_edicion_anterior" in rec
               else (rec.get("equivalencia") or {}).get("code"))
        nbu = None
        origen = None

        if c in camb and camb[c]["nbu"]:
            nbu, origen = camb[c]["nbu"], "Excel · hoja «Cambios aplicados»"
        elif equ and equ in pdf:
            nbu, origen = equ, "Equivalencia ya curada en la app"

        d7 = h7.get(c)
        if d7:
            dec = d7["decision"]
            if dec == "Corregir el código" and c in CODIGO_ELEGIDO:
                nbu, _ = CODIGO_ELEGIDO[c]
                origen = "Decisión del usuario · hoja 7"
            elif dec == "Corregir el código":
                # El usuario pidió corregir el código pero la hoja no dice cuál y
                # ninguno de los candidatos es claramente la misma práctica.
                # Queda pendiente en vez de adivinar: es plata.
                pendientes.append({"unico": c, "practica": d7["practica"],
                                   "ub_app": ub_app, "nbu_asignado": d7["asignado"],
                                   "ub2026": d7["ub2026"],
                                   "motivo": "Marcada «Corregir el código», pero falta "
                                             "decidir a cuál."})
            elif dec == "Aplicar U.B. 2026":
                nbu, origen = d7["asignado"], "Decisión del usuario · hoja 7"
            elif dec == "Lo veo después":
                pendientes.append({"unico": c, "practica": d7["practica"],
                                   "ub_app": ub_app, "nbu_asignado": d7["asignado"],
                                   "ub2026": d7["ub2026"],
                                   "motivo": "El usuario la dejó pendiente en la hoja 7."})
            # «No tocar» deja la equivalencia como está y no mueve la U.B.
        if c in RENUMERADAS_HOJA8:
            nbu, origen = RENUMERADAS_HOJA8[c][0], "Decisión del usuario · hoja 8"

        quieto = bool(d7) and (d7["decision"] in ("No tocar", "Lo veo después")
                               or (d7["decision"] == "Corregir el código"
                                   and c not in CODIGO_ELEGIDO))
        if quieto:
            nbu, origen = equ, "Sin cambios — decisión del usuario en la hoja 7"

        # Lo último, porque es lo más nuevo: lo que corrigió mirando el resultado ya
        # cargado. Saca de «pendientes» a la que resolvió y desarma el «quieto».
        ub_escrita = None
        if c in DECISIONES_RESULTADO:
            nbu, ub_escrita, _ = DECISIONES_RESULTADO[c]
            origen = "Decisión del usuario · libro de resultado 2026"
            quieto = False
            pendientes = [x for x in pendientes if x["unico"] != c]

        p = pdf.get(nbu) if nbu else None
        if ub_escrita is not None:
            ub = ub_escrita                  # la escribió él, no se discute
        elif quieto:
            ub = ub_app                      # ni el Excel ni el 2026 la mueven
        elif p and p["ub"] not in (None, 0):
            ub = p["ub"]                     # ← la regla de valor
        else:
            ub = hoja1.get(c, ub_app)
        if ub is None:
            ub = ub_app

        codigos[c] = {"ub": ub, "ub_app": ub_app, "nbu2026": nbu,
                      "nbu2026_det": p["determinacion"] if p else None,
                      "nbu2026_ub": p["ub"] if p else None,
                      "nbu2026_estado": (None if not p else
                                         "por presupuesto" if p["ub"] is None else
                                         "sin U.B. propia" if p["ub"] == 0 else
                                         "en desuso" if p["seccion"] == "desuso" else "vigente"),
                      "origen": origen or "Sin equivalente en el NBU 2026"}
        if ub_app is not None and ub is not None and abs(float(ub) - float(ub_app)) > 1e-9:
            cambios_valor.append({"unico": c, "practica": rec.get("nombre"),
                                  "de": ub_app, "a": ub, "nbu2026": nbu})
        if equ != nbu and nbu:
            cambios_codigo.append({"unico": c, "practica": rec.get("nombre"),
                                   "de": equ, "a": nbu,
                                   "det": p["determinacion"] if p else None,
                                   "origen": origen})

    nombres = {c: (rec.get("nombre") or "") for c, rec in unico.items()}
    alertas = marcar_alertas(codigos, nombres, pdf)
    aceptados = [{"unico": c, "practica": nombres.get(c), "nbu2026": v["nbu2026"],
                  "det": (pdf.get(v["nbu2026"]) or {}).get("determinacion"),
                  "ub": v["ub"], "motivo": v["cruce_aceptado"]["motivo"],
                  "fecha": v["cruce_aceptado"]["fecha"]}
                 for c, v in sorted(codigos.items()) if v.get("cruce_aceptado")]

    json.dump({"rotulo": "U.B. 2026 del Nomenclador Único de laboratorio",
               "fuente": "NBU — Versión 2012 · Actualización 2026 (CUBRA), cruzado con el "
                         "Nomenclador Único de VISITAR y con las decisiones del usuario.",
               "regla_valor": "La U.B. del NBU 2026 se aplica sólo cuando es un valor real. "
                              "Con «0,0» (incluida en otro código) o «PP» (por presupuesto) "
                              "el Único conserva la U.B. del convenio.",
               "codigos": codigos,
               "cambios_de_valor": cambios_valor,
               "cambios_de_equivalencia": cambios_codigo,
               "pendientes": pendientes,
               "alertas_de_cruce": alertas,
               "cruces_aceptados": aceptados},
              open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{OUT}: {len(codigos)} códigos · {len(cambios_valor)} cambian de U.B. · "
          f"{len(cambios_codigo)} cambian de equivalencia · {len(pendientes)} pendientes · "
          f"{len(alertas)} alertas de cruce ({sum(1 for a in alertas if a['mueve_valor'])} mueven valor) · "
          f"{len(aceptados)} cruces revisados y aceptados",
          file=sys.stderr)


if __name__ == "__main__":
    main()
