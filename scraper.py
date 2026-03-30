import os
import requests
import time

APIFY_TOKEN = os.getenv("APIFY_TOKEN", "")

DEMO_BRANDS = [
    {
        "username": "beautybylucie",
        "full_name": "Lucie Beauty Studio",
        "bio": "✨ Makeup artist & beauty coach | Lives every Tuesday & Thursday | DM for collabs 💄",
        "followers": 48200,
        "following": 812,
        "posts": 347,
        "profile_url": "https://instagram.com/beautybylucie",
        "website": "https://beautybylucie.fr",
        "niche": "beauté",
    },
    {
        "username": "coiffure_moderne_paris",
        "full_name": "Coiffure Moderne Paris",
        "bio": "💇 Salon premium Paris 8e | Produits capillaires en live 🔴 | Lien ⬇️",
        "followers": 31500,
        "following": 405,
        "posts": 215,
        "profile_url": "https://instagram.com/coiffure_moderne_paris",
        "website": "https://coiffuremoderneparis.com",
        "niche": "coiffure",
    },
    {
        "username": "mode_ethique_lyon",
        "full_name": "Mode Éthique Lyon",
        "bio": "🌿 Mode durable & éco-responsable | Lives ventes flash | Livraison 48h 🚀",
        "followers": 22800,
        "following": 1203,
        "posts": 480,
        "profile_url": "https://instagram.com/mode_ethique_lyon",
        "website": "https://modeetiquelyon.fr",
        "niche": "mode",
    },
    {
        "username": "bijoux_doriane",
        "full_name": "Doriane Bijoux",
        "bio": "💍 Créatrice bijoux artisanaux | Live atelier le vendredi | 100% fait main",
        "followers": 15600,
        "following": 234,
        "posts": 129,
        "profile_url": "https://instagram.com/bijoux_doriane",
        "website": "https://bijoux-doriane.com",
        "niche": "bijoux",
    },
    {
        "username": "sport_gear_pro",
        "full_name": "Sport Gear Pro",
        "bio": "🏋️ Équipement fitness premium | Lives démo produits | -20% sur notre site",
        "followers": 67300,
        "following": 892,
        "posts": 604,
        "profile_url": "https://instagram.com/sport_gear_pro",
        "website": "https://sportgearpro.fr",
        "niche": "sport",
    },
    {
        "username": "maison_deco_tendance",
        "full_name": "Maison Déco Tendance",
        "bio": "🏠 Déco intérieure tendance | Ventes en live chaque semaine | 50K+ clients",
        "followers": 89100,
        "following": 1456,
        "posts": 832,
        "profile_url": "https://instagram.com/maison_deco_tendance",
        "website": "https://maisondecotendance.com",
        "niche": "décoration",
    },
    {
        "username": "food_artisan_bordeaux",
        "full_name": "Artisan Food Bordeaux",
        "bio": "🍷 Produits du terroir | Coffrets dégustation en live | Livraison France & export",
        "followers": 29400,
        "following": 678,
        "posts": 291,
        "profile_url": "https://instagram.com/food_artisan_bordeaux",
        "website": "https://foodartisanbordeaux.fr",
        "niche": "alimentaire",
    },
    {
        "username": "tech_gadgets_store",
        "full_name": "Tech Gadgets Store",
        "bio": "📱 Gadgets tech & accessoires | Unboxing en live | Meilleurs prix garantis 🔥",
        "followers": 112000,
        "following": 2100,
        "posts": 1024,
        "profile_url": "https://instagram.com/tech_gadgets_store",
        "website": "https://techgadgetsstore.com",
        "niche": "tech",
    },
]


def scrape_instagram(niche: str, language: str = "FR", max_results: int = 10) -> list[dict]:
    if not APIFY_TOKEN:
        filtered = [b for b in DEMO_BRANDS if niche.lower() in b["niche"].lower()] if niche else DEMO_BRANDS
        results = filtered[:max_results] if max_results else filtered
        for b in results:
            b["language"] = language
            b["found_via"] = "demo"
        return results

    actor_id = "apify~instagram-scraper"
    run_url = f"https://api.apify.com/v2/acts/{actor_id}/runs?token={APIFY_TOKEN}"

    hashtags = [f"#{niche}live", f"#{niche}france", f"#{niche}shop"]
    payload = {
        "directUrls": [],
        "resultsType": "details",
        "resultsLimit": max_results,
        "searchType": "hashtag",
        "searchLimit": max_results,
        "hashtags": hashtags,
        "maxRequestRetries": 3,
    }

    resp = requests.post(run_url, json=payload, timeout=30)
    resp.raise_for_status()
    run_id = resp.json()["data"]["id"]

    for _ in range(30):
        time.sleep(5)
        status_resp = requests.get(
            f"https://api.apify.com/v2/actor-runs/{run_id}?token={APIFY_TOKEN}",
            timeout=15
        )
        status = status_resp.json()["data"]["status"]
        if status == "SUCCEEDED":
            break
        if status in ("FAILED", "ABORTED", "TIMED-OUT"):
            raise RuntimeError(f"Apify run {status}")

    dataset_id = status_resp.json()["data"]["defaultDatasetId"]
    items_resp = requests.get(
        f"https://api.apify.com/v2/datasets/{dataset_id}/items?token={APIFY_TOKEN}&format=json",
        timeout=30
    )
    items = items_resp.json()

    brands = []
    for item in items[:max_results]:
        brands.append({
            "username": item.get("username", ""),
            "full_name": item.get("fullName", ""),
            "bio": item.get("biography", ""),
            "followers": item.get("followersCount", 0),
            "following": item.get("followsCount", 0),
            "posts": item.get("postsCount", 0),
            "profile_url": f"https://instagram.com/{item.get('username', '')}",
            "website": item.get("externalUrl", ""),
            "niche": niche,
            "language": language,
            "found_via": "apify",
        })
    return brands


def enrich_email_from_website(website_url: str) -> str | None:
    if not website_url:
        return None
    try:
        headers = {"User-Agent": "Mozilla/5.0 (compatible; LiveLeads/1.0)"}
        resp = requests.get(website_url, headers=headers, timeout=8)
        text = resp.text.lower()

        import re
        emails = re.findall(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}", text)
        if emails:
            filtered = [e for e in emails if not any(skip in e for skip in ["example", "test", "domain", "your@", "email@"])]
            return filtered[0] if filtered else None
    except Exception:
        pass
    return None
