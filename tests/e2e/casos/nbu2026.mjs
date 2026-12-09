// Caso "nbu2026": la actualización 2026 del NBU (CUBRA) cargada en la app.
//
// Lo que prueba, que es lo que cuesta plata si falla:
//   · la ficha abre con «Estado en el NBU 2026» desplegado, no plegado;
//   · un código RENUMERADO avisa con qué práctica se llamaba antes — el 662277 era
//     «ácido mucónico» y hoy es «ácido micofenólico»: el número sobrevivió, la práctica no;
//   · un cruce marcado para revisar se ve aunque la sección esté plegada en las preferencias;
//   · la auditoría de autorizaciones existe y está SEPARADA de la de facturación;
//   · los seis filtros del grupo «NBU · Actualización 2026» filtran de verdad.
//
// Ver HANDOFF.md 4.13.

import { chromium } from 'playwright';
import { crearDB, altaUsuario, instalarSimulador } from '../simulador.mjs';
import { servirWeb, saltarOnboarding, esperarArranque, vigilarErrores, afirmar, correrCaso, nuevoContexto } from '../arranque.mjs';
import { readFileSync } from 'node:fs';

const PUERTO = 8655;

async function main() {
  const srv = await servirWeb(PUERTO);
  const base = `http://localhost:${PUERTO}/`;
  const browser = await chromium.launch();

  await correrCaso('nbu2026: la ficha muestra el estado 2026, el renumerado y las dos auditorías', async () => {
    const db = crearDB();
    altaUsuario(db, { nombre: 'Ana Activa', email: 'ana@visitar.test', password: 'Password123!', rol: 'usuario', estado: 'activo' });
    const ctx = await nuevoContexto(browser);
    await instalarSimulador(ctx, db);
    const page = await ctx.newPage();
    await saltarOnboarding(page);
    const { errores, csp } = vigilarErrores(page);
    await page.goto(base);
    await esperarArranque(page);
    await page.fill('#nbMail', 'ana@visitar.test');
    await page.fill('#nbPass', 'Password123!');
    await page.click('#nbGo');
    await page.waitForSelector('#acctChip:not([hidden])', { timeout: 5000 });
    await page.evaluate(() => { const p = document.getElementById('pista'); if (p) p.classList.remove('on'); });

    const abrir = async (hash) => {
      await page.evaluate((h) => { location.hash = h; }, hash);
      await page.waitForFunction(() => document.getElementById('drawer').classList.contains('on'), null, { timeout: 5000 });
      await page.waitForTimeout(250);
    };

    // 662277: el 2026 le cambió la práctica al número.
    await abrir('662277');
    const sec = page.locator('#drawer .sec', { has: page.locator('.e26') }).first();
    afirmar(await sec.count() > 0, 'la ficha tiene que traer la sección «Estado en el NBU 2026»');
    afirmar(await sec.evaluate(n => n.classList.contains('abierta')),
      'la sección del estado 2026 tiene que arrancar desplegada, no plegada');
    const e26 = (await page.locator('#drawer .e26').first().textContent()).replace(/\s+/g, ' ');
    afirmar(/VIGENTE 2026/i.test(e26), `esperaba el chip «Vigente 2026», vino: ${e26}`);
    afirmar(/60\s*U\.B\./.test(e26), `esperaba la U.B. 2026 (60), vino: ${e26}`);
    afirmar(/Código reasignado/i.test(e26) && /MUCÓNICO/i.test(e26),
      `tiene que avisar que el número era «ácido mucónico», vino: ${e26}`);
    const aut = await page.locator('#drawer .audit.aut li').count();
    afirmar(aut > 0, 'la ficha tiene que traer la auditoría de autorizaciones, aparte de la de facturación');
    const fac = await page.locator('#drawer .audit:not(.aut) li').count();
    afirmar(fac > 0, 'y la de facturación por su lado');

    // Un cruce marcado para revisar: se ve aunque el usuario haya plegado la sección antes.
    await page.evaluate(() => {
      const o = JSON.parse(localStorage.getItem('nbu-secs') || '{}');
      o['Estado en el NBU 2026'] = false;
      localStorage.setItem('nbu-secs', JSON.stringify(o));
    });
    await abrir('U64667170');
    const aviso = page.locator('#drawer .e26-aviso');
    afirmar(await aviso.count() > 0, 'el cruce a revisar tiene que estar en la ficha');
    afirmar(await aviso.first().isVisible(),
      'un aviso de cruce abre la sección aunque esté plegada en las preferencias');
    afirmar(/Revisar el cruce/i.test((await aviso.first().textContent())), 'y decir que hay que revisar el cruce');

    // Un cruce que el usuario ya aceptó: sin marca de alerta, pero la observación
    // escrita. Borrarla dejaría la ficha afirmando una equivalencia rara sin decir
    // nunca que se había dudado de ella.
    await abrir('U64662743');
    afirmar(await page.locator('#drawer .e26-aviso').count() === 0,
      'un cruce aceptado no puede seguir mostrando el aviso de revisar');
    const ok = page.locator('#drawer .e26-ok');
    afirmar(await ok.count() > 0, 'el cruce aceptado tiene que dejar constancia en la ficha');
    const okTxt = (await ok.first().textContent()).replace(/\s+/g, ' ');
    afirmar(/revisado y aceptado/i.test(okTxt), `esperaba la constancia, vino: ${okTxt}`);
    afirmar(/no comparten ningún término/i.test(okTxt),
      `la constancia tiene que seguir diciendo qué se había observado, vino: ${okTxt}`);

    afirmar(csp.length === 0, 'sin violaciones de CSP: ' + csp.join(' | '));
    afirmar(errores.length === 0, 'sin errores de JS: ' + errores.join(' | '));
    await ctx.close();
  });

  await correrCaso('nbu2026: los seis filtros de la actualización filtran de verdad', async () => {
    const db = crearDB();
    altaUsuario(db, { nombre: 'Ana Activa', email: 'ana@visitar.test', password: 'Password123!', rol: 'usuario', estado: 'activo' });
    const ctx = await nuevoContexto(browser);
    await instalarSimulador(ctx, db);
    const page = await ctx.newPage();
    await saltarOnboarding(page);
    const { errores } = vigilarErrores(page);
    await page.goto(base);
    await esperarArranque(page);
    await page.fill('#nbMail', 'ana@visitar.test');
    await page.fill('#nbPass', 'Password123!');
    await page.click('#nbGo');
    await page.waitForSelector('#acctChip:not([hidden])', { timeout: 5000 });
    /* La pista flotante tapa el selector de nomenclador y vuelve a aparecer sola a cada
       cambio de filtro, así que no alcanza con sacarle la clase una vez. */
    await page.addStyleTag({ content: '#pista{display:none !important}' });

    const esperados = ['ub2026', 'nuevo2026', 'renum2026', 'pp2026', 'novig2026', 'alerta2026'];
    for (const f of esperados) {
      afirmar(await page.locator(`#fFlags .opt[data-v="${f}"]`).count() === 1, `falta el filtro «${f}»`);
    }
    const contar = async (f) => {
      await page.click(`#fFlags .opt[data-v="${f}"]`);
      await page.waitForTimeout(400);
      const n = await page.evaluate(() => document.querySelectorAll('.row[data-code]').length);
      await page.click(`#fFlags .opt[data-v="${f}"]`);
      await page.waitForTimeout(250);
      return n;
    };
    for (const f of ['renum2026', 'nuevo2026']) {
      afirmar(await contar(f) > 0, `el filtro «${f}» no devolvió ninguna práctica en el NBU`);
    }
    /* La alerta de cruce que queda es del Único: el listado arranca en Laboratorio (NBU) y ahí
       el filtro daría cero con razón. Se cambia de nomenclador, que es lo que haría quien
       las va a revisar. */
    await page.click('.modebtn[data-mode="UNICO"]');
    await page.waitForTimeout(500);
    afirmar(await contar('alerta2026') > 0, 'el filtro «⚑ Cruce a revisar» no devolvió ninguna práctica del Único');

    afirmar(errores.length === 0, 'sin errores de JS: ' + errores.join(' | '));
    await ctx.close();
  });

  await correrCaso('nbu2026: la base trae la edición 2026 entera y coherente', async () => {
    const raiz = new URL('../../../', import.meta.url);
    const db = JSON.parse(readFileSync(new URL('data/nbu_db.json', raiz), 'utf8'));
    const ov = JSON.parse(readFileSync(new URL('data/nbu_2026_overlay.json', raiz), 'utf8'));
    const C = db.codigos;
    afirmar(db.meta.nbu2026, 'meta.nbu2026 tiene que estar: es lo que enciende el bloque de filtros');

    // Todas las prácticas del PDF están, con su U.B. y su estado.
    const faltan = Object.keys(ov.nbu).filter(c => !C[c] || C[c].nomenclador !== 'NBU');
    afirmar(faltan.length === 0, `${faltan.length} prácticas del PDF 2026 no están en la base: ${faltan.slice(0, 5)}`);
    const malUB = Object.entries(ov.nbu).filter(([c, d]) =>
      d.estado === 'vigente' && C[c].valor.ub_vigente !== d.ub_2026);
    afirmar(malUB.length === 0, `${malUB.length} códigos no tomaron la U.B. 2026: ${malUB.slice(0, 5).map(m => m[0])}`);

    // «0,0» no es «sin valor»: es «ya está incluida en otro código».
    const ceros = Object.entries(ov.nbu).filter(([, d]) => d.estado === 'sin_ub_propia');
    afirmar(ceros.length > 0, 'el 2026 tiene prácticas con 0,0 y la base las tiene que distinguir');
    afirmar(ceros.every(([c]) => C[c].nbu2026.estado === 'sin_ub_propia'),
      'un «0,0» no se puede guardar como «por presupuesto»: son dos cosas distintas');

    // Las que salieron de la edición se conservan rotuladas, no se borran.
    const fuera = Object.keys(ov.no_vigentes_2026);
    afirmar(fuera.every(c => C[c] && C[c].nbu2026.estado === 'no_vigente_2026'),
      'los códigos fuera de la edición 2026 se conservan rotulados, no se borran');

    // El Único apunta a su equivalente 2026 y la vuelta dice lo mismo que la ida.
    const lab = Object.entries(C).filter(([, r]) => r.unico_tipo === 'lab');
    const descuadre = lab.filter(([k, r]) => {
      const d = ov.unico[r.code];
      return d && d.nbu2026 && (r.equivalencia || {}).code !== d.nbu2026;
    });
    afirmar(descuadre.length === 0, `${descuadre.length} códigos del Único no quedaron apuntando a su equivalente 2026`);
    const vuelta = lab.filter(([k, r]) => {
      const nb = (r.equivalencia || {}).key;
      if (!nb || !C[nb]) return false;
      return !(C[nb].equivalencia_unico || []).some(x => x.unico_key === k);
    });
    afirmar(vuelta.length === 0, `${vuelta.length} equivalencias del Único no tienen su referencia inversa en el NBU`);

    // Las dos auditorías, en todo lo que tiene estado 2026.
    const con26 = Object.values(C).filter(r => r.nbu2026);
    afirmar(con26.every(r => (r.auditoria || []).length), 'todo lo que tiene estado 2026 lleva auditoría de facturación');
    afirmar(con26.every(r => (r.auditoria_autorizacion || []).length), 'y auditoría de autorizaciones');
  });

  await browser.close();
  srv.close();
}

await main();
