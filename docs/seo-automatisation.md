# Suivi SEO automatique — Domaine de Garenne

## Ce qui tourne tout seul

Le 1er de chaque mois, GitHub lance le workflow **Rapport SEO mensuel**
(`.github/workflows/seo-mensuel.yml`). Il ne modifie jamais le site. Il :

- vérifie que chaque page des deux sitemaps répond, sans `noindex`, avec
  title, description, canonique et données structurées valides ;
- vérifie les redirections des anciennes adresses Jimdo ;
- vérifie que les fichiers de vérification Google sont toujours en ligne
  (sans eux, Search Console perd l'accès) ;
- vérifie que le contenu pré-rendu correspond toujours à `data/*.json` ;
- mesure la vitesse mobile (PageSpeed Insights) ;
- si l'accès est configuré : récupère dans Search Console clics, impressions,
  positions, principales requêtes (28 jours comparés aux 28 précédents) et
  l'état d'indexation des pages clés.

Le résultat est publié en **ticket** (onglet *Issues* du dépôt, étiquette
`rapport-seo`), et GitHub t'envoie un e-mail. Le titre commence par 🟢, 🟠
ou 🔴. Le 2 du mois, une session Claude lit ce rapport, l'analyse et
commente le ticket avec ses recommandations ; elle ne met rien en ligne sans
ton accord.

Lancer un rapport à la main : onglet **Actions** → **Rapport SEO mensuel** →
**Run workflow**.

## À faire une seule fois : brancher Search Console (≈ 15 min, gratuit)

L'API Search Console est gratuite et ne demande pas de carte bancaire.

### 1. Rendre le dépôt privé

Les rapports sur un dépôt public sont visibles par tous. Le workflow refuse donc
d'y publier tes chiffres Search Console tant que le dépôt est public.

GitHub → dépôt **LaGarenne** → **Settings** → tout en bas, *Danger Zone* →
**Change visibility** → **Make private**. Vercel continue de fonctionner.

### 2. Créer la clé d'accès Google

1. Ouvre <https://console.cloud.google.com/> avec le compte Google qui
   possède les propriétés Search Console.
2. En haut, sélecteur de projet → **Nouveau projet** → nom
   `domaine-garenne-seo` → **Créer**, puis sélectionne-le.
3. Menu ☰ → **API et services** → **Bibliothèque** → cherche
   **Google Search Console API** → **Activer**.
4. Menu ☰ → **IAM et administration** → **Comptes de service** →
   **Créer un compte de service** → nom `rapport-seo` → **Créer et continuer**
   → aucun rôle → **OK**.
5. Clique sur le compte créé → onglet **Clés** → **Ajouter une clé** →
   **Créer une clé** → **JSON** → un fichier `.json` se télécharge.
   C'est un secret : ne l'envoie à personne, ne le mets pas dans le dépôt.
6. Note l'adresse e-mail du compte de service
   (`rapport-seo@domaine-garenne-seo.iam.gserviceaccount.com`).

> Si la création de clé est refusée (« La création de clés de compte de service
> est désactivée »), c'est une règle de ton organisation Google : il faut
> l'autoriser dans IAM → Règles d'administration, ou utiliser un compte Google
> personnel.

7. Toujours dans **API et services** : **Bibliothèque** → cherche
   **PageSpeed Insights API** → **Activer**. Puis **Identifiants** →
   **Créer des identifiants** → **Clé API**. Copie la clé, puis
   **Modifier la clé** → *Restrictions relatives aux API* → coche seulement
   **PageSpeed Insights API** → **Enregistrer**. Sans cette clé (gratuite),
   la mesure de vitesse est refusée depuis GitHub.

### 3. Donner l'accès en lecture dans Search Console

Pour **chacune** des deux propriétés (`https://www.domainedegarenne.com/` et
`https://ecuries.domainedegarenne.com/`) :

Search Console → **Paramètres** → **Utilisateurs et autorisations** →
**Ajouter un utilisateur** → colle l'e-mail du compte de service →
autorisation **Restreinte** → **Ajouter**.

### 4. Donner la clé à GitHub

GitHub → dépôt **LaGarenne** → **Settings** → **Secrets and variables** →
**Actions** → **New repository secret** :

- Name : `GSC_CREDENTIALS`
- Secret : ouvre le fichier `.json` téléchargé avec un éditeur de texte,
  copie **tout** son contenu et colle-le.

Puis un second secret :

- Name : `PAGESPEED_API_KEY`
- Secret : la clé API de l'étape 2.7

Ensuite, supprime le fichier `.json` de ton ordinateur.

### 5. Tester

Onglet **Actions** → **Rapport SEO mensuel** → **Run workflow**. Deux minutes
plus tard, un ticket apparaît avec la section Search Console remplie.

## Après une modification de `data/*.json`

Si tu changes un prix ou une description dans `sites/*/data/*.json`, relance :

```bash
node tools/prerender.js sites/gites
node tools/prerender.js sites/ecuries
node tools/schema-hebergements.js
```

Sinon les moteurs qui ne lisent pas le JavaScript gardent l'ancienne version
(le rapport mensuel le signale en 🟠).
