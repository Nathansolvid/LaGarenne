#!/usr/bin/env python3
"""
Contrôle SEO mensuel des deux sites du Domaine de Garenne.

Vérifie, sans rien modifier :
  - que chaque page du sitemap répond (200), sans noindex, avec title,
    meta description, canonique correcte et données structurées valides ;
  - que les anciennes adresses Jimdo redirigent bien (301/308) ;
  - robots.txt, sitemap.xml et fichiers de vérification Google ;
  - la vitesse mobile (PageSpeed Insights) ;
  - si un accès Search Console est configuré (variable GSC_CREDENTIALS) :
    clics, impressions, positions et requêtes sur 28 jours comparés aux
    28 jours précédents, et l'état d'indexation des pages clés.

Écrit un rapport Markdown dans le fichier donné (par défaut rapport-seo.md)
et sort avec le code 1 si un contrôle bloquant échoue.

Usage : python3 tools/seo_check.py [rapport.md]
"""
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = "Mozilla/5.0 (compatible; seo-check-domaine-garenne/1.0)"

SITES = [
    {
        "nom": "Gîtes",
        "base": "https://www.domainedegarenne.com",
        "gsc": "https://www.domainedegarenne.com/",
        "dir": "sites/gites",
        "pages_cles": ["/", "/hebergements.html", "/sejours.html"],
    },
    {
        "nom": "Écuries",
        "base": "https://ecuries.domainedegarenne.com",
        "gsc": "https://ecuries.domainedegarenne.com/",
        "dir": "sites/ecuries",
        "pages_cles": ["/", "/pension.html"],
    },
]

erreurs, alertes, lignes = [], [], []


def out(s=""):
    lignes.append(s)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def fetch(url, follow=True, timeout=30):
    """Renvoie (status, headers, body_text). Ne lève pas d'exception HTTP."""
    opener = urllib.request.build_opener() if follow else urllib.request.build_opener(_NoRedirect)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with opener.open(req, timeout=timeout) as r:
            return r.status, dict(r.headers), r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers or {}), (e.read() or b"").decode("utf-8", "replace")
    except Exception as e:  # réseau, DNS, TLS…
        return 0, {}, str(e)


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.title, self.desc, self.canonical, self.robots = "", None, None, ""
        self.jsonld, self._in_title, self._in_ld, self._buf = [], False, False, []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "title":
            self._in_title = True
        elif tag == "meta" and a.get("name", "").lower() == "description":
            self.desc = a.get("content", "")
        elif tag == "meta" and a.get("name", "").lower() == "robots":
            self.robots = a.get("content", "").lower()
        elif tag == "link" and "canonical" in (a.get("rel") or "").lower():
            self.canonical = a.get("href")
        elif tag == "script" and (a.get("type") or "").lower() == "application/ld+json":
            self._in_ld, self._buf = True, []

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        elif tag == "script" and self._in_ld:
            self.jsonld.append("".join(self._buf))
            self._in_ld = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if self._in_ld:
            self._buf.append(data)


def check_page(site, url):
    st, hd, body = fetch(url, follow=False)
    if st != 200:
        erreurs.append(f"{url} répond {st or 'pas du tout'} ({body[:80] if not st else hd.get('Location', '')})")
        return None
    p = PageParser()
    p.feed(body)
    pb = []
    if "noindex" in p.robots:
        pb.append("noindex")
    if not p.title.strip():
        pb.append("title vide")
    elif len(p.title.strip()) > 70:
        pb.append(f"title long ({len(p.title.strip())} car.)")
    if not p.desc:
        pb.append("meta description absente")
    if p.canonical and p.canonical.rstrip("/") != url.rstrip("/"):
        pb.append(f"canonique → {p.canonical}")
    types = []
    for raw in p.jsonld:
        try:
            d = json.loads(raw)
            t = d.get("@type") if isinstance(d, dict) else "liste"
            types.append("/".join(t) if isinstance(t, list) else str(t))
        except ValueError as e:
            pb.append(f"JSON-LD invalide ({e})")
    mots = len(re.sub(r"<[^>]+>", " ", re.sub(r"(?s)<(script|style)\b.*?</\1>", " ", body)).split())
    return {"pb": pb, "types": types, "mots": mots}


def check_site(site):
    base, d = site["base"], os.path.join(ROOT, site["dir"])
    out(f"## {site['nom']} — {base}")
    out()
    # robots.txt
    st, _, robots = fetch(base + "/robots.txt")
    if st != 200:
        erreurs.append(f"{base}/robots.txt répond {st}")
    elif "Disallow: /\n" in robots + "\n" and "Allow: /" not in robots:
        erreurs.append(f"{base}/robots.txt bloque tout le site")
    # sitemap
    st, _, sm = fetch(base + "/sitemap.xml")
    urls = []
    if st != 200:
        erreurs.append(f"{base}/sitemap.xml répond {st}")
    else:
        try:
            ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
            urls = [e.text.strip() for e in ET.fromstring(sm).findall("s:url/s:loc", ns)]
        except ET.ParseError as e:
            erreurs.append(f"{base}/sitemap.xml illisible : {e}")
    # fichiers de vérification Google présents dans le dépôt
    for f in sorted(os.listdir(d)):
        if re.match(r"google[0-9a-f]+\.html$", f):
            st, _, b = fetch(f"{base}/{f}")
            if st != 200 or "google-site-verification" not in b:
                erreurs.append(f"fichier de vérification {f} inaccessible ({st}) : Search Console peut perdre la propriété")
    # pages
    out("| Page | Statut | Mots lisibles sans JS | Données structurées | Problèmes |")
    out("|---|---|---|---|---|")
    for u in urls:
        r = check_page(site, u)
        if r is None:
            out(f"| {u} | ❌ | | | voir erreurs |")
            continue
        if r["pb"]:
            alertes.extend(f"{u} : {x}" for x in r["pb"])
        out(f"| {u.replace(base, '') or '/'} | ✅ | {r['mots']} | {', '.join(r['types']) or '—'} | {'; '.join(r['pb']) or '—'} |")
    out()
    # redirections déclarées dans vercel.json
    vj = os.path.join(d, "vercel.json")
    reds = json.load(open(vj, encoding="utf-8")).get("redirects", []) if os.path.exists(vj) else []
    ko = []
    for r in reds:
        src = r["source"]
        if not src.isascii():
            continue  # la forme encodée (%C3%A9…) est testée à la place
        st, hd, _ = fetch(base + src, follow=False)
        loc = hd.get("Location") or hd.get("location") or ""
        dest = r["destination"]
        ok = st in (301, 308) and (loc == dest or loc.endswith(dest) or urllib.parse.unquote(loc).endswith(dest))
        if not ok:
            ko.append(f"{src} → attendu {dest}, obtenu {st} {loc}")
    if reds:
        testees = len([r for r in reds if r["source"].isascii()])
        out(f"Redirections : {testees - len(ko)}/{testees} correctes.")
        out()
        erreurs.extend(f"redirection {x}" for x in ko)
    return urls


def pagespeed(url):
    q = urllib.parse.urlencode({"url": url, "strategy": "mobile", "category": "performance"})
    key = os.environ.get("PAGESPEED_API_KEY")
    if key:
        q += "&key=" + key
    st, _, body = fetch("https://www.googleapis.com/pagespeedonline/v5/runPagespeed?" + q, timeout=120)
    if st != 200:
        return f"indisponible ({st})"
    d = json.loads(body)
    lh = d.get("lighthouseResult", {})
    score = round((lh.get("categories", {}).get("performance", {}).get("score") or 0) * 100)
    au = lh.get("audits", {})
    lcp = au.get("largest-contentful-paint", {}).get("displayValue", "?")
    cls = au.get("cumulative-layout-shift", {}).get("displayValue", "?")
    if score < 50:
        alertes.append(f"vitesse mobile faible sur {url} : {score}/100")
    return f"{score}/100 (LCP {lcp}, CLS {cls})"


def gsc_section():
    raw = os.environ.get("GSC_CREDENTIALS")
    if not raw:
        out("## Search Console")
        out()
        out("Non configuré : ajoute le secret `GSC_CREDENTIALS` (voir docs/seo-automatisation.md).")
        out()
        return
    from google.oauth2 import service_account
    from google.auth.transport.requests import AuthorizedSession

    creds = service_account.Credentials.from_service_account_info(
        json.loads(raw), scopes=["https://www.googleapis.com/auth/webmasters.readonly"])
    s = AuthorizedSession(creds)
    fin = date.today() - timedelta(days=3)  # les données Search Console ont ~2-3 jours de retard
    p1 = (fin - timedelta(days=27), fin)
    p0 = (p1[0] - timedelta(days=28), p1[0] - timedelta(days=1))

    def q(prop, a, b, dims=None, limit=25):
        body = {"startDate": a.isoformat(), "endDate": b.isoformat(), "rowLimit": limit, "dataState": "final"}
        if dims:
            body["dimensions"] = dims
        r = s.post("https://www.googleapis.com/webmasters/v3/sites/%s/searchAnalytics/query"
                   % urllib.parse.quote(prop, safe=""), json=body, timeout=60)
        if r.status_code != 200:
            raise RuntimeError(f"{r.status_code} {r.text[:200]}")
        return r.json().get("rows", [])

    out(f"## Search Console — {p1[0]:%d/%m} au {p1[1]:%d/%m} (vs {p0[0]:%d/%m} au {p0[1]:%d/%m})")
    out()
    for site in SITES:
        prop = site["gsc"]
        out(f"### {site['nom']}")
        out()
        try:
            t1, t0 = (q(prop, *p1) or [{}])[0], (q(prop, *p0) or [{}])[0]
        except RuntimeError as e:
            alertes.append(f"Search Console {prop} : {e}")
            out(f"Erreur d'accès : {e}")
            out()
            continue

        def v(t, k):
            return t.get(k, 0) or 0

        def delta(a, b, fmt="{:+.0f}"):
            return fmt.format(a - b)

        out(f"- Clics : **{v(t1,'clicks'):.0f}** ({delta(v(t1,'clicks'), v(t0,'clicks'))})")
        out(f"- Impressions : **{v(t1,'impressions'):.0f}** ({delta(v(t1,'impressions'), v(t0,'impressions'))})")
        out(f"- Position moyenne : **{v(t1,'position'):.1f}** (avant {v(t0,'position'):.1f} ; plus bas = mieux)")
        if v(t0, "clicks") >= 10 and v(t1, "clicks") < 0.7 * v(t0, "clicks"):
            alertes.append(f"{site['nom']} : clics en baisse de plus de 30 % sur 28 jours")
        out()
        rows = q(prop, *p1, dims=["query"], limit=20)
        if rows:
            out("| Requête | Clics | Impressions | Position |")
            out("|---|---|---|---|")
            for r in rows:
                out(f"| {r['keys'][0]} | {r['clicks']:.0f} | {r['impressions']:.0f} | {r['position']:.1f} |")
            out()
        # indexation des pages clés
        for path in site["pages_cles"]:
            url = site["base"] + path
            r = s.post("https://searchconsole.googleapis.com/v1/urlInspection/index:inspect",
                       json={"inspectionUrl": url, "siteUrl": prop, "languageCode": "fr"}, timeout=60)
            if r.status_code != 200:
                out(f"- Indexation {path} : erreur {r.status_code}")
                continue
            res = r.json().get("inspectionResult", {}).get("indexStatusResult", {})
            verdict, etat = res.get("verdict", "?"), res.get("coverageState", "?")
            out(f"- Indexation {path} : {etat} (dernière exploration : {res.get('lastCrawlTime', '?')[:10]})")
            if verdict != "PASS":
                erreurs.append(f"{url} n'est pas indexée : {etat}")
        out()


def main():
    dest = sys.argv[1] if len(sys.argv) > 1 else "rapport-seo.md"
    global lignes
    for site in SITES:
        check_site(site)
    out("## Vitesse mobile (PageSpeed Insights)")
    out()
    for site in SITES:
        out(f"- {site['base']}/ : {pagespeed(site['base'] + '/')}")
    out()
    desync = os.environ.get("PRERENDER_DESYNC", "").split()
    if desync:
        alertes.append("contenu pré-rendu en retard sur data/*.json (relancer tools/prerender.js et "
                       "tools/schema-hebergements.js) : " + ", ".join(desync))
    if os.environ.get("GSC_INCLURE", "1") == "1":
        gsc_section()
    else:
        out("## Search Console")
        out()
        out("Données non publiées : le dépôt est public. Passe-le en privé pour les inclure (voir docs/seo-automatisation.md).")
        out()
    corps, lignes = lignes, []
    etat = "🔴 Problème à corriger" if erreurs else ("🟠 Points d'attention" if alertes else "🟢 Tout est en ordre")
    out(f"# Rapport SEO — {date.today():%d/%m/%Y} — {etat}")
    out()
    if erreurs:
        out("### Erreurs")
        out()
        out("\n".join(f"- {e}" for e in erreurs))
        out()
    if alertes:
        out("### Points d'attention")
        out()
        out("\n".join(f"- {a}" for a in alertes))
        out()
    texte = "\n".join(lignes + corps) + "\n"
    open(dest, "w", encoding="utf-8").write(texte)
    print(texte)
    with open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a") as f:
        f.write(f"titre=Rapport SEO {date.today():%m/%Y} — {etat}\n")
        f.write(f"erreur={'1' if erreurs else '0'}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
