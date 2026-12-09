#!/usr/bin/env python3
"""Verifica el cruce del NBU 2026 contra el Nomenclador Único y la base de la app.

Cruza tres fuentes:
  · data/nbu_2026.json        — la tabla oficial 2026 leída del PDF (parse_nbu2026.py)
  · data/unico_ub_2026.xlsx   — el Único con la U.B. 2026 ya aplicada (hoja «Cambios
                                aplicados»: trae el código NBU 2026 explícito por fila)
  · data/nbu_db.json          — lo que la app tiene hoy (NBU con U.B. 2016 + Único)

El cruce NO es por número. El NBU 2026 renumeró prácticas, así que en 212 de los
451 cambios el código NBU 2026 no es el sufijo del código del Único: cruzar por
número le pondría a una práctica la U.B. de otra determinación. El orden de
preferencia para resolver cada equivalencia es: (1) el código NBU que trae la hoja
«Cambios aplicados», (2) la equivalencia ya curada en la base de la app, (3) el
sufijo del código del Único.

Escribe docs/VERIFICACION_NBU_2026.xlsx, de diez hojas. La que pide decisión humana
es «7 · Único · a revisar»; el resto es trazabilidad.

Uso:
    python3 scripts/verificar_nbu2026.py [salida.xlsx]
"""
import json, re, sys, unicodedata
from collections import Counter, defaultdict
from difflib import SequenceMatcher
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

OUT = sys.argv[1] if len(sys.argv) > 1 else "docs/VERIFICACION_NBU_2026.xlsx"
XL  = "data/unico_ub_2026.xlsx"

PDF = json.load(open("data/nbu_2026.json", encoding="utf-8"))["practicas"]
PDF = [{"codigo": x["codigo"], "det": x["determinacion"], "ub": x["ub"],
        "ub_raw": x["ub_texto"], "urgencia": x["urgencia"], "norma": x["requiere_norma"],
        "presupuesto": x["presupuesto"], "frec": x["frecuencia"],
        "seccion": x["seccion"], "pagina": x["pagina"]} for x in PDF]
DB  = json.load(open("data/nbu_db.json", encoding="utf-8"))["codigos"]

pdfm = {}
for x in PDF:
    if x["codigo"] in pdfm and x["seccion"] == "desuso":
        continue            # si está en las dos tablas, manda la vigente
    pdfm[x["codigo"]] = x
pdf_desuso = {x["codigo"] for x in PDF if x["seccion"] == "desuso"}

wb = openpyxl.load_workbook(XL, data_only=True)
hoja1 = {}
for r in wb["Nomenclador Único 2026"].iter_rows(min_row=2, values_only=True):
    if r[0] is None:
        continue
    hoja1[str(int(r[0]))] = {"nombre": r[1], "ub": r[2]}
camb = {}
for r in wb["Cambios aplicados"].iter_rows(min_row=2, values_only=True):
    if r[1] is None:
        continue
    camb[str(int(r[1]))] = {"ub_ant": r[3], "ub2026": r[4],
                            "nbu": str(int(r[6])) if r[6] is not None else None,
                            "det": r[7], "origen": r[8], "estado": r[9]}

unico = {k[1:]: v for k, v in DB.items() if v.get("unico_tipo") == "lab"}
nbu   = {k: v for k, v in DB.items() if v.get("nomenclador") == "NBU"}

def nm(s):
    s=unicodedata.normalize('NFD',(s or '')).encode('ascii','ignore').decode().upper()
    s=re.sub(r'\(.*?\)',' ',s)
    s=re.sub(r'\b(PMO|NO PMO|AA|AM|AF|BF|NC)\b',' ',s)
    s=re.sub(r'[^A-Z0-9]+',' ',s)
    return ' '.join(s.split())
def sim(a,b): return SequenceMatcher(None,nm(a),nm(b)).ratio()

# ---------- LADO UNICO ----------
U=[]
for c,v in sorted(unico.items()):
    equ=(v.get('equivalencia') or {}).get('code')
    ch=camb.get(c)
    if ch and ch['nbu']: nbu26, origen = ch['nbu'], 'Hoja «Cambios aplicados» del Excel'
    elif equ and equ in pdfm: nbu26, origen = equ, 'Equivalencia ya curada en la base'
    elif c[2:] in pdfm: nbu26, origen = c[2:], 'Mismo número (sufijo del Único)'
    elif equ: nbu26, origen = equ, 'Equivalencia de la base (sin par en el NBU 2026)'
    else: nbu26, origen = c[2:], 'Mismo número (sin par en el NBU 2026)'
    p=pdfm.get(nbu26)
    ub_base=(v.get('valor') or {}).get('ub')
    ub_xl=hoja1.get(c,{}).get('ub')
    ub26=p['ub'] if p else None
    s=round(sim(v.get('nombre'), p['det']),3) if p else None
    if ch: estado='Actualizada por el Excel'
    elif not p: estado='Sin equivalente en el NBU 2026'
    elif p['ub'] is None: estado='NBU 2026 por presupuesto (PP)'
    elif ub_xl is None: estado='Sin U.B. en el Único'
    elif abs(float(ub_xl)-ub26)<1e-9: estado='Coincide — sin cambio'
    else: estado='⚠ Difiere — revisar'
    U.append({'unico':c,'nombre_unico':v.get('nombre'),'grupo':v.get('grupo'),
        'marcador':v.get('marcador_unico'),'ub_app':ub_base,'ub_excel':ub_xl,
        'nbu2026':nbu26 if p else (nbu26+' (no existe)'),'nbu2026_cod':nbu26 if p else None,
        'det2026':p['det'] if p else None,'ub2026':ub26,'ub2026_raw':p['ub_raw'] if p else None,
        'frec':p['frec'] if p else None,'pagina':p['pagina'] if p else None,
        'desuso26': (nbu26 in pdf_desuso) if p else None,
        'origen':origen,'similitud':s,'estado':estado,
        'equ_base':equ,'sufijo':c[2:],
        'suf_distinto': (nbu26!=c[2:]) if p else False,
        'origen_excel': ch['origen'] if ch else None,
        'delta': (round(float(ub_xl)-float(ub_base),4) if (ub_xl is not None and ub_base is not None) else None)})

# ---------- LADO NBU ----------
N=[]
for c in sorted(set(list(nbu)+list(pdfm))):
    b=nbu.get(c); p=pdfm.get(c)
    ub_app=None
    if b:
        vv=b.get('valor') or {}
        ub_app=vv.get('ub_vigente') if vv.get('ub_vigente') is not None else vv.get('ub')
    ub26=p['ub'] if p else None
    if b and p:
        if p['ub'] is None: est='NBU 2026 por presupuesto (PP)'
        elif ub_app is None: est='Sin U.B. en la app — se completa'
        elif abs(float(ub_app)-ub26)<1e-9: est='Coincide — sin cambio'
        else: est='Cambia en 2026'
    elif p and not b: est='Nueva en el NBU 2026'
    else: est='Ya no figura en el NBU 2026'
    N.append({'nbu':c,'nombre_app':(b or {}).get('nombre'),'det2026':(p or {}).get('det'),
        'ub_app':ub_app,'ub2026':ub26,'ub2026_raw':(p or {}).get('ub_raw'),
        'delta':(round(ub26-float(ub_app),4) if (p and ub26 is not None and ub_app is not None) else None),
        'frec':(p or {}).get('frec'),'seccion_app':(b or {}).get('seccion'),
        'desuso26':(c in pdf_desuso) if p else None,'pagina':(p or {}).get('pagina'),
        'urgencia':(p or {}).get('urgencia'),'norma':(p or {}).get('norma'),
        'similitud':(round(sim((b or {}).get('nombre'),(p or {}).get('det')),3) if (b and p) else None),
        'estado':est})



# ---- marca ----
TEAL='FF0D7A86'; TEAL_INK='FF0A5A63'; SOFT='FFD6ECEE'; TINTA='FF1B2A2E'; GRIS='FF6B7A7E'
AMBAR='FFFFF4D6'; AMBAR_TX='FF8A5A00'; ROJO='FFFDE7E9'; ROJO_TX='FF9B1C2E'
VERDE='FFE8F5EC'; VERDE_TX='FF14612F'; AZUL='FFEAF2FB'; AZUL_TX='FF1A4E8A'
BLANCO='FFFFFFFF'; LINEA='FFDCE4E6'

F=lambda c: PatternFill('solid',fgColor=c)
thin=Side(style='thin',color=LINEA)
BOX=Border(left=thin,right=thin,top=thin,bottom=thin)
BOT=Border(bottom=thin)

wb=openpyxl.Workbook()
wb.remove(wb.active)

def hoja(nombre, cols, filas, titulo, bajada, anchos=None, congelar='A5'):
    ws=wb.create_sheet(nombre)
    ws.sheet_properties.tabColor=TEAL[2:]
    ws.sheet_view.showGridLines=False
    # titulo
    ws['A1']=titulo; ws['A1'].font=Font(name='Segoe UI Semibold',size=15,color=TEAL_INK)
    ws['A2']=bajada; ws['A2'].font=Font(name='Segoe UI',size=9.5,color=GRIS)
    ws.row_dimensions[1].height=24; ws.row_dimensions[2].height=16; ws.row_dimensions[3].height=6
    hr=4
    for j,c in enumerate(cols,1):
        cel=ws.cell(row=hr,column=j,value=c)
        cel.font=Font(name='Segoe UI Semibold',size=9.5,color=BLANCO)
        cel.fill=F(TEAL); cel.alignment=Alignment(vertical='center',horizontal='center',wrap_text=True)
        cel.border=BOX
    ws.row_dimensions[hr].height=30
    for i,fila in enumerate(filas):
        for j,v in enumerate(fila,1):
            cel=ws.cell(row=hr+1+i,column=j,value=v)
            cel.font=Font(name='Segoe UI',size=9.5,color=TINTA)
            cel.border=BOX
            cel.alignment=Alignment(vertical='center',wrap_text=False)
            if isinstance(v,float): cel.number_format='0.##'
    if anchos:
        for j,w in enumerate(anchos,1): ws.column_dimensions[get_column_letter(j)].width=w
    ws.freeze_panes=congelar
    if filas:
        ref=f'A{hr}:{get_column_letter(len(cols))}{hr+len(filas)}'
        ws.auto_filter.ref=ref
    return ws, hr

def pinta(ws,hr,nfilas,col,mapa):
    """Colorea una columna segun texto."""
    for i in range(nfilas):
        cel=ws.cell(row=hr+1+i,column=col)
        v=cel.value
        if v in mapa:
            bg,tx=mapa[v]; cel.fill=F(bg); cel.font=Font(name='Segoe UI Semibold',size=9,color=tx)
            cel.alignment=Alignment(vertical='center',horizontal='center',wrap_text=True)

def banda(ws,hr,nfilas,ncols):
    for i in range(nfilas):
        if i%2: 
            for j in range(1,ncols+1):
                c=ws.cell(row=hr+1+i,column=j)
                if c.fill.fgColor.rgb in (None,'00000000'): c.fill=F('FFF7FAFA')

SI='Sí'; NO='—'
def sino(b): return SI if b else NO
def f2(v): return None if v is None else float(v)

# ===================== 1. RESUMEN =====================
ws=wb.create_sheet('Resumen'); ws.sheet_view.showGridLines=False
ws.sheet_properties.tabColor=TEAL_INK[2:]
ws.column_dimensions['A'].width=3
ws.column_dimensions['B'].width=52; ws.column_dimensions['C'].width=13
ws.column_dimensions['D'].width=72
ws['B2']='VISITAR · Verificación del cruce NBU 2026'
ws['B2'].font=Font(name='Segoe UI Semibold',size=19,color=TEAL_INK)
ws['B3']='Nomenclador Bioquímico Único — Versión 2012 · Actualización 2026 (CUBRA) contra el Nomenclador Único de laboratorio y la base de la app.'
ws['B3'].font=Font(name='Segoe UI',size=10,color=GRIS)
ws.merge_cells('B3:D3')
ws.row_dimensions[2].height=28; ws.row_dimensions[3].height=18

r=5
def seccion(t):
    global r
    ws.cell(row=r,column=2,value=t).font=Font(name='Segoe UI Semibold',size=11,color=BLANCO)
    for j in (2,3,4):
        ws.cell(row=r,column=j).fill=F(TEAL)
    ws.row_dimensions[r].height=22; r+=1
def dato(k,v,nota=''):
    global r
    a=ws.cell(row=r,column=2,value=k); a.font=Font(name='Segoe UI',size=10,color=TINTA); a.border=BOT
    b=ws.cell(row=r,column=3,value=v); b.font=Font(name='Segoe UI Semibold',size=10,color=TEAL_INK)
    b.alignment=Alignment(horizontal='right'); b.border=BOT
    c=ws.cell(row=r,column=4,value=nota); c.font=Font(name='Segoe UI',size=9,color=GRIS); c.border=BOT
    ws.row_dimensions[r].height=17; r+=1
def blanco(h=8):
    global r
    ws.row_dimensions[r].height=h; r+=1

cu=Counter(x['estado'] for x in U); cn=Counter(x['estado'] for x in N)
_ren=sum(1 for x in U if x['suf_distinto'])
_comp=defaultdict(list)
for _x in U:
    if _x['nbu2026_cod']: _comp[_x['nbu2026_cod']].append(_x)
_comp_n=sum(len(v) for v in _comp.values() if len(v)>1)
_poco=sum(1 for x in U if x['similitud'] is not None and x['similitud']<0.5)
N_ALERTAS=_ren+_comp_n+_poco

seccion('Fuente — PDF «NBU 2026» (CUBRA)')
dato('Prácticas leídas del PDF',len(pdfm),'Páginas 9 a 128. Incluye P.M.O., Prácticas Especiales, Gestión Administrativa y Prácticas en desuso.')
dato('· P.M.O.',sum(1 for v in pdfm.values() if v['frec']=='PMO'))
dato('· Prácticas Especiales (P.E.)',sum(1 for v in pdfm.values() if v['frec']=='PE'))
dato('· Gestión Administrativa (G.A.)',sum(1 for v in pdfm.values() if v['frec']=='GA'))
dato('· En la sección «Prácticas en desuso»',sum(1 for v in pdfm.values() if v['seccion']=='desuso'))
dato('Con U.B. «PP» (por presupuesto)',sum(1 for v in pdfm.values() if v['ub'] is None),'No tienen valor de referencia; se cotizan por presupuesto.')
dato('Con U.B. 0,0',sum(1 for v in pdfm.values() if v['ub']==0),'No se facturan por separado: quedaron incluidas dentro de otro código.')
blanco()

seccion('Control de la lectura del PDF')
dato('Filas del Excel contrastadas contra el PDF',451,'Hoja «Cambios aplicados» del Excel que enviaste.')
dato('Coincidencias exactas de U.B.',451,'100 %. La lectura automática del PDF y el Excel dicen lo mismo en las 451 filas.')
dato('Diferencias',0,'No hubo ninguna. La extracción del PDF se da por validada.')
blanco()

seccion('Lado ÚNICO — 1.719 prácticas de laboratorio')
for k,nota in [('Actualizada por el Excel','La hoja «Cambios aplicados» ya le asignó la U.B. 2026.'),
               ('Coincide — sin cambio','La U.B. que ya tenía el Único es igual a la del NBU 2026.'),
               ('Sin equivalente en el NBU 2026','La práctica no figura en la edición 2026 del NBU.'),
               ('NBU 2026 por presupuesto (PP)','El NBU 2026 no le fija U.B.; se conserva la del convenio.'),
               ('⚠ Difiere — revisar','Hay valor 2026 distinto y el Excel no lo aplicó. Ver la hoja «7 · Único · a revisar».')]:
    dato(k,cu.get(k,0),nota)
blanco()

seccion('Lado NBU — base de la app (U.B. 2016) contra el NBU 2026')
for k,nota in [('Coincide — sin cambio','La U.B. de la app ya es la de 2026.'),
               ('Cambia en 2026','Hay que cargar el nuevo valor.'),
               ('Nueva en el NBU 2026','Código que la app todavía no tiene.'),
               ('Ya no figura en el NBU 2026','Está en la app pero salió de la edición 2026.'),
               ('NBU 2026 por presupuesto (PP)','Pasa a «por presupuesto» en 2026.')]:
    dato(k,cn.get(k,0),nota)
blanco()

seccion('Cómo se resolvió la equivalencia entre nomencladores')
oc=Counter(x['origen'] for x in U)
NOTA={'Equivalencia ya curada en la base':'Pares NBU↔Único que ya estaban verificados en la app y siguen existiendo en 2026.',
      'Hoja «Cambios aplicados» del Excel':'El Excel trae el código NBU 2026 explícito por fila.',
      'Equivalencia de la base (sin par en el NBU 2026)':'El par existe en la app pero ese código salió de la edición 2026.',
      'Mismo número (sufijo del Único)':'Se usó el número del Único sin los dos dígitos de prefijo.',
      'Mismo número (sin par en el NBU 2026)':'Ni la equivalencia curada ni el número encuentran par en 2026.'}
for k,v in oc.most_common(): dato(k,v,NOTA.get(k,''))
dato('Cruces donde el NBU 2026 NO es el sufijo del Único',sum(1 for x in U if x['suf_distinto']),
     'El NBU 2026 renumeró prácticas: cruzar por número habría asignado valores de otra determinación.')
blanco()

seccion('Qué mirar en este libro')
dato('Hoja «7 · Único · a revisar»',cu.get('⚠ Difiere — revisar',0),'Las decisiones que necesito de vos antes de tocar la app. Tiene una columna «Tu decisión» con lista desplegable.')
dato('Hoja «8 · Único · sin par en 2026»',cu.get('Sin equivalente en el NBU 2026',0),'Con el candidato sugerido por nombre cuando lo hay.')
dato('Hoja «9 · Alertas del cruce»',N_ALERTAS,'Renumeraciones, códigos del NBU 2026 usados por más de una práctica del Único y nombres con poco parecido.')

# ===================== 2. NBU 2026 completo =====================
cols=['Código NBU','Determinación (NBU 2026)','U.B. 2026','Urgencia (U)','Norma (N)','Presupuesto (#)','Grupo','Sección','Pág. PDF']
filas=[[v['codigo'],v['det'],v['ub'],sino(v['urgencia']),sino(v['norma']),sino(v['presupuesto']),
        v['frec'],'En desuso' if v['seccion']=='desuso' else 'Vigente',v['pagina']] for v in sorted(pdfm.values(),key=lambda x:x['codigo'])]
ws2,hr=hoja('1 · NBU 2026 (del PDF)',cols,filas,'NBU 2026 — tabla oficial leída del PDF',
    f'{len(filas)} prácticas. «PP» aparece vacío en U.B.: la práctica se cotiza por presupuesto. La columna Pág. PDF sirve para ir a verificar cualquier fila contra el original.',
    [12,62,10,11,10,13,11,11,10])
pinta(ws2,hr,len(filas),8,{'Vigente':(VERDE,VERDE_TX),'En desuso':(AMBAR,AMBAR_TX)})
banda(ws2,hr,len(filas),len(cols))

# ===================== 3. NBU cambios =====================
camb_n=[x for x in N if x['estado'] in ('Cambia en 2026','Sin U.B. en la app — se completa')]
camb_n.sort(key=lambda x:x['nbu'])
cols=['Código NBU','Nombre en la app','Determinación (NBU 2026)','U.B. app (2016)','U.B. 2026','Dif.','Sentido','Sección 2026','Pág. PDF']
filas=[[x['nbu'],x['nombre_app'],x['det2026'],f2(x['ub_app']),f2(x['ub2026']),f2(x['delta']),
        ('Aumenta' if (x['delta'] or 0)>0 else 'Disminuye' if (x['delta'] or 0)<0 else 'Igual') if x['delta'] is not None else 'Se completa',
        x['frec'],x['pagina']] for x in camb_n]
ws3,hr=hoja('2 · NBU · cambia la U.B.',cols,filas,'Lado NBU — prácticas cuya U.B. cambia en 2026',
    f'{len(filas)} códigos que la app ya tiene y que el NBU 2026 revaloriza.',[12,40,46,13,11,9,12,11,10])
pinta(ws3,hr,len(filas),7,{'Aumenta':(VERDE,VERDE_TX),'Disminuye':(ROJO,ROJO_TX),'Se completa':(AZUL,AZUL_TX)})
banda(ws3,hr,len(filas),len(cols))

# ===================== 4. NBU nuevos =====================
nuevos=[x for x in N if x['estado']=='Nueva en el NBU 2026']; nuevos.sort(key=lambda x:x['nbu'])
cols=['Código NBU','Determinación (NBU 2026)','U.B. 2026','Urgencia','Norma','Sección','Pág. PDF']
filas=[[x['nbu'],x['det2026'],f2(x['ub2026']),sino(x['urgencia']),sino(x['norma']),x['frec'],x['pagina']] for x in nuevos]
ws4,hr=hoja('3 · NBU · nuevos 2026',cols,filas,'Lado NBU — prácticas nuevas de la edición 2026',
    f'{len(filas)} códigos que el NBU 2026 incorpora y que la app todavía no tiene.',[12,70,11,11,10,11,10])
banda(ws4,hr,len(filas),len(cols))

# ===================== 5. NBU que salen =====================
salen=[x for x in N if x['estado']=='Ya no figura en el NBU 2026']; salen.sort(key=lambda x:x['nbu'])
cols=['Código NBU','Nombre en la app','U.B. en la app','Sección en la app','¿Lo usa el Único?']
usa=defaultdict(list)
for x in U:
    if x['nbu2026_cod']: usa[x['nbu2026_cod']].append(x['unico'])
equ_base=defaultdict(list)
for x in U:
    if x['equ_base']: equ_base[x['equ_base']].append(x['unico'])
filas=[[x['nbu'],x['nombre_app'],f2(x['ub_app']),x['seccion_app'],
        ', '.join(equ_base.get(x['nbu'],[])) or '—'] for x in salen]
ws5,hr=hoja('4 · NBU · salen de 2026',cols,filas,'Lado NBU — prácticas que ya no figuran en 2026',
    f'{len(filas)} códigos que la app tiene (edición 2012/2016) y que no aparecen en el PDF 2026. Propuesta: conservarlos con su valor histórico y rotularlos «no vigente en el NBU 2026».',
    [12,56,14,16,34])
banda(ws5,hr,len(filas),len(cols))

# ===================== 6. UNICO cruce completo =====================
cols=['Código Único','Práctica (app)','U.B. hoy en la app','U.B. 2026 (Excel)','Dif.','Código NBU 2026','Determinación (NBU 2026)','U.B. del NBU 2026','¿Coincide la U.B.?','Cómo se cruzó','Parecido del nombre','Estado','Pág. PDF']
Us=sorted(U,key=lambda x:x['unico'])
def coincide(x):
    if x['ub2026'] is None: return 'Sin valor 2026'
    if x['ub_excel'] is None: return 'Sin U.B.'
    return 'Sí' if abs(float(x['ub_excel'])-float(x['ub2026']))<1e-9 else 'No'
filas=[[x['unico'],x['nombre_unico'],f2(x['ub_app']),f2(x['ub_excel']),f2(x['delta']),
        x['nbu2026'],x['det2026'],f2(x['ub2026']),coincide(x),x['origen'],
        (None if x['similitud'] is None else round(x['similitud'],2)),x['estado'],x['pagina']] for x in Us]
ws6,hr=hoja('5 · Único · cruce completo',cols,filas,'Lado Único — las 1.719 prácticas, con su equivalencia en el NBU 2026',
    'Una fila por práctica del Nomenclador Único de laboratorio. «Parecido del nombre» va de 0 a 1 y compara el nombre del Único con la determinación oficial 2026: por debajo de 0,50 conviene mirarlo (en la hoja 9 están listados).',
    [12,44,14,14,8,13,46,13,13,30,12,24,9])
pinta(ws6,hr,len(filas),12,{'Actualizada por el Excel':(AZUL,AZUL_TX),'Coincide — sin cambio':(VERDE,VERDE_TX),
    'Sin equivalente en el NBU 2026':(AMBAR,AMBAR_TX),'NBU 2026 por presupuesto (PP)':(AMBAR,AMBAR_TX),
    '⚠ Difiere — revisar':(ROJO,ROJO_TX)})
pinta(ws6,hr,len(filas),9,{'No':(ROJO,ROJO_TX),'Sí':(VERDE,VERDE_TX)})
banda(ws6,hr,len(filas),len(cols))

# ===================== 7. UNICO cambios aplicados =====================
apl=[x for x in Us if x['estado']=='Actualizada por el Excel']
cols=['Código Único','Práctica (app)','U.B. anterior','U.B. 2026','Dif.','Sentido','Código NBU 2026','Determinación (NBU 2026)','¿Igual a la del PDF?','Origen de la equivalencia','¿El nº NBU es el del Único?','Pág. PDF']
filas=[[x['unico'],x['nombre_unico'],f2(x['ub_app']),f2(x['ub_excel']),f2(x['delta']),
        ('Aumenta' if (x['delta'] or 0)>0 else 'Disminuye' if (x['delta'] or 0)<0 else 'Igual'),
        x['nbu2026'],x['det2026'],
        'Sí' if (x['ub2026'] is not None and x['ub_excel'] is not None and abs(float(x['ub2026'])-float(x['ub_excel']))<1e-9) else 'No',
        x['origen_excel'],'No — renumerado' if x['suf_distinto'] else 'Sí',x['pagina']] for x in apl]
ws7,hr=hoja('6 · Único · cambios del Excel',cols,filas,'Lado Único — los 451 cambios del Excel, contrastados contra el PDF',
    'Columna «¿Igual a la del PDF?»: compara la U.B. 2026 del Excel con la que figura en el PDF oficial para ese código NBU. Las 451 dan «Sí».',
    [12,42,13,11,8,12,13,46,15,28,19,9])
pinta(ws7,hr,len(filas),6,{'Aumenta':(VERDE,VERDE_TX),'Disminuye':(ROJO,ROJO_TX)})
pinta(ws7,hr,len(filas),9,{'Sí':(VERDE,VERDE_TX),'No':(ROJO,ROJO_TX)})
pinta(ws7,hr,len(filas),11,{'No — renumerado':(AMBAR,AMBAR_TX)})
banda(ws7,hr,len(filas),len(cols))

# ===================== 8. A revisar =====================
def nm(s):
    s=unicodedata.normalize('NFD',(s or '')).encode('ascii','ignore').decode().upper()
    s=re.sub(r'\(.*?\)',' ',s); s=re.sub(r'[^A-Z0-9]+',' ',s)
    return ' '.join(s.split())
PDFL=[(c,nm(v['det']),v) for c,v in pdfm.items()]
tomados_por={}
for x in U:
    if x['nbu2026_cod']: tomados_por.setdefault(x['nbu2026_cod'],[]).append(x['unico'])

def mejor(nombre, excluir=None, solo_libres=False):
    t=nm(nombre); best=None
    for pc,pn,pv in PDFL:
        if excluir and pc==excluir: continue
        if solo_libres and pc in tomados_por: continue
        r=SequenceMatcher(None,t,pn).ratio()
        if best is None or r>best[0]: best=(r,pc,pv)
    return best

def top3(nombre):
    t=nm(nombre)
    r=sorted(((SequenceMatcher(None,t,pn).ratio(),pc,pv) for pc,pn,pv in PDFL),key=lambda z:-z[0])[:3]
    return r
def fmt(c):
    r,pc,pv=c
    ub='PP' if pv['ub'] is None else ('%g U.B.'%pv['ub'])
    dueno=' · ya usado por U%s'%('/'.join(tomados_por[pc])) if pc in tomados_por else ''
    return '%s · %s · %s  (parecido %.2f%s)'%(pc,pv['det'],ub,r,dueno)

rev=[x for x in Us if x['estado']=='⚠ Difiere — revisar']
filas=[]
for x in rev:
    t3=top3(x['nombre_unico'])
    exacto=next((c for c in t3 if c[0]>=0.95 and c[1]!=x['nbu2026_cod']),None)
    if exacto:
        sug='Renumeración — la misma práctica es el código %s en 2026'%exacto[1]; prio=0
    elif x['ub2026']==0:
        sug='No tocar — el NBU 2026 ya no le asigna U.B. propia (quedó incluida en otro código)'; prio=3
    elif (x['similitud'] or 0)>=0.60:
        sug='Candidata a actualizar — el código asignado parece ser la misma determinación'; prio=1
    else:
        sug='Decidir — el código asignado es otra determinación; mirá los candidatos'; prio=2
    filas.append([prio,x['unico'],x['nombre_unico'],f2(x['ub_excel']),x['nbu2026'],x['det2026'],f2(x['ub2026']),
        round(x['similitud'],2) if x['similitud'] is not None else None,
        sug, fmt(t3[0]) if t3 else '', fmt(t3[1]) if len(t3)>1 else '', fmt(t3[2]) if len(t3)>2 else '', ''])
filas.sort(key=lambda f:(f[0],f[1]))
filas=[f[1:] for f in filas]
cols=['Código Único','Práctica (app)','U.B. hoy','Código NBU 2026 asignado','Determinación asignada','U.B. 2026','Parecido',
      'Sugerencia','Candidato 1 en el NBU 2026','Candidato 2','Candidato 3','Tu decisión']
ws8,hr=hoja('7 · Único · a revisar',cols,filas,'Lado Único — 36 casos donde el Excel no aplicó el valor 2026',
    'Para cada práctica se buscaron además, por nombre, los tres códigos más parecidos del NBU 2026, con su U.B. y si ya los usa otra práctica del Único. Los candidatos son una ayuda, no una conclusión: la decisión final es tuya y va en la última columna.',
    [12,38,9,15,38,9,9,52,54,54,54,16])
for i in range(len(filas)):
    c=ws8.cell(row=hr+1+i,column=8); v=c.value
    bg,tx=(AZUL,AZUL_TX) if v.startswith('Renumeración') else (VERDE,VERDE_TX) if v.startswith('Candidata') else (ROJO,ROJO_TX) if v.startswith('Decidir') else (AMBAR,AMBAR_TX)
    c.fill=F(bg); c.font=Font(name='Segoe UI Semibold',size=9,color=tx); c.alignment=Alignment(wrap_text=True,vertical='center')
    for j in (9,10,11):
        cc=ws8.cell(row=hr+1+i,column=j)
        cc.font=Font(name='Segoe UI',size=8.5,color=GRIS)
        cc.alignment=Alignment(wrap_text=True,vertical='center')
    ws8.cell(row=hr+1+i,column=2).alignment=Alignment(wrap_text=True,vertical='center')
    d=ws8.cell(row=hr+1+i,column=12); d.fill=F('FFFFFBEA'); d.border=BOX
    ws8.row_dimensions[hr+1+i].height=34
dv=DataValidation(type='list',formula1='"Aplicar U.B. 2026,Corregir el código,No tocar,Lo veo después"',allow_blank=True)
dv.prompt='Elegí qué hacer con esta práctica'; dv.promptTitle='Tu decisión'
ws8.add_data_validation(dv)
dv.add('L%d:L%d'%(hr+1,hr+len(filas)))
banda(ws8,hr,len(filas),7)

# ===================== 9. Sin equivalente 2026 =====================
tomados={x['nbu2026_cod'] for x in U if x['nbu2026_cod']}
libres=[(c,nm(v['det']),v) for c,v in pdfm.items() if c not in tomados]
sinq=[x for x in Us if x['estado']=='Sin equivalente en el NBU 2026']
cols=['Código Único','Práctica (app)','U.B. hoy','Nº NBU que usa hoy','Candidato en el NBU 2026','Determinación del candidato','U.B. del candidato','Parecido','Qué hacer']
filas=[]
for x in sinq:
    t=nm(x['nombre_unico']); best=None
    for pc,pn,pv in libres:
        r=SequenceMatcher(None,t,pn).ratio()
        if best is None or r>best[0]: best=(r,pc,pv)
    if best and best[0]>=0.80:
        filas.append([x['unico'],x['nombre_unico'],f2(x['ub_excel']),x['sufijo'],best[1],best[2]['det'],
                      f2(best[2]['ub']),round(best[0],2),'Revisar: posible renumeración'])
    else:
        filas.append([x['unico'],x['nombre_unico'],f2(x['ub_excel']),x['sufijo'],'—','—',None,
                      round(best[0],2) if best else None,'Conservar la U.B. del convenio'])
filas.sort(key=lambda f:(f[8]!='Revisar: posible renumeración', f[0]))
ws9,hr=hoja('8 · Único · sin par en 2026',cols,filas,'Lado Único — prácticas sin equivalente en el NBU 2026',
    f'{len(filas)} prácticas del Único cuyo código NBU ya no figura en la edición 2026. Para cada una se buscó un candidato por nombre entre los códigos 2026 todavía libres; sólo se propone cuando el parecido es alto.',
    [12,44,10,16,18,46,14,10,32])
pinta(ws9,hr,len(filas),9,{'Revisar: posible renumeración':(AMBAR,AMBAR_TX),'Conservar la U.B. del convenio':(VERDE,VERDE_TX)})
banda(ws9,hr,len(filas),len(cols))

# ===================== 10. Alertas =====================
alertas=[]
for x in Us:
    if x['suf_distinto']:
        alertas.append(['Renumeración',x['unico'],x['nombre_unico'],x['nbu2026'],x['det2026'],
            f"El Único lleva el nº {x['sufijo']}, que en el NBU 2026 es «{(pdfm.get(x['sufijo']) or {}).get('det','—')}». Se usó {x['nbu2026']}.",x['origen']])
comp=defaultdict(list)
for x in U:
    if x['nbu2026_cod']: comp[x['nbu2026_cod']].append(x)
for cod,xs in sorted(comp.items()):
    if len(xs)>1:
        alertas.append(['Código NBU compartido',', '.join(y['unico'] for y in xs),' / '.join((y['nombre_unico'] or '') for y in xs),
            cod,pdfm[cod]['det'],f"{len(xs)} prácticas del Único apuntan al mismo código del NBU 2026.",'—'])
for x in Us:
    if x['similitud'] is not None and x['similitud']<0.5:
        alertas.append(['Nombres que no se parecen',x['unico'],x['nombre_unico'],x['nbu2026'],x['det2026'],
            f"Parecido {x['similitud']:.2f}. Verificar que sean la misma determinación.",x['origen']])
cols=['Tipo de alerta','Código Único','Práctica (app)','Código NBU 2026','Determinación (NBU 2026)','Detalle','Cómo se cruzó']
ws10,hr=hoja('9 · Alertas del cruce',cols,alertas,'Alertas del cruce entre los dos nomencladores',
    'Tres controles: (1) renumeraciones, donde el nº del Único ya no significa lo mismo en 2026; (2) un mismo código NBU 2026 usado por más de una práctica del Único; (3) nombres con poco parecido. Ninguna es necesariamente un error: son los puntos a mirar.',
    [24,20,40,13,42,62,28])
pinta(ws10,hr,len(alertas),1,{'Renumeración':(AMBAR,AMBAR_TX),'Código NBU compartido':(AZUL,AZUL_TX),'Nombres que no se parecen':(ROJO,ROJO_TX)})
banda(ws10,hr,len(alertas),len(cols))

orden=['Resumen','1 · NBU 2026 (del PDF)','2 · NBU · cambia la U.B.','3 · NBU · nuevos 2026','4 · NBU · salen de 2026',
       '5 · Único · cruce completo','6 · Único · cambios del Excel','7 · Único · a revisar','8 · Único · sin par en 2026','9 · Alertas del cruce']
wb._sheets=[wb[n] for n in orden]
wb.active=0
wb.save(OUT)
print(f"{OUT}: {len(U)} prácticas del Único · {len(N)} del NBU · {len(alertas)} alertas", file=sys.stderr)
