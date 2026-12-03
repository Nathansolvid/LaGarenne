#!/usr/bin/env node
/*
 * Pré-rendu SEO des blocs générés en JavaScript.
 *
 * Certaines pages remplissent leurs cartes au chargement à partir de data/*.json
 * (hébergements, séjours, formules de pension). Les moteurs qui n'exécutent pas
 * le JavaScript (Bing, moteurs IA…) ne voient alors que des blocs vides.
 *
 * Ce script ouvre chaque page dans un navigateur, enregistre le HTML exact que
 * le JavaScript du site injecte dans le bloc, et l'écrit dans le fichier .html
 * entre deux marqueurs. Au chargement, le JavaScript remplace ce bloc par le
 * même HTML : la page affichée est strictement identique.
 *
 * À relancer après toute modification d'un fichier data/*.json :
 *   node tools/prerender.js sites/gites
 *   node tools/prerender.js sites/ecuries
 *
 * Prérequis : Node.js et Playwright (npm i -g playwright && npx playwright install chromium).
 */
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');

// Blocs à pré-rendre : fichier → id du conteneur rempli par le JavaScript.
const TARGETS = {
  gites: [
    { file: 'hebergements.html', id: 'hebergements-grid' },
    { file: 'sejours.html', id: 'sejours-grid' },
  ],
  ecuries: [
    { file: 'pension.html', id: 'formules-grid' },
  ],
};

const START = '<!-- prerender:start — généré par tools/prerender.js depuis data/*.json, ne pas modifier à la main -->';
const END = '<!-- prerender:end -->';

const siteDir = path.resolve(process.argv[2] || '');
const targets = TARGETS[path.basename(siteDir)];
if (!targets) {
  console.error('Usage : node tools/prerender.js sites/gites|sites/ecuries');
  process.exit(1);
}

// Capture le premier HTML affecté au conteneur par le JavaScript du site.
function captureScript(id) {
  return `(() => {
    const desc = Object.getOwnPropertyDescriptor(Element.prototype, 'innerHTML');
    Object.defineProperty(Element.prototype, 'innerHTML', {
      configurable: true,
      get() { return desc.get.call(this); },
      set(v) {
        if (this.id === ${JSON.stringify(id)} && window.__prerender === undefined) window.__prerender = v;
        return desc.set.call(this, v);
      },
    });
  })();`;
}

function inject(html, id, rendered) {
  const block = `${START}${rendered}${END}`;
  const openTag = new RegExp(`<div id="${id}"[^>]*>`).exec(html);
  if (!openTag) throw new Error(`conteneur #${id} introuvable`);
  const afterOpen = openTag.index + openTag[0].length;
  // Déjà pré-rendu : on remplace uniquement ce qui est entre les marqueurs.
  const s = html.indexOf(START, afterOpen);
  if (s !== -1 && /^\s*$/.test(html.slice(afterOpen, s))) {
    const e = html.indexOf(END, s);
    if (e === -1) throw new Error(`#${id} : marqueur de fin manquant`);
    return html.slice(0, s) + block + html.slice(e + END.length);
  }
  const open = new RegExp(`(<div id="${id}"[^>]*>)([\\s\\S]*?)(\\n[ \\t]*</div>)`);
  const m = html.match(open);
  // Premier passage : le conteneur ne doit contenir que des commentaires et des
  // « loading-placeholder » ; sinon on refuse plutôt que d'écraser du contenu.
  const onlyPlaceholders = /^(\s|<!--[\s\S]*?-->|<div class="loading-placeholder"[^>]*><\/div>)*$/;
  if (!onlyPlaceholders.test(m[2])) throw new Error(`#${id} contient du contenu inattendu, rien n'est modifié`);
  const indent = (m[3].match(/\n([ \t]*)/) || [, ''])[1] + '  ';
  return html.replace(open, (_, a, __, c) => `${a}\n${indent}${block}${c}`);
}

function escapeRe(s) { return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }

(async () => {
  const port = 8400 + Math.floor(Math.random() * 500);
  const srv = spawn('python3', ['-m', 'http.server', String(port), '--bind', '127.0.0.1'], { cwd: siteDir, stdio: 'ignore' });
  await new Promise(r => setTimeout(r, 1200));
  const browser = await chromium.launch();
  let failed = false;
  try {
    for (const { file, id } of targets) {
      const page = await browser.newPage();
      await page.addInitScript(captureScript(id));
      await page.goto(`http://127.0.0.1:${port}/${file}`, { waitUntil: 'networkidle' });
      const rendered = await page.evaluate(() => window.__prerender);
      await page.close();
      if (!rendered || /Impossible de charger|Erreur de chargement/.test(rendered)) {
        console.error(`✗ ${file} #${id} : le JavaScript n'a pas produit de contenu`);
        failed = true;
        continue;
      }
      const fp = path.join(siteDir, file);
      const before = fs.readFileSync(fp, 'utf8');
      const after = inject(before, id, rendered);
      if (after !== before) fs.writeFileSync(fp, after);
      console.log(`${after === before ? '=' : '✓'} ${file} #${id}`);
    }
  } finally {
    await browser.close();
    srv.kill();
  }
  process.exit(failed ? 1 : 0);
})();
