import os
import requests
from flask import Flask, render_template, request, redirect, abort, Response, stream_with_context
import telebot
import database as db
from bot import bot, BOT_TOKEN

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "clerk-mod-secret-key")

db.init_db()

CATEGORIES = ["All", "Games", "Tools", "Social", "PC Software", "Productivity"]

@app.context_processor
def inject_globals():
    return {"categories": CATEGORIES}

@app.route("/")
def index():
    q = request.args.get("q", "").strip()
    cat = request.args.get("category", "All")
    apps = db.get_all_apps(search=q if q else None, category=cat)
    return render_template("index.html", apps=apps, search_query=q, active_category=cat)

@app.route("/app/<int:app_id>")
def detail(app_id):
    item = db.get_app(app_id)
    if not item:
        abort(404)
    related = db.get_all_apps(category=item["category"])[:4]
    return render_template("detail.html", app=item, related=related)

@app.route("/icon/<path:file_id>")
def serve_icon(file_id):
    file_info = requests.get(f"https://api.telegram.org/bot{BOT_TOKEN}/getFile?file_id={file_id}").json()
    if not file_info.get("ok"):
        abort(404)
    file_path = file_info["result"]["file_path"]
    tg_url = f"https://api.telegram.org/file/bot{BOT_TOKEN}/{file_path}"
    req = requests.get(tg_url, stream=True)
    return Response(
        stream_with_context(req.iter_content(chunk_size=8192)),
        content_type=req.headers.get("content-type", "image/jpeg")
    )

@app.route("/download/<int:app_id>")
def download_file(app_id):
    item = db.get_app(app_id)
    if not item:
        abort(404)
    db.increment_download(app_id)

    if item["file_type"] == "external":
        return redirect(item["file_source"])

    file_info = requests.get(f"https://api.telegram.org/bot{BOT_TOKEN}/getFile?file_id={item['file_source']}").json()
    if not file_info.get("ok"):
        return "File unavailable on storage server.", 404

    file_path = file_info["result"]["file_path"]
    tg_url = f"https://api.telegram.org/file/bot{BOT_TOKEN}/{file_path}"
    ext = "exe" if item["platform"] == "Windows" else "apk"
    safe_name = "".join(c if c.isalnum() or c in "._- " else "_" for c in item["name"])
    filename = f"{safe_name}_{item['version']}.{ext}"

    req = requests.get(tg_url, stream=True)
    return Response(
        stream_with_context(req.iter_content(chunk_size=8192)),
        content_type=req.headers.get("content-type", "application/octet-stream"),
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )

@app.route("/page/<slug>")
def legal_page(slug):
    pages = {
        "about": ("About Clerk Mod Downloader", "Clerk Mod Downloader is a fast, curated software and mobile application directory offering direct APK and Windows EXE downloads with safety verification."),
        "privacy": ("Privacy Policy", "We respect user privacy. We do not collect personal files or sensitive user data. Standard analytics and Google AdSense cookies may be used to serve relevant advertisements."),
        "terms": ("Terms of Service", "All software listed on Clerk Mod Downloader is provided for educational and personal evaluation purposes. Users are responsible for complying with local laws."),
        "dmca": ("DMCA & Copyright Policy", "Clerk Mod Downloader respects intellectual property rights. If you are a copyright owner and wish to request removal of any listing, contact us with proof of ownership for prompt removal within 24 hours."),
        "contact": ("Contact Us", "Need support, want to report a broken link, or submit a DMCA notice? Reach out to our admin team via our official Telegram support channel or email admin@clerkmoddownloader.example.")
    }
    if slug not in pages:
        abort(404)
    title, content = pages[slug]
    return render_template("page.html", title=title, content=content)

@app.route(f"/webhook/{BOT_TOKEN}", methods=["POST"])
def telegram_webhook():
    if request.headers.get("content-type") == "application/json":
        json_string = request.get_data().decode("utf-8")
        update = telebot.types.Update.de_json(json_string)
        bot.process_new_updates([update])
        return "", 200
    abort(403)

@app.route("/set-webhook")
def set_webhook():
    host = request.host_url.replace("http://", "https://").rstrip("/")
    webhook_url = f"{host}/webhook/{BOT_TOKEN}"
    bot.remove_webhook()
    bot.set_webhook(url=webhook_url)
    return f"Webhook connected to {webhook_url}"

# ... your existing routes (like @app.route('/')) ...

@app.route('/googlef0c96967f9f685be.html')
def google_verification():
    return 'google-site-verification: googlef0c96967f9f685be.html'

# Keep this at the very bottom:
if __name__ == '__main__':
    app.run(...)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
