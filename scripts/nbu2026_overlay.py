#!/usr/bin/env python3
"""Consolida el NBU 2026 en un único overlay que `assemble.py` aplica sobre la base.

Entra lo que leyeron los tres parsers del PDF oficial y el cruce con el Único:

    data/nbu_2026.json         prácticas, U.B., flags, sección
    data/nbu_2026_normas.json  norma de trabajo, interpretación y el árbol de módulos
    data/nbu_2026_anexos.json  sinonimias, abreviaturas y la normativa citada
    data/unico_ub_2026.json    la U.B. y la equivalencia 2026 de cada código del Único

Sale `data/nbu_2026_overlay.json`, con una entrada por código y nada que haya que
volver a interpretar: `assemble.py` sólo copia. Tenerlo en un archivo versionado
—y no calculado dentro del assemble— es lo que hace que la actualización sobreviva
a un rebuild y que se pueda auditar qué cambió sin leer código.

ESTADOS 2026 (el rótulo que después muestra la ficha y usa la auditoría)

    vigente           tiene U.B. propia en la edición 2026.
    sin_ub_propia     el 2026 le pone «0,0»: se realiza, pero no se factura aparte
                      porque quedó comprendida en otro código. NO es «sin valor».
    presupuesto       el 2026 le pone «PP»: se cotiza por presupuesto, sin referencia.
    desuso            está en la sección «Prácticas en desuso» de la edición 2026.
    no_vigente_2026   estaba en la base (ediciones 2012/2016) y la edición 2026 no la
                      trae. No se borra: se conserva con su valor histórico y rotulada,
                      porque sigue apareciendo en facturación y en expedientes viejos.
"""
import json, re, sys
from collections import Counter

NBU26 = "data/nbu_2026.json"
NORMAS = "data/nbu_2026_normas.json"
ANEXOS = "data/nbu_2026_anexos.json"
UNICO = "data/unico_ub_2026.json"
DB = "data/nbu_db.json"
OUT = "data/nbu_2026_overlay.json"

ROTULO = "NBU — Versión 2012 · Actualización 2026 · CUBRA"
NOM_FULL = "Nomenclador Bioquímico Único (NBU) · Versión 2012 · Actualización 2026 · CUBRA"

SECCION_DE_FRECUENCIA = {"PMO": "PMO", "PE": "PE", "GA": "GESTION"}


def estado_de(p):
    if p.get("seccion") == "desuso":
        return "desuso"
    if p["ub"] is None:
        return "presupuesto"
    if p["ub"] == 0:
        return "sin_ub_propia"
    return "vigente"


def main():
    pr = json.load(open(NBU26, encoding="utf-8"))["practicas"]
    normas = {n["codigo"]: n for n in json.load(open(NORMAS, encoding="utf-8"))["normas"]}
    anexos = json.load(open(ANEXOS, encoding="utf-8"))
    uni = json.load(open(UNICO, encoding="utf-8"))
    db = json.load(open(DB, encoding="utf-8"))["codigos"]

    sin = anexos["sinonimias"]
    abrev = {}
    for a in anexos["abreviaturas"]:
        abrev.setdefault(a["codigo"], []).extend(a["abreviaturas"])

    nbu = {}
    for p in pr:
        c = p["codigo"]
        if c in nbu:                      # el PDF repite alguna fila: gana la primera
            continue
        n = normas.get(c)
        nbu[c] = {
            "determinacion": p["determinacion"],
            "ub_2026": p["ub"],
            "ub_texto": p["ub_texto"],
            "estado": estado_de(p),
            "seccion": SECCION_DE_FRECUENCIA.get(p.get("frecuencia"), "PE"),
            "frecuencia_nbu": p.get("frecuencia"),
            "pagina": p.get("pagina"),
            "flags": {"urgencia": p["urgencia"], "requiere_norma": p["requiere_norma"],
                      "presupuesto": p["presupuesto"], "desuso": p.get("seccion") == "desuso"},
            "ref_nums": p.get("ref_nums") or [],
            "norma": ({"trabajo": n["norma"], "interpretacion": n["interpretacion"]}
                      if n and (n["norma"] or n["interpretacion"]) else None),
            "relaciones": ({"incluye": n["incluye"], "no_incluye": n["no_incluye"],
                            "incluido_en": n["incluido_en"], "anula": n["anula"]}
                           if n else {"incluye": [], "no_incluye": [],
                                      "incluido_en": [], "anula": []}),
            "sinonimos": sin.get(c, []),
            "abreviaturas": sorted(set(abrev.get(c, []))),
        }

    # Los códigos que la base trae de 2012/2016 y la edición 2026 ya no lista.
    salientes = {}
    for k, r in db.items():
        if r.get("nomenclador") != "NBU" or len(k) != 6 or k in nbu:
            continue
        salientes[k] = {"nombre": r.get("nombre"),
                        "ub_historica": (r.get("valor") or {}).get("ub_vigente")
                        or (r.get("valor") or {}).get("ub")}

    resumen = {
        "practicas_2026": len(nbu),
        "estados": dict(Counter(v["estado"] for v in nbu.values())),
        "secciones": dict(Counter(v["seccion"] for v in nbu.values())),
        "con_norma": sum(1 for v in nbu.values() if v["norma"]),
        "con_relaciones": sum(1 for v in nbu.values() if any(v["relaciones"].values())),
        "nuevos_para_la_base": sum(1 for c in nbu if c not in db),
        "ya_en_la_base": sum(1 for c in nbu if c in db),
        "no_vigentes_2026": len(salientes),
        "unico_codigos": len(uni["codigos"]),
        "unico_cambian_ub": len(uni["cambios_de_valor"]),
        "unico_cambian_equivalencia": len(uni["cambios_de_equivalencia"]),
        "unico_pendientes": len(uni["pendientes"]),
        "unico_alertas": len(uni.get("alertas_de_cruce", [])),
        "unico_cruces_aceptados": len(uni.get("cruces_aceptados", [])),
        "sinonimias": sum(len(v) for v in sin.values()),
        "abreviaturas": sum(len(v) for v in abrev.values()),
        "normativa": len(anexos["normativa"]),
    }

    json.dump({"rotulo": ROTULO, "nomenclador_full": NOM_FULL,
               "fuente": "data/nbu2026.pdf (131 págs., CUBRA) + el Nomenclador Único de VISITAR",
               "regla_valor": uni["regla_valor"],
               "resumen": resumen,
               "nbu": nbu,
               "no_vigentes_2026": salientes,
               "unico": uni["codigos"],
               "unico_cambios_de_valor": uni["cambios_de_valor"],
               "unico_cambios_de_equivalencia": uni["cambios_de_equivalencia"],
               "unico_pendientes": uni["pendientes"],
               "unico_alertas": uni.get("alertas_de_cruce", []),
               "unico_cruces_aceptados": uni.get("cruces_aceptados", []),
               "normativa": anexos["normativa"]},
              open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for k, v in resumen.items():
        print(f"  {k:32} {v}", file=sys.stderr)
    print(OUT, file=sys.stderr)


if __name__ == "__main__":
    main()
