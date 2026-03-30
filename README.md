# LiveLeads ⚡

Outil SaaS de prospection Instagram pour le live commerce.

## Démarrage rapide

```bash
cp .env.example .env
# Remplis les clés dans .env
pip3 install -r requirements.txt
python3 app.py
# → http://localhost:5151
```

## Variables d'environnement

| Variable | Description | Obligatoire |
|---|---|---|
| `ANTHROPIC_KEY` | Clé Claude API (génération messages) | Non* |
| `APIFY_TOKEN` | Token Apify (scraping Instagram) | Non* |
| `DB_PATH` | Chemin SQLite (défaut: `liveleads.db`) | Non |

*Sans ces clés : mode démo + génération désactivée

## Endpoints API

| Méthode | Route | Description |
|---|---|---|
| POST | `/api/scrape` | Scrape Instagram via Apify ou mode démo |
| GET | `/api/brands` | Liste marques (filtres: status, niche, search) |
| PATCH | `/api/brands/:id` | Mise à jour email / statut / notes |
| POST | `/api/brands/:id/generate` | Génère message via Claude (FR/EN/HE) |
| POST | `/api/brands/:id/enrich` | Cherche email sur le site de la marque |
| GET | `/api/export` | Export CSV |
| GET | `/api/stats` | Stats dashboard ROI |
| GET | `/api/logs` | Historique actions |
| GET | `/api/followups` | Marques à relancer (+3j sans réponse) |

## Déploiement Render

Le fichier `render.yaml` est inclus avec un disk persistant sur `/data` pour la base SQLite.

```bash
# Gunicorn (production)
gunicorn app:app --bind 0.0.0.0:8000 --workers 2
```
