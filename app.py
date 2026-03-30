import os
import csv
import io
from datetime import datetime, timedelta
from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
from dotenv import load_dotenv

load_dotenv()

from database import init_db, get_db, add_log
from scraper import scrape_instagram, enrich_email_from_website

app = Flask(__name__, static_folder=".", static_url_path="")
CORS(app)

ANTHROPIC_KEY = os.getenv("ANTHROPIC_KEY", "")


@app.route("/")
def index():
    return app.send_static_file("index.html")


# ─── SCRAPE ────────────────────────────────────────────────────────────────────

@app.route("/api/scrape", methods=["POST"])
def api_scrape():
    data = request.get_json(silent=True) or {}
    niche = data.get("niche", "").strip()
    language = data.get("language", "FR")
    max_results = int(data.get("max_results", 10))

    if not niche:
        return jsonify({"error": "niche is required"}), 400

    try:
        brands = scrape_instagram(niche, language, max_results)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    conn = get_db()
    added = 0
    skipped = 0
    for b in brands:
        try:
            conn.execute(
                """INSERT OR IGNORE INTO brands
                   (username, full_name, bio, followers, following, posts,
                    profile_url, website, niche, language, found_via)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (b["username"], b.get("full_name"), b.get("bio"),
                 b.get("followers", 0), b.get("following", 0), b.get("posts", 0),
                 b.get("profile_url"), b.get("website"), b.get("niche"),
                 b.get("language", language), b.get("found_via", "scrape"))
            )
            if conn.execute("SELECT changes()").fetchone()[0]:
                added += 1
            else:
                skipped += 1
        except Exception:
            skipped += 1
    conn.commit()
    conn.close()

    add_log("scrape", details=f"niche={niche} added={added} skipped={skipped} mode={'demo' if not os.getenv('APIFY_TOKEN') else 'apify'}")
    return jsonify({"added": added, "skipped": skipped, "total": len(brands), "demo": not bool(os.getenv("APIFY_TOKEN"))})


# ─── BRANDS ────────────────────────────────────────────────────────────────────

@app.route("/api/brands", methods=["GET"])
def api_brands():
    status_filter = request.args.get("status", "")
    niche_filter = request.args.get("niche", "")
    search = request.args.get("search", "").strip().lower()

    conn = get_db()
    query = "SELECT * FROM brands WHERE 1=1"
    params = []

    if status_filter:
        query += " AND status = ?"
        params.append(status_filter)
    if niche_filter:
        query += " AND niche LIKE ?"
        params.append(f"%{niche_filter}%")
    if search:
        query += " AND (LOWER(username) LIKE ? OR LOWER(full_name) LIKE ? OR LOWER(niche) LIKE ?)"
        params += [f"%{search}%", f"%{search}%", f"%{search}%"]

    query += " ORDER BY created_at DESC"
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/brands/<int:brand_id>", methods=["PATCH"])
def api_update_brand(brand_id):
    data = request.get_json(silent=True) or {}
    allowed = {"email", "status", "notes", "language", "contacted_at", "replied_at", "signed_at"}
    updates = {k: v for k, v in data.items() if k in allowed}

    if not updates:
        return jsonify({"error": "nothing to update"}), 400

    if "status" in updates:
        now = datetime.utcnow().isoformat()
        if updates["status"] == "contacted":
            updates.setdefault("contacted_at", now)
        elif updates["status"] == "signed":
            updates.setdefault("signed_at", now)

    set_clause = ", ".join(f"{k} = ?" for k in updates)
    values = list(updates.values()) + [brand_id]

    conn = get_db()
    conn.execute(f"UPDATE brands SET {set_clause} WHERE id = ?", values)
    conn.commit()
    row = conn.execute("SELECT * FROM brands WHERE id = ?", (brand_id,)).fetchone()
    conn.close()

    if not row:
        return jsonify({"error": "brand not found"}), 404

    add_log("update_brand", brand_id=brand_id, brand_username=row["username"], details=str(updates))
    return jsonify(dict(row))


# ─── GENERATE MESSAGE ──────────────────────────────────────────────────────────

@app.route("/api/brands/<int:brand_id>/generate", methods=["POST"])
def api_generate_message(brand_id):
    if not ANTHROPIC_KEY:
        return jsonify({"error": "ANTHROPIC_KEY not configured. Add it to your .env file."}), 400

    data = request.get_json(silent=True) or {}
    language = data.get("language", "FR")

    conn = get_db()
    brand = conn.execute("SELECT * FROM brands WHERE id = ?", (brand_id,)).fetchone()
    conn.close()

    if not brand:
        return jsonify({"error": "brand not found"}), 404

    brand = dict(brand)

    lang_instructions = {
        "FR": "Rédige ce message en français.",
        "EN": "Write this message in English.",
        "HE": "כתוב את ההודעה הזו בעברית.",
    }
    lang_instr = lang_instructions.get(language, lang_instructions["FR"])

    prompt = f"""Tu es un expert en prospection pour une agence spécialisée dans le live commerce Instagram.

Rédige un message de prospection court, percutant et personnalisé pour contacter la marque suivante sur Instagram.

Infos sur la marque :
- Nom : {brand.get('full_name') or brand['username']}
- Bio Instagram : {brand.get('bio') or 'Non disponible'}
- Niche : {brand.get('niche') or 'Non précisée'}
- Abonnés : {brand.get('followers', 0):,}
- Site web : {brand.get('website') or 'Non disponible'}

Ton message doit :
1. Mentionner leur activité Instagram spécifique
2. Expliquer la valeur du live commerce (augmentation des ventes, engagement)
3. Proposer un appel découverte de 15 minutes
4. Être naturel et non robotique (max 5 lignes)
5. {lang_instr}

Réponds uniquement avec le message, sans introduction ni explication."""

    try:
        import anthropic
        client = anthropic.Anthropic(api_key=ANTHROPIC_KEY)
        message = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=400,
            messages=[{"role": "user", "content": prompt}]
        )
        content = message.content[0].text
    except Exception as e:
        return jsonify({"error": f"Claude API error: {str(e)}"}), 500

    conn = get_db()
    conn.execute(
        "INSERT INTO messages (brand_id, content, language) VALUES (?, ?, ?)",
        (brand_id, content, language)
    )
    conn.commit()
    conn.close()

    add_log("generate_message", brand_id=brand_id, brand_username=brand["username"], details=f"lang={language}")
    return jsonify({"message": content, "language": language})


# ─── ENRICH EMAIL ──────────────────────────────────────────────────────────────

@app.route("/api/brands/<int:brand_id>/enrich", methods=["POST"])
def api_enrich(brand_id):
    conn = get_db()
    brand = conn.execute("SELECT * FROM brands WHERE id = ?", (brand_id,)).fetchone()
    conn.close()

    if not brand:
        return jsonify({"error": "brand not found"}), 404

    brand = dict(brand)
    website = brand.get("website")

    if not website:
        return jsonify({"error": "No website URL for this brand"}), 400

    email = enrich_email_from_website(website)

    if email:
        conn = get_db()
        conn.execute("UPDATE brands SET email = ? WHERE id = ?", (email, brand_id))
        conn.commit()
        conn.close()
        add_log("enrich_email", brand_id=brand_id, brand_username=brand["username"], details=f"found={email}")
        return jsonify({"email": email, "found": True})
    else:
        add_log("enrich_email", brand_id=brand_id, brand_username=brand["username"], details="not found")
        return jsonify({"email": None, "found": False, "message": "No email found on website"})


# ─── STATS ─────────────────────────────────────────────────────────────────────

@app.route("/api/stats", methods=["GET"])
def api_stats():
    conn = get_db()

    total = conn.execute("SELECT COUNT(*) FROM brands").fetchone()[0]
    new = conn.execute("SELECT COUNT(*) FROM brands WHERE status = 'new'").fetchone()[0]
    contacted = conn.execute("SELECT COUNT(*) FROM brands WHERE status = 'contacted'").fetchone()[0]
    replied = conn.execute("SELECT COUNT(*) FROM brands WHERE status = 'replied'").fetchone()[0]
    signed = conn.execute("SELECT COUNT(*) FROM brands WHERE status = 'signed'").fetchone()[0]
    ignored = conn.execute("SELECT COUNT(*) FROM brands WHERE status = 'ignored'").fetchone()[0]

    three_days_ago = (datetime.utcnow() - timedelta(days=3)).isoformat()
    followup_needed = conn.execute(
        """SELECT COUNT(*) FROM brands
           WHERE status = 'contacted'
           AND contacted_at IS NOT NULL
           AND contacted_at < ?
           AND replied_at IS NULL""",
        (three_days_ago,)
    ).fetchone()[0]

    niches = conn.execute(
        "SELECT niche, COUNT(*) as count FROM brands WHERE niche IS NOT NULL GROUP BY niche ORDER BY count DESC LIMIT 5"
    ).fetchall()

    conversion_rate = round((signed / contacted * 100), 1) if contacted > 0 else 0
    reply_rate = round((replied / contacted * 100), 1) if contacted > 0 else 0

    conn.close()
    return jsonify({
        "total": total,
        "new": new,
        "contacted": contacted,
        "replied": replied,
        "signed": signed,
        "ignored": ignored,
        "followup_needed": followup_needed,
        "conversion_rate": conversion_rate,
        "reply_rate": reply_rate,
        "top_niches": [{"niche": r["niche"], "count": r["count"]} for r in niches],
    })


# ─── EXPORT CSV ────────────────────────────────────────────────────────────────

@app.route("/api/export", methods=["GET"])
def api_export():
    conn = get_db()
    rows = conn.execute("SELECT * FROM brands ORDER BY created_at DESC").fetchall()
    conn.close()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["id", "username", "full_name", "niche", "followers", "email", "website",
                     "status", "language", "found_via", "notes", "created_at", "contacted_at", "signed_at"])
    for r in rows:
        writer.writerow([
            r["id"], r["username"], r["full_name"], r["niche"], r["followers"],
            r["email"], r["website"], r["status"], r["language"], r["found_via"],
            r["notes"], r["created_at"], r["contacted_at"], r["signed_at"]
        ])

    output.seek(0)
    add_log("export_csv", details=f"exported {len(rows)} brands")
    return send_file(
        io.BytesIO(output.getvalue().encode("utf-8-sig")),
        mimetype="text/csv",
        as_attachment=True,
        download_name=f"liveleads_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    )


# ─── LOGS ──────────────────────────────────────────────────────────────────────

@app.route("/api/logs", methods=["GET"])
def api_logs():
    limit = int(request.args.get("limit", 100))
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM logs ORDER BY created_at DESC LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


# ─── FOLLOWUPS ─────────────────────────────────────────────────────────────────

@app.route("/api/followups", methods=["GET"])
def api_followups():
    three_days_ago = (datetime.utcnow() - timedelta(days=3)).isoformat()
    conn = get_db()
    rows = conn.execute(
        """SELECT * FROM brands
           WHERE status = 'contacted'
           AND contacted_at IS NOT NULL
           AND contacted_at < ?
           AND replied_at IS NULL
           ORDER BY contacted_at ASC""",
        (three_days_ago,)
    ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


if __name__ == "__main__":
    init_db()
    print("✅ LiveLeads démarré sur http://localhost:5151")
    print(f"   APIFY_TOKEN : {'✅ configuré' if os.getenv('APIFY_TOKEN') else '⚠️  absent → mode démo'}")
    print(f"   ANTHROPIC_KEY: {'✅ configuré' if ANTHROPIC_KEY else '⚠️  absent → génération désactivée'}")
    app.run(host="0.0.0.0", port=5151, debug=True)
