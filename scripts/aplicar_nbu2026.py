#!/usr/bin/env python3
"""Aplica el NBU 2026 sobre `data/nbu_db.json`, la base publicada.

Por qué no alcanza con `assemble.py`: el assemble arma 6.372 códigos, y la base
publicada tiene 6.478 porque los importadores de capítulo (ver HANDOFF 3.6 y 3.8)
corren DESPUÉS, sobre el JSON ya armado. Reconstruir desde cero para actualizar al
2026 perdería esos 106 códigos y los intermedios de OCR que ya no están en el repo.
Así que la actualización se aplica donde vive el dato, con la misma lógica que usa
el assemble (`scripts/nbu2026_apply.py`), que es lo que evita que los dos caminos
se separen.

    python3 scripts/nbu2026_overlay.py     # 1. el overlay, desde el PDF y el Excel
    python3 scripts/aplicar_nbu2026.py     # 2. esto: lo aplica a data/nbu_db.json
    python3 scripts/inject_db.py           # 3. lo mete en web/nbu_db.bin

Deja `data/nbu_db.json.bak` antes de escribir.
"""
import json, os, re, shutil, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nbu2026_apply import (NOM_FULL_2026, ROTULO_2026, aplicar_nbu2026,
                           estado_unico_y_auditorias, repropagar_unico_lab)

DB = "data/nbu_db.json"
OVERLAY = "data/nbu_2026_overlay.json"

# ---- clasificador de grupo, el mismo criterio que usa assemble.py ----
GRUPOS = [
    ("Gestión administrativa", r"acto bioquimico administrativo|validacion|auditoria|autorizacion de la orden"),
    ("Hematología y hemostasia", r"hemograma|hematocrito|hemoglobin|eritro|plaqueta|coagul|protrombina|kptt|fibrinogeno|leucocit|reticulocit|frotis|medula|factor v|factor viii|antitrombina|dimero"),
    ("Inmunología y autoinmunidad", r"\bac\.|anticuerpo|antigeno|autoanticuerpo|complemento|inmunoglobulina|\bigg\b|\bigm\b|\biga\b|\bige\b|hla|linfocit|citometria|interleu"),
    ("Microbiología y parasitología", r"cultivo|urocultivo|hemocultivo|coprocultivo|antibiograma|bacteri|hongo|micolog|parasit|coproparasit|baar|koch|micobacteri|chagas|toxoplasma|brucel|leptospir|treponema|vdrl"),
    ("Virología", r"virus|viral|hiv|hepatitis|\bhbs|\bhcv|\bhav|citomegalo|epstein|dengue|zika|influenza|covid|sars|rubeola|sarampion|parvovirus|\bhpv|rotavirus"),
    ("Endocrinología y hormonas", r"hormona|\btsh\b|\bt3\b|\bt4\b|tiroid|cortisol|insulina|prolactina|\bfsh\b|\blh\b|estradiol|progesterona|testosterona|paratohormona|\bacth\b|somatomedina|gonadotrofina"),
    ("Genética y biología molecular", r"\bpcr\b|\bdna\b|\brna\b|adn|arn|cariotipo|mutacion|gen\b|genotip|secuenciac|fish\b|cromosom|translocacion|microsatelite|hibridacion"),
    ("Marcadores tumorales", r"\bcea\b|\bpsa\b|\bafp\b|\bca 1|\bca1|\bca 2|marcador tumoral|beta 2 microglobulina|tiroglobulina|calcitonina|cromogranina"),
    ("Toxicología y drogas", r"droga|alcohol|etanol|metanol|cocaina|anfetamina|opiaceo|cannabi|benzodiacep|plomo|mercurio|arsenico|cadmio|pesticida|plaguicida|organofosforad|carbamato|solvente|benceno|tolueno|xileno|hexano|estireno|fenol|cresol|nitrofenol|metabolito"),
    ("Orina y materia fecal", r"orina|urinari|urocultivo|sedimento|proteinuria|glucosuria|cetonuria|clearance|materia fecal|coprolog|sangre oculta|esteatocrito"),
    ("Líquidos y punciones", r"liquido|puncion|liquor|\blcr\b|sinovial|pleural|ascitico|pericardic|amniotic|semen|espermograma|esperma"),
    ("Química clínica y bioquímica general", r"glucemia|glucosa|urea|creatinina|acido urico|colesterol|triglicerid|bilirrubina|transaminasa|\bgot\b|\bgpt\b|fosfatasa|amilasa|lipasa|proteina|albumina|calcio|fosforo|magnesio|sodio|potasio|cloro|hierro|ferritina|transferrina|vitamina|\bldh\b|\bcpk\b|gamma glutamil|ionograma|gasometria|estado acido"),
]
_CACHE = {}


def _norm(s):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", (s or "").lower())
                   if not unicodedata.combining(c))


def classify(nombre, syns=()):
    txt = _norm(nombre) + " " + " ".join(_norm(x) for x in (syns or []))
    for g, pat in GRUPOS:
        if g not in _CACHE:
            _CACHE[g] = re.compile(pat)
        if _CACHE[g].search(txt):
            return g
    return "Otros / general"


FREQ_PAT = re.compile(
    r"seriad|se factura\w* \d?\d?\s?66\d{4}\s?x\s?\d|66\d{4}\s?x\s?\d|"
    r"hasta (?:tres|3|cinco|5|dos|2)|por cada|(?:una|1) vez|por d[ií]a|por a[ñn]o|anual", re.I)


def extract_frecuencia(n):
    """Las frases de frecuencia/seriado de la norma, una por oración."""
    if not n:
        return []
    out = []
    for campo in ("norma", "interpretacion", "trabajo"):
        for fr in re.split(r"(?<=[.;])\s+", n.get(campo) or ""):
            fr = fr.strip(" -·")
            if fr and FREQ_PAT.search(fr) and fr not in out:
                out.append(fr)
    return out


def main():
    db = json.load(open(DB, encoding="utf-8"))
    records = db["codigos"]
    antes = len(records)

    OV = aplicar_nbu2026(records, classify, extract_frecuencia, OVERLAY)
    if not OV:
        sys.exit("falta " + OVERLAY)

    # el parentesco inverso: quien incluye a otro, aparece en el «incluido en» de aquél
    for code, r in records.items():
        for tgt in (r.get("relaciones") or {}).get("incluye") or []:
            if tgt in records:
                records[tgt].setdefault("_calc", []).append(code)
    for r in records.values():
        calc = r.pop("_calc", [])
        if calc:
            rel = r.setdefault("relaciones", {"incluye": [], "no_incluye": [], "incluido_en": []})
            rel["incluido_en"] = sorted(set((rel.get("incluido_en") or []) + calc))

    repropagar_unico_lab(records, OV)
    estado_unico_y_auditorias(records, OV, db.get("leyes") or [])

    # las correcciones curadas a mano le ganan a lo que se genera
    try:
        CORR = json.load(open("data/correcciones_curadas.json", encoding="utf-8"))
    except FileNotFoundError:
        CORR = {"codigos": {}}
    ncorr = 0
    for code, ov in (CORR.get("codigos") or {}).items():
        r = records.get(code)
        if not r:
            continue
        if ov.get("nombre"):
            r["nombre"] = ov["nombre"]
        if "norma" in ov:
            r["norma"] = ov["norma"]
        if "auditoria" in ov:
            r["auditoria"] = ov["auditoria"]
        ncorr += 1
    print(f"correcciones curadas reaplicadas: {ncorr}", file=sys.stderr)

    # el encabezado de la base: lo lee la pantalla «Fuentes» de la app
    from collections import Counter
    meta = db.setdefault("meta", {})
    meta["fuente"] = ("NBU — Nomenclador Bioquímico Único · Versión 2012 · Actualización "
                      "2026 (CUBRA) + Catálogo de Prestaciones del PMO (Res. 201/2002, "
                      "S.S. Salud)")
    meta["total_codigos"] = len(records)
    meta["nomenclador_counts"] = dict(Counter(r.get("nomenclador") for r in records.values()))
    meta["grupos"] = dict(Counter(r.get("grupo") for r in records.values()).most_common())
    meta["nbu_edicion"] = ROTULO_2026
    meta["nbu_nomenclador_full"] = NOM_FULL_2026
    meta["nbu2026"] = {"rotulo": ROTULO_2026, "fuente": OV["fuente"],
                       "regla_valor": OV["regla_valor"], "resumen": OV["resumen"],
                       "pendientes": OV["unico_pendientes"],
                       "alertas": OV["unico_alertas"],
                       "no_vigentes_2026": sorted(OV["no_vigentes_2026"]),
                       "normativa": OV["normativa"]}

    shutil.copy(DB, DB + ".bak")
    json.dump(db, open(DB, "w", encoding="utf-8"), ensure_ascii=False)
    print(f"{DB}: {antes} → {len(records)} códigos", file=sys.stderr)


if __name__ == "__main__":
    main()
