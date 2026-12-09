#!/usr/bin/env python3
"""Aplica el NBU 2026 (Versión 2012 · Actualización 2026, CUBRA) sobre la base.

Vive aparte de `assemble.py` porque lo usan los dos caminos de la base, y los dos
tienen que dar lo mismo:

  · `scripts/assemble.py` lo llama durante el rebuild completo — así la
    actualización 2026 sobrevive a reconstruir la base desde los parsers;
  · `scripts/aplicar_nbu2026.py` lo llama sobre `data/nbu_db.json` ya publicada,
    que es la que tiene los capítulos que suman los importadores posteriores.

Si la lógica estuviera escrita dentro del assemble, el segundo camino la copiaría
y las dos copias se irían separando en la primera corrección.

Entra `data/nbu_2026_overlay.json` (lo arma `scripts/nbu2026_overlay.py` desde el
PDF oficial). Acá no se interpreta el PDF ni se decide ninguna equivalencia: sólo
se aplica lo que el overlay ya resolvió.
"""
import json, re, sys, unicodedata

ROTULO_2026 = "NBU — Versión 2012 · Actualización 2026 · CUBRA"
NOM_FULL_2026 = ("Nomenclador Bioquímico Único (NBU) · Versión 2012 · "
                 "Actualización 2026 · CUBRA")
SECCION_LABEL = {
    "PMO": "PMO — Programa Médico Obligatorio",
    "PE": "Prácticas Especiales (P.E.)",
    "GESTION": "Gestión Administrativa",
}

# ---------- NBU 2026: la actualización vigente (data/nbu_2026_overlay.json) ----------
# El overlay lo arma scripts/nbu2026_overlay.py desde el PDF oficial de CUBRA. Acá
# sólo se aplica, en este orden y no en otro:
#
#   1. las prácticas que el 2026 trae y la base ya tenía  -> se actualizan;
#   2. las que el 2026 trae y la base no tenía            -> se dan de alta;
#   3. las que la base tenía y el 2026 ya no lista        -> se rotulan «no vigente
#      en el NBU 2026» y conservan su valor histórico, porque siguen apareciendo en
#      facturación vieja y en expedientes abiertos. Borrarlas dejaría la auditoría
#      sin con qué leer un comprobante de 2024.
#
# Dos detalles que cuestan plata si se pasan por alto:
#
#   · «0,0» no es «sin valor». El 2026 lo usa para decir «se hace, pero no se
#     factura aparte: ya está comprendida en otro código». Si se tratara como un
#     valor, el arancel saldría en cero; si se tratara como «sin dato», se
#     facturaría dos veces la misma práctica.
#   · El 2026 RENUMERÓ. Un código puede seguir existiendo y nombrar otra práctica
#     (662277 era ácido mucónico y ahora es ácido micofenólico). Por eso la
#     determinación del 2026 gana sobre el nombre viejo, y cuando el nombre cambió
#     se descarta la norma anterior: hablaba de la práctica que ya no está ahí.
EST_LABEL = {
    "vigente": "Vigente en el NBU 2026",
    "sin_ub_propia": "Sin U.B. propia en 2026 — incluida en otro código",
    "presupuesto": "Por presupuesto (PP) en 2026",
    "desuso": "En desuso según el NBU 2026",
    "no_vigente_2026": "No vigente en el NBU 2026 (valor histórico)",
}


def _mismo_nombre(a, b):
    def k(s):
        s = unicodedata.normalize("NFD", (s or "")).encode("ascii", "ignore").decode().upper()
        return re.sub(r"[^A-Z0-9]+", "", s)
    ka, kb = k(a), k(b)
    return bool(ka) and bool(kb) and (ka == kb or ka.startswith(kb[:12]) or kb.startswith(ka[:12]))


def aplicar_nbu2026(records, classify, extract_frecuencia, ruta="data/nbu_2026_overlay.json"):
    try:
        OV = json.load(open(ruta, encoding="utf-8"))
    except FileNotFoundError:
        print("NBU 2026: overlay ausente, la base queda en la edición anterior", file=sys.stderr)
        return None
    nom_full = OV["nomenclador_full"]
    act = alta = renom = ub_mov = 0

    for code, d in OV["nbu"].items():
        rec = records.get(code)
        nuevo = rec is None or rec.get("nomenclador") != "NBU"
        if nuevo:
            rec = records[code] = {
                "code": code, "nomenclador": "NBU",
                "grupo": classify(d["determinacion"], d["sinonimos"]),
                "nombre": d["determinacion"], "sinonimos": [], "abreviaturas": [],
                "valor": {"ub": None, "unidad": "U.B. (Unidad Bioquímica)",
                          "arancel": "Arancel = U.B. × valor monetario de la Unidad "
                                     "Bioquímica (según convenio)."},
                "flags": {"urgencia": False, "requiere_norma": False, "desuso": False, "pcr": False},
                "referencias": [], "norma": None, "frecuencia": [],
                "relaciones": {"incluye": [], "no_incluye": [], "incluido_en": []},
                "auditoria": [],
            }
            alta += 1
        else:
            act += 1

        viejo = rec.get("nombre")
        cambio_de_practica = not nuevo and not _mismo_nombre(viejo, d["determinacion"])
        if cambio_de_practica:
            rec["nombre_edicion_anterior"] = viejo
            renom += 1
        rec["nombre"] = d["determinacion"]
        rec["nomenclador_full"] = nom_full
        rec["seccion"] = d["seccion"]
        rec["seccion_label"] = SECCION_LABEL[d["seccion"]]
        rec["grupo"] = classify(d["determinacion"], d["sinonimos"]) if (nuevo or cambio_de_practica) \
            else rec.get("grupo") or classify(d["determinacion"], d["sinonimos"])

        v = rec["valor"]
        v["ub_2026"] = d["ub_2026"]
        v["ub_2026_texto"] = d["ub_texto"]
        if d["estado"] == "vigente":
            if v.get("ub_vigente") != d["ub_2026"]:
                ub_mov += 1
            v["ub_vigente"] = d["ub_2026"]
            # `ub_fuente` rotula `valor.ub`, que sigue siendo el de la edición
            # anterior: ponerle el rótulo 2026 haría que la ficha mostrara el valor
            # viejo presentado como si fuera el nuevo, uno al lado del otro.
            v["ub_vigente_fuente"] = ROTULO_2026
        elif cambio_de_practica:
            # El número cambió de práctica: el valor viejo era de la otra. No se arrastra.
            v.pop("ub_vigente", None)
        rec["nbu2026"] = {
            "estado": d["estado"], "estado_label": EST_LABEL[d["estado"]],
            "ub": d["ub_2026"], "ub_texto": d["ub_texto"],
            "seccion": d["seccion"], "frecuencia": d["frecuencia_nbu"],
            "pagina": d["pagina"], "en_la_edicion": True,
            "renumerada": cambio_de_practica, "nueva": nuevo,
        }
        rec["flags"] = dict(rec["flags"], urgencia=d["flags"]["urgencia"],
                            requiere_norma=d["flags"]["requiere_norma"],
                            desuso=d["flags"]["desuso"],
                            presupuesto=d["flags"]["presupuesto"],
                            pcr=bool(re.search(r"\bPCR\b", d["determinacion"])))
        if d["sinonimos"]:
            rec["sinonimos"] = sorted(set(list(rec.get("sinonimos") or []) + d["sinonimos"]))
        if d["abreviaturas"]:
            rec["abreviaturas"] = sorted(set(list(rec.get("abreviaturas") or []) + d["abreviaturas"]))
        if d["ref_nums"]:
            vistas = {x["code"] for x in rec["referencias"]}
            for rn in d["ref_nums"]:
                if rn in vistas:
                    continue
                tgt = "668" + rn[-3:]
                pr = (OV["nbu"].get(tgt) or {}).get("determinacion", "")
                rec["referencias"].append({"code": rn, "target": tgt,
                                           "texto": f"Ver norma general {tgt}" + (f" — {pr}" if pr else "")})
        if d["norma"]:
            rec["norma"] = d["norma"]
            rec["relaciones"] = {"incluye": d["relaciones"]["incluye"],
                                 "no_incluye": d["relaciones"]["no_incluye"],
                                 "incluido_en": d["relaciones"]["incluido_en"]}
            if d["relaciones"]["anula"]:
                rec["anula"] = d["relaciones"]["anula"]
        elif cambio_de_practica:
            rec["norma"] = None            # la norma vieja hablaba de otra práctica
            rec["relaciones"] = {"incluye": [], "no_incluye": [], "incluido_en": []}
        rec["frecuencia"] = extract_frecuencia(
            {"norma": (d["norma"] or {}).get("trabajo", ""),
             "interpretacion": (d["norma"] or {}).get("interpretacion", "")}) if d["norma"] \
            else rec.get("frecuencia", [])

    # 3. las que salieron de la edición
    for code, d in OV["no_vigentes_2026"].items():
        rec = records.get(code)
        if not rec:
            continue
        rec["nbu2026"] = {"estado": "no_vigente_2026",
                          "estado_label": EST_LABEL["no_vigente_2026"],
                          "ub": None, "ub_texto": None, "en_la_edicion": False,
                          "ub_historica": d["ub_historica"]}
    print(f"NBU 2026: actualizadas {act} · nuevas {alta} · renumeradas {renom} · "
          f"U.B. movidas {ub_mov} · fuera de la edición {len(OV['no_vigentes_2026'])}",
          file=sys.stderr)
    return OV

# ---------- auditoría de facturación y auditoría de autorizaciones (NBU 2026) ----------
# Son dos lecturas distintas de la misma ficha y conviene no mezclarlas:
#
#   FACTURACIÓN responde «¿este código se puede cobrar, por cuánto y con qué otros?».
#       Mira estado 2026, U.B., el árbol de módulos (incluye / incluido en / no
#       incluye), la urgencia, el acto bioquímico y lo que el 2026 anuló.
#   AUTORIZACIONES responde «¿hay que autorizarla antes de hacerla y con qué respaldo?».
#       Mira la sección (PMO es cobertura obligatoria; P.E. queda fuera del PMO),
#       si hay norma de trabajo que condiciona la cobertura, si se cotiza por
#       presupuesto, con qué otro nombre puede venir pedida y qué ley la alcanza.
#
# Cada línea arranca con una etiqueta en mayúsculas porque la app las agrupa por
# esa etiqueta, y porque un auditor lee el renglón suelto sin el contexto de la ficha.
ACTO_BIOQ = ("ACTO BIOQUÍMICO: el NBU 2026 reconoce un (1) código 660001 por "
             "prescripción médica, cualquiera sea la cantidad de análisis. "
             "No se factura uno por práctica.")


def auditoria_2026(rec, leyes_por_codigo=None):
    """Devuelve (facturacion, autorizacion) para un registro ya actualizado al 2026."""
    n26 = rec.get("nbu2026") or {}
    est = n26.get("estado")
    rel = rec.get("relaciones") or {}
    f = rec.get("flags") or {}
    v = rec.get("valor") or {}
    fact, aut = [], []

    # --- estado y valor
    if est == "vigente":
        fact.append("VIGENTE 2026: %s U.B. Arancel = U.B. × valor del convenio."
                    % n26.get("ub_texto") or "")
    elif est == "sin_ub_propia":
        fact.append("SIN U.B. PROPIA (0,0): el NBU 2026 la reconoce pero no le asigna "
                    "valor propio porque ya está comprendida en otro código. No se "
                    "factura por separado; verificar en «incluida en» cuál la absorbe.")
    elif est == "presupuesto":
        fact.append("POR PRESUPUESTO (PP): el NBU 2026 no le fija U.B. de referencia. "
                    "El arancel se conviene caso por caso; sin presupuesto aceptado "
                    "no hay valor con el que liquidar.")
        aut.append("PRESUPUESTO PREVIO: al no tener U.B. de referencia, corresponde "
                   "presupuesto conformado por el financiador antes de realizarla.")
    elif est == "desuso":
        fact.append("EN DESUSO: el NBU 2026 la lista entre las prácticas en desuso. "
                    "No debería facturarse en prestaciones nuevas; si aparece, pedir "
                    "la práctica vigente que la reemplaza.")
        aut.append("EN DESUSO: no autorizar de rutina. Pedir al prestador la práctica "
                   "equivalente vigente en la edición 2026.")
    elif est == "no_vigente_2026":
        hist = n26.get("ub_historica")
        fact.append("NO VIGENTE EN 2026: la edición 2026 no trae este código. Se "
                    "conserva con su valor histórico%s para poder leer facturación y "
                    "expedientes anteriores, pero no corresponde facturarlo con el "
                    "nomenclador vigente." % (f" ({hist} U.B.)" if hist else ""))
        aut.append("NO VIGENTE EN 2026: antes de autorizar, confirmar con qué código "
                   "de la edición 2026 se corresponde.")
    if n26.get("renumerada") and rec.get("nombre_edicion_anterior"):
        fact.append("ATENCIÓN — CÓDIGO REASIGNADO: en la edición anterior este número "
                    "era «%s» y en 2026 corresponde a «%s». Un pedido o una factura "
                    "con el nombre viejo y este número no coinciden: verificar qué "
                    "práctica se realizó antes de liquidar."
                    % (rec["nombre_edicion_anterior"], rec.get("nombre")))
        aut.append("CÓDIGO REASIGNADO EN 2026: el número dejó de nombrar «%s». "
                   "Autorizar por la práctica, no por el número heredado."
                   % rec["nombre_edicion_anterior"])
    if n26.get("nueva"):
        fact.append("NUEVA EN 2026: no existía en la edición anterior. Si el convenio "
                    "no la incorporó todavía, no hay valor pactado para liquidarla.")
        aut.append("NUEVA EN 2026: verificar que el convenio vigente con el financiador "
                   "ya la incluya antes de autorizarla.")

    # --- módulos (el árbol): es donde se pierde o se duplica la facturación
    if rel.get("incluye"):
        fact.append("MÓDULO — INCLUYE: comprende %s. Esos códigos NO se facturan "
                    "aparte: están dentro de esta práctica."
                    % ", ".join(rel["incluye"]))
    if rel.get("incluido_en"):
        fact.append("MÓDULO — INCLUIDA EN: ya está comprendida en %s. No facturar en "
                    "la misma prescripción que ese/esos código(s): sería doble cobro."
                    % ", ".join(rel["incluido_en"]))
        aut.append("MÓDULO: si en el mismo pedido viene %s, esta práctica ya está "
                   "autorizada dentro de aquél." % ", ".join(rel["incluido_en"]))
    if rel.get("no_incluye"):
        fact.append("NO INCLUYE: %s. Si se realizan, se facturan por separado."
                    % ", ".join(rel["no_incluye"]))
    if rec.get("anula"):
        fact.append("ANULA: el NBU 2026 deja sin efecto %s. No facturar esos códigos."
                    % ", ".join(rec["anula"]))

    # --- urgencia y acto bioquímico
    if f.get("urgencia"):
        fact.append("URGENCIA (U): habilitada para urgencia. Si se solicitó así, "
                    "adicionar el código 661200 en la misma prescripción; si no consta "
                    "la urgencia en el pedido, el adicional no corresponde.")
    if rec.get("nomenclador") == "NBU" and rec.get("code") != "660001" and est in (
            "vigente", "sin_ub_propia", "presupuesto"):
        fact.append(ACTO_BIOQ)

    # --- sección: cobertura
    sec = rec.get("seccion")
    if sec == "PMO":
        aut.append("COBERTURA PMO: está en la sección P.M.O. del NBU 2026 — Programa "
                   "Médico Obligatorio. Cobertura obligatoria para los agentes del "
                   "sistema de salud con la prescripción médica correspondiente.")
    elif sec == "PE":
        aut.append("PRÁCTICA ESPECIAL (P.E.): está fuera del Programa Médico "
                   "Obligatorio. La cobertura depende del plan y del convenio: "
                   "corresponde autorización previa con indicación médica fundada.")
    elif sec == "GESTION":
        aut.append("GESTIÓN ADMINISTRATIVA: no es una determinación de laboratorio "
                   "sino un acto administrativo del circuito (validación, "
                   "autorización de la orden). Se reconoce según convenio.")

    # --- norma de trabajo e interpretación
    if rec.get("norma") and (rec["norma"].get("trabajo") or rec["norma"].get("interpretacion")):
        aut.append("NORMA DE TRABAJO: el NBU 2026 le fija norma e interpretación "
                   "propias. La cobertura se audita contra esa norma — leerla antes "
                   "de autorizar o rechazar.")
    elif f.get("requiere_norma"):
        aut.append("MARCADA «N» EN EL NBU 2026: la práctica remite a una norma. "
                   "Verificar la norma general referida antes de autorizar.")
    for r in rec.get("referencias") or []:
        aut.append("REMITE A NORMA GENERAL: " + r["texto"] + ".")

    # --- frecuencia / seriado: el otro lugar donde se duplica
    for fr in rec.get("frecuencia") or []:
        txt = fr if isinstance(fr, str) else (fr.get("texto") or fr.get("nota") or "")
        if txt:
            fact.append("FRECUENCIA: " + txt)
    if rec.get("seriado"):
        fact.append("SERIADO: " + rec["seriado"]["nota"])

    # --- sinonimias: viene pedida con otro nombre
    if rec.get("sinonimos"):
        aut.append("SINONIMIAS DEL NBU 2026: puede venir pedida como %s. Un pedido con "
                   "otro nombre no es otra práctica."
                   % " · ".join(s.rstrip(".") for s in rec["sinonimos"][:4]))
    if rec.get("abreviaturas"):
        aut.append("ABREVIATURA RECONOCIDA: %s." % ", ".join(rec["abreviaturas"][:6]))

    # --- normativa que la alcanza
    for ley in (leyes_por_codigo or {}).get(rec.get("code"), []):
        aut.append("NORMATIVA: Ley %s — %s. La cobertura de esta práctica está "
                   "alcanzada por esa norma." % (ley.get("ley", ""), ley.get("titulo", "")))
    return fact, aut

# ---------- el Único de laboratorio, re-equivalenciado al NBU 2026 ----------
def reequivalenciar_unico_lab(UNICO_LAB, OV):
    """Reapunta cada práctica del Único a su código del NBU 2026 y le pone la U.B. nueva.

    Hacerlo ACÁ, sobre la lista cruda y antes de que se armen los registros, es lo que
    hace que todo lo que viene después —la norma, el árbol de módulos, la auditoría,
    el parentesco— siga la equivalencia 2026 sin tocar una línea más. Si se corrigiera
    después, el Único heredaría las relaciones del código viejo.

    El cruce NO es por número: el 2026 renumeró y 222 códigos del Único cambian de
    equivalente. Los valores vienen del Excel que el usuario verificó y de las
    decisiones que escribió a mano; acá no se decide nada, sólo se aplica."""
    U = (OV or {}).get("unico") or {}
    n_eq = n_ub = 0
    for r in UNICO_LAB:
        d = U.get(r["unico"])
        if not d:
            continue
        if d.get("nbu2026") and d["nbu2026"] != r.get("nbu"):
            r["nbu_edicion_anterior"] = r.get("nbu")
            r["nbu"] = d["nbu2026"]
            n_eq += 1
        if d.get("ub") is not None and r.get("ub") != d["ub"]:
            r["ub_edicion_anterior"] = r.get("ub")
            r["ub"] = d["ub"]
            n_ub += 1
    print(f"UNICO lab 2026: equivalencias reapuntadas {n_eq} · U.B. actualizadas {n_ub}",
          file=sys.stderr)

def repropagar_unico_lab(records, OV):
    """Reapunta el Único de laboratorio al NBU 2026 sobre una base YA armada.

    Es el equivalente de `reequivalenciar_unico_lab` para el camino que trabaja
    sobre `data/nbu_db.json` publicada, donde los registros ya existen. Además de
    cambiar a dónde apunta la equivalencia, hay que volver a heredar del NBU lo que
    el Único no tiene propio —norma, árbol de módulos, flags, frecuencia—: si sólo
    se cambiara el puntero, la ficha del Único seguiría mostrando la norma del
    código viejo, que después del renumerado habla de otra práctica."""
    U = (OV or {}).get("unico") or {}
    nbu_a_unico = {}
    for k, r in records.items():
        if r.get("unico_tipo") == "lab":
            eq = U.get(r["code"], {}).get("nbu2026") or (r.get("equivalencia") or {}).get("code")
            if eq:
                nbu_a_unico.setdefault(eq, k)

    def _xl(cs):
        return [nbu_a_unico.get(x, x) for x in cs]

    n_eq = n_ub = n_prop = 0
    for k, r in list(records.items()):
        if r.get("unico_tipo") != "lab":
            continue
        d = U.get(r["code"])
        if not d:
            continue
        nb = d.get("nbu2026")
        ant = (r.get("equivalencia") or {}).get("code")
        src = records.get(nb) if nb else None
        if src is not None and src.get("nomenclador") != "NBU":
            src = None
        if nb and nb != ant:
            r["equivalencia_edicion_anterior"] = ant
            n_eq += 1
        if nb:
            r["equivalencia"] = {"target_nom": "NBU", "target_label": "Laboratorio (NBU)",
                                 "code": nb, "key": nb if src else None,
                                 "desc": src["nombre"] if src else (d.get("nbu2026_det") or ""),
                                 "score": None}
            r["sin_equivalencia"] = False
        if d.get("ub") is not None:
            v = r.setdefault("valor", {})
            if v.get("ub") != d["ub"]:
                v["ub_edicion_anterior"] = v.get("ub")
                n_ub += 1
            v["ub"] = d["ub"]
            v.setdefault("unidad", "U.B. (Unidad Bioquímica)")
            v["ub_fuente"] = ROTULO_2026
        if src:
            # `nbu_valor` es la copia del valor del equivalente que la ficha muestra
            # como referencia. Si se deja la vieja, la ficha dice «en el NBU 667435 la
            # misma práctica figura con 10 U.B.» cuando el 667435 vale 25: el número
            # de al lado es el del código anterior y nadie tiene cómo darse cuenta.
            sv = src.get("valor") or {}
            r["nbu_valor"] = {k: sv[k] for k in ("ub", "ub_vigente", "ub_2026", "ub_fuente")
                              if k in sv}
            # Las referencias a normas generales también son del equivalente, no del
            # código del Único: dejar las viejas mandaba a leer la norma de pesticidas
            # nitrogenados desde «Prolactina, formas moleculares», heredada de cuando
            # ese número era PROPAZINA.
            r["referencias"] = list(src.get("referencias") or [])
            r["flags"] = dict(src.get("flags") or {})
            r["norma"] = src.get("norma")
            r["frecuencia"] = list(src.get("frecuencia") or [])
            if src.get("seriado"):
                r["seriado"] = src["seriado"]
            rel = src.get("relaciones") or {}
            r["relaciones"] = {"incluye": _xl(rel.get("incluye") or []),
                               "no_incluye": _xl(rel.get("no_incluye") or []),
                               "incluido_en": _xl(rel.get("incluido_en") or [])}
            if src.get("anula"):
                r["anula"] = _xl(src["anula"])
            if src.get("sinonimos"):
                r["sinonimos"] = list(src["sinonimos"])
            if src.get("abreviaturas"):
                r["abreviaturas"] = list(src["abreviaturas"])
            n_prop += 1
    # La referencia inversa («También en Nomenclador Único», en la ficha del NBU) se
    # rehace entera. Reapuntar sólo la ida deja la vuelta mintiendo: el 662277 seguía
    # ofreciendo el 64662277 «ÁCIDO MUCÓNICO» con 19 U.B. cuando ese código del Único
    # ya es el 662279, y el que mira la ficha del NBU no tiene cómo saberlo.
    for r in records.values():
        if r.get("nomenclador") == "NBU" and r.get("equivalencia_unico"):
            resto = [x for x in r["equivalencia_unico"] if x.get("tipo") != "lab"]
            if resto:
                r["equivalencia_unico"] = resto
            else:
                r.pop("equivalencia_unico", None)
    n_inv = 0
    for k, r in records.items():
        if r.get("unico_tipo") != "lab":
            continue
        nb = (r.get("equivalencia") or {}).get("key")
        if not nb or nb not in records:
            continue
        lst = records[nb].setdefault("equivalencia_unico", [])
        if not any(x["unico_code"] == r["code"] for x in lst):
            lst.append({"unico_code": r["code"], "unico_key": k,
                        "unico_desc": r.get("nombre"), "score": None, "tipo": "lab"})
            n_inv += 1
    print(f"UNICO lab 2026: equivalencias reapuntadas {n_eq} · U.B. actualizadas {n_ub} · "
          f"inteligencia del NBU re-heredada {n_prop} · referencia inversa {n_inv}",
          file=sys.stderr)


# Líneas de auditoría de la edición anterior que las del 2026 reemplazan palabra por
# palabra. Si se dejaran, cada ficha mostraría la misma regla dos veces y con dos
# valores distintos —que es exactamente lo que confunde a quien audita—. Se tiran sólo
# éstas, que son generadas: todo lo curado a mano («Equivalencia declarada verificada»,
# «Revisado a mano», las normas de capítulo del PMO) queda.
REEMPLAZADAS = re.compile(
    r"^(?:Práctica de laboratorio del Nomenclador Único"
    r"|Práctica del NBU con U\.B\. vigente"
    r"|Práctica en desuso / por presupuesto"
    r"|INCLUYE \(módulo\)|INCLUIDO EN:|NO incluye:"
    r"|Urgencia \(U\): si se solicita"
    r"|Tiene Norma e Interpretación específica"
    r"|Ver norma general"
    r"|Seriado / frecuencia:)")


def _leyes_por_codigo(records, leyes):
    """`leyes_rel` guarda el número de la ley, no su posición: se indexa por número."""
    x_num = {str(l.get("ley")): l for l in (leyes or [])}
    out = {}
    for r in records.values():
        if not r.get("leyes_rel"):
            continue
        dest = out.setdefault(r.get("code"), [])
        for nl in r["leyes_rel"]:
            l = x_num.get(str(nl))
            if l and l not in dest:
                dest.append(l)
    return out


def estado_unico_y_auditorias(records, OV, leyes):
    """Pone el estado 2026 en el Único y escribe las dos auditorías en toda la base.

    Va al final, cuando ya están la equivalencia, el árbol de módulos y la normativa
    relacionada: las dos auditorías se escriben leyendo la ficha terminada. Y queda
    antes de `correcciones_curadas.json` a propósito, para que una corrección escrita
    a mano le siga ganando a lo que se genera acá."""
    U = OV["unico"]
    LEY = _leyes_por_codigo(records, leyes)

    u26_n = u26_al = u26_ac = 0
    for r in records.values():
        if r.get("unico_tipo") != "lab":
            continue
        d = U.get(r["code"])
        if not d:
            continue
        src = records.get((r.get("equivalencia") or {}).get("key") or "")
        n26 = dict((src or {}).get("nbu2026") or {})
        n26.update({"equivalente": d.get("nbu2026"),
                    "determinacion_2026": d.get("nbu2026_det"),
                    "ub_nbu_2026": d.get("nbu2026_ub"),
                    "ub_unico_2026": d.get("ub"),
                    "ub_unico_anterior": d.get("ub_app"),
                    "origen_equivalencia": d.get("origen")})
        if not n26.get("estado"):
            n26["estado"] = "vigente" if d.get("nbu2026") else "no_vigente_2026"
            n26["estado_label"] = EST_LABEL[n26["estado"]]
        r["nbu2026"] = n26
        u26_n += 1
        if d.get("alerta"):
            r["alerta_cruce_2026"] = d["alerta"]
            u26_al += 1
        elif d.get("cruce_aceptado"):
            r["cruce_aceptado_2026"] = d["cruce_aceptado"]
            u26_ac += 1
        else:
            r.pop("cruce_aceptado_2026", None)

    # El acto bioquímico también se factura una vez por prescripción en el Único: hay
    # que decirlo con el código del Único, no con el del NBU, que es el que se tipea.
    _ab_u = next((k for k, r in records.items()
                  if r.get("unico_tipo") == "lab"
                  and (r.get("equivalencia") or {}).get("code") == "660001"), None)
    af = aa = 0
    for r in records.values():
        if not r.get("nbu2026"):
            continue
        fact, aut = auditoria_2026(r, LEY)
        if r.get("unico_tipo") == "lab":
            d = U.get(r["code"]) or {}
            eq = (r.get("equivalencia") or {}).get("code")
            fact.insert(0, ("EQUIVALENCIA 2026: la práctica %s del Nomenclador Único "
                            "equivale al código NBU %s «%s»."
                            % (r["code"], eq, (r["nbu2026"].get("determinacion_2026") or "")))
                        if eq else
                        ("SIN EQUIVALENTE EN 2026: el NBU 2026 no trae un código para esta "
                         "práctica del Único. Conserva la U.B. del convenio."))
            if (d.get("ub_app") is not None and d.get("ub") is not None
                    and abs(float(d["ub"]) - float(d["ub_app"])) > 1e-9):
                fact.insert(1, "U.B. ACTUALIZADA 2026: pasa de %s a %s U.B. Liquidar con el "
                               "valor nuevo desde la vigencia del convenio."
                            % (d["ub_app"], d["ub"]))
            if _ab_u and r["code"] != records[_ab_u]["code"] and r["nbu2026"].get("estado") in (
                    "vigente", "sin_ub_propia", "presupuesto"):
                fact.append("ACTO BIOQUÍMICO: un (1) acto bioquímico (%s) por prescripción "
                            "médica, cualquiera sea la cantidad de análisis. No se factura "
                            "uno por práctica." % records[_ab_u]["code"])
            if d.get("origen"):
                aut.append("ORIGEN DE LA EQUIVALENCIA: " + d["origen"] + ".")
        if r.get("alerta_cruce_2026"):
            al = r["alerta_cruce_2026"]
            fact.insert(0, "REVISAR EL CRUCE: " + al["motivo"]
                        + (" Candidato del NBU 2026: " + al["candidato"] + "."
                           if al.get("candidato") else "")
                        + " Hasta confirmarlo se liquida con %s U.B." % al.get("ub_conservada"))
            aut.insert(0, "REVISAR EL CRUCE antes de autorizar: " + al["motivo"])
        elif r.get("cruce_aceptado_2026"):
            # Sin marca de alerta, pero la observación queda escrita: el nombre y la
            # determinación siguen sin coincidir, y quien lo audite mañana tiene que
            # ver la advertencia y la respuesta juntas, no la advertencia borrada.
            ac = r["cruce_aceptado_2026"]
            fact.insert(0, "CRUCE REVISADO Y ACEPTADO (%s): %s Se liquida con %s U.B."
                        % (ac.get("fecha", ""), ac["motivo"], ac.get("ub_conservada")))
            aut.insert(0, "CRUCE REVISADO Y ACEPTADO (%s): %s La equivalencia quedó "
                          "confirmada; no hace falta volver a verificarla." 
                       % (ac.get("fecha", ""), ac["motivo"]))
        # `auditoria` es el campo que la app ya muestra y deja editar, y su rótulo
        # dice «Normas de auditoría / facturación»: ahí va la de facturación, sin
        # un campo paralelo que duplique el texto en el .bin. La de autorizaciones
        # va en su propio campo porque es otra lectura y otra pantalla.
        vistas = set()
        previas = [x for x in (r.get("auditoria") or []) if not REEMPLAZADAS.match(x)]
        fact = [x for x in fact + previas if not (x in vistas or vistas.add(x))]
        if fact:
            r["auditoria"] = fact
            af += 1
        if aut:
            r["auditoria_autorizacion"] = aut
            aa += 1
    print(f"NBU 2026: estado en {u26_n} códigos del Único ({u26_al} con alerta de cruce, "
          f"{u26_ac} revisados y aceptados) · "
          f"auditoría de facturación {af} · de autorizaciones {aa}", file=sys.stderr)
