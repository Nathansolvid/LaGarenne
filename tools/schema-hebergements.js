#!/usr/bin/env node
/*
 * Données structurées (Schema.org) des hébergements, générées depuis
 * sites/gites/data/hebergements.json et tarifs.json, puis écrites dans le
 * <head> de sites/gites/hebergements.html entre deux marqueurs.
 *
 * Invisible pour les visiteurs. Les valeurs viennent des mêmes fichiers que
 * ceux qu'affiche la page, donc elles ne peuvent pas la contredire.
 *
 * À relancer après toute modification de data/hebergements.json ou tarifs.json :
 *   node tools/schema-hebergements.js
 */
const fs = require('fs');
const path = require('path');

const SITE = 'https://www.domainedegarenne.com';
const dir = path.join(__dirname, '..', 'sites', 'gites');
const page = path.join(dir, 'hebergements.html');
const START = '<!-- schema-hebergements:start — généré par tools/schema-hebergements.js, ne pas modifier à la main -->';
const END = '<!-- schema-hebergements:end -->';

const { hebergements } = JSON.parse(fs.readFileSync(path.join(dir, 'data', 'hebergements.json'), 'utf8'));
const { tarifs } = JSON.parse(fs.readFileSync(path.join(dir, 'data', 'tarifs.json'), 'utf8'));
const tarifById = Object.fromEntries(tarifs.map(t => [t.hebergement_id, t]));

// Même format que l'affichage du site (js/main.js → fmt).
const fmt = n => new Intl.NumberFormat('fr-FR', { style: 'currency', currency: 'EUR', minimumFractionDigits: 0 }).format(n);

const address = {
  '@type': 'PostalAddress',
  streetAddress: 'Chemin des Sablons',
  addressLocality: 'Saint-Germer-de-Fly',
  postalCode: '60850',
  addressRegion: 'Oise',
  addressCountry: 'FR',
};

const items = hebergements.map((h, i) => {
  const t = tarifById[h.id] || {};
  const item = {
    '@type': 'LodgingBusiness',
    name: h.nom,
    description: h.description,
    url: `${SITE}/hebergements.html`,
    address,
    containedInPlace: { '@type': 'LodgingBusiness', name: 'Gîtes du Domaine de Garenne', url: `${SITE}/` },
    occupancy: { '@type': 'QuantitativeValue', maxValue: h.capacite },
  };
  if (h.images && h.images.length) item.image = h.images.map(src => `${SITE}/${src.replace(/^\//, '')}`);
  if (h.chambres) item.numberOfRooms = h.chambres;
  if (h.surface) item.floorSize = { '@type': 'QuantitativeValue', value: h.surface, unitCode: 'MTK' };
  if (t.nuit) item.priceRange = `${fmt(t.nuit.prix)} / nuit`;
  else if (t.weekend) item.priceRange = `À partir de ${fmt(t.weekend.prix)} / week-end`;
  if (h.equipements && h.equipements.length) {
    item.amenityFeature = h.equipements.map(name => ({ '@type': 'LocationFeatureSpecification', name, value: true }));
  }
  if (h.type === 'gite') item.petsAllowed = Boolean(h.animaux);
  return { '@type': 'ListItem', position: i + 1, item };
});

const schema = {
  '@context': 'https://schema.org',
  '@type': 'ItemList',
  name: 'Hébergements du Domaine de Garenne',
  numberOfItems: items.length,
  itemListElement: items,
};

const json = JSON.stringify(schema, null, 2).replace(/<\//g, '<\\/').split('\n').map(l => '  ' + l).join('\n');
const block = `${START}\n  <script type="application/ld+json">\n${json}\n  </script>\n  ${END}`;

let html = fs.readFileSync(page, 'utf8');
const s = html.indexOf(START);
if (s !== -1) {
  const e = html.indexOf(END, s);
  html = html.slice(0, s) + block + html.slice(e + END.length);
} else {
  if (!html.includes('</head>')) throw new Error('</head> introuvable');
  html = html.replace('</head>', `  ${block}\n</head>`);
}
fs.writeFileSync(page, html);
console.log(`✓ ${items.length} hébergements → hebergements.html`);
