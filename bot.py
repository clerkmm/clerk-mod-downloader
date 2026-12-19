import os
import telebot
from telebot import types
import database as db

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "0"))

bot = telebot.TeleBot(BOT_TOKEN, threaded=False)
user_states = {}

def is_admin(message):
    return message.from_user.id == ADMIN_ID

def main_menu():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.row(
        types.KeyboardButton("📤 Upload App (File / Link)", style="success"),  # Green
        types.KeyboardButton("📊 Site Stats", style="primary")                 # Blue
    )
    markup.row(
        types.KeyboardButton("✏️ Edit App", style="primary"),                  # Blue
        types.KeyboardButton("🗑️ Delete App", style="danger")                  # Red
    )
    return markup

@bot.message_handler(commands=["start", "admin"])
def start_cmd(message):
    if not is_admin(message):
        bot.reply_to(message, "⛔ Access Denied. Admin only.")
        return
    user_states.pop(message.from_user.id, None)
    bot.send_message(message.chat.id, "👋 Welcome to **Clerk Mod Downloader Admin**.\nChoose an action:", parse_mode="Markdown", reply_markup=main_menu())

@bot.message_handler(func=lambda m: m.text == "📊 Site Stats")
def stats_cmd(message):
    if not is_admin(message): return
    total_apps, total_dl = db.get_stats()
    apps = db.get_all_apps()
    top = "\n".join([f"• `{a['id']}` | {a['name']} ({a['downloads']} DLs)" for a in apps[:10]]) or "No apps yet."
    bot.send_message(
        message.chat.id,
        f"📊 **Clerk Mod Downloader Stats**\n\n📦 Total Apps: **{total_apps}**\n⬇️ Total Downloads: **{total_dl}**\n\n**Latest Apps:**\n{top}",
        parse_mode="Markdown"
    )

@bot.message_handler(func=lambda m: m.text == "📤 Upload App (File / Link)")
def upload_start(message):
    if not is_admin(message): return
    user_states[message.from_user.id] = {"step": "file"}
    bot.send_message(
        message.chat.id,
        "📁 **Step 1/7:** Send the **APK or EXE file** directly here (under 20 MB).\n\n"
        "💡 *For files over 20 MB:* Upload to GitHub Releases or Archive.org and paste the **direct download URL** instead.",
        parse_mode="Markdown"
    )

@bot.message_handler(func=lambda m: m.text == "🗑️ Delete App")
def delete_start(message):
    if not is_admin(message): return
    apps = db.get_all_apps()
    if not apps:
        bot.send_message(message.chat.id, "No apps available to delete.")
        return
    listing = "\n".join([f"ID `{a['id']}` — {a['name']} ({a['version']})" for a in apps])
    user_states[message.from_user.id] = {"step": "delete_id"}
    bot.send_message(message.chat.id, f"🗑️ Reply with the **App ID** to delete:\n\n{listing}", parse_mode="Markdown")

@bot.message_handler(func=lambda m: m.text == "✏️ Edit App")
def edit_start(message):
    if not is_admin(message): return
    apps = db.get_all_apps()
    if not apps:
        bot.send_message(message.chat.id, "No apps available to edit.")
        return
    listing = "\n".join([f"ID `{a['id']}` — {a['name']} ({a['version']})" for a in apps])
    user_states[message.from_user.id] = {"step": "edit_id"}
    bot.send_message(message.chat.id, f"✏️ Reply with the **App ID** to edit:\n\n{listing}", parse_mode="Markdown")

def extract_icon(message):
    if message.content_type == "photo":
        return f"/icon/{message.photo[-1].file_id}"
    if message.text:
        txt = message.text.strip()
        return "" if txt.lower() == "skip" else txt
    return ""

@bot.message_handler(content_types=["document", "photo", "text"])
def handle_flow(message):
    if not is_admin(message): return
    uid = message.from_user.id
    state = user_states.get(uid)
    if not state: return

    step = state["step"]

    # DELETE FLOW
    if step == "delete_id":
        if message.text and message.text.isdigit():
            db.delete_app(int(message.text))
            user_states.pop(uid, None)
            bot.send_message(message.chat.id, "✅ App deleted from website.", reply_markup=main_menu())
        else:
            bot.send_message(message.chat.id, "Please enter a valid numeric ID.")
        return

    # EDIT FLOW
    if step == "edit_id":
        if message.text and message.text.isdigit():
            app_obj = db.get_app(int(message.text))
            if not app_obj:
                bot.send_message(message.chat.id, "App ID not found.")
                return
            state["app_id"] = int(message.text)
            state["step"] = "edit_field"
            bot.send_message(message.chat.id, "Which field do you want to edit?\nSend one of: `name`, `version`, `category`, `platform`, `size`, `description`, `icon_url`, `file_source`", parse_mode="Markdown")
        return

    if step == "edit_field":
        if not message.text:
            return
        field = message.text.strip().lower()
        if field not in {"name", "version", "category", "platform", "size", "description", "icon_url", "file_source"}:
            bot.send_message(message.chat.id, "Invalid field. Try again.")
            return
        state["field"] = field
        state["step"] = "edit_value"
        if field == "icon_url":
            bot.send_message(message.chat.id, "📸 **Send the new Icon Photo directly here** (or paste an image URL):", parse_mode="Markdown")
        else:
            bot.send_message(message.chat.id, f"Send the new value for **{field}**:", parse_mode="Markdown")
        return

    if step == "edit_value":
        new_val = extract_icon(message) if state["field"] == "icon_url" else (message.text.strip() if message.text else "")
        db.update_app_field(state["app_id"], state["field"], new_val)
        user_states.pop(uid, None)
        bot.send_message(message.chat.id, "✅ App updated live on the website!", reply_markup=main_menu())
        return

    # UPLOAD FLOW
    if step == "file":
        if message.content_type == "document":
            doc = message.document
            size_mb = f"{round(doc.file_size / (1024 * 1024), 2)} MB"
            ext = "EXE" if doc.file_name.lower().endswith(".exe") else "APK"
            state.update({
                "file_type": "telegram",
                "file_source": doc.file_id,
                "size": size_mb,
                "platform": "Windows" if ext == "EXE" else "Android",
                "name": os.path.splitext(doc.file_name)[0],
                "step": "name"
            })
            bot.send_message(message.chat.id, f"✅ File received ({size_mb}).\n**Step 2/7:** Send the **App Name** (or send `.` to keep `{state['name']}`):", parse_mode="Markdown")
        elif message.text and message.text.startswith("http"):
            ext = "EXE" if ".exe" in message.text.lower() else "APK"
            state.update({
                "file_type": "external",
                "file_source": message.text.strip(),
                "platform": "Windows" if ext == "EXE" else "Android",
                "step": "name_link"
            })
            bot.send_message(message.chat.id, "✅ Direct link saved.\n**Step 2/7:** Send the **App Name**:", parse_mode="Markdown")
        else:
            bot.send_message(message.chat.id, "Please upload an APK/EXE document or paste a valid `https://` direct link.")
        return

    if step in ("name", "name_link"):
        if message.text and message.text.strip() != ".":
            state["name"] = message.text.strip()
        state["step"] = "version"
        bot.send_message(message.chat.id, "**Step 3/7:** Send the **Version** (e.g., `v2.4.1 Mod` or `v1.0`):", parse_mode="Markdown")
        return

    if step == "version":
        state["version"] = message.text.strip()
        state["step"] = "category"
        bot.send_message(message.chat.id, "**Step 4/7:** Send the **Category** (e.g., `Games`, `Tools`, `Social`, `PC Software`, `Productivity`):", parse_mode="Markdown")
        return

    if step == "category":
        state["category"] = message.text.strip()
        if "size" not in state:
            state["step"] = "size"
            bot.send_message(message.chat.id, "**Step 5/7:** Send the **File Size** (e.g., `85 MB`):", parse_mode="Markdown")
        else:
            state["step"] = "description"
            bot.send_message(message.chat.id, "**Step 5/7:** Send the **App Description & Features**:", parse_mode="Markdown")
        return

    if step == "size":
        state["size"] = message.text.strip()
        state["step"] = "description"
        bot.send_message(message.chat.id, "**Step 6/7:** Send the **App Description & Features**:", parse_mode="Markdown")
        return

    if step == "description":
        state["description"] = message.text.strip()
        state["step"] = "icon"
        bot.send_message(message.chat.id, "📸 **Step 7/7:** Send the **App Logo Photo directly here** (or paste an image URL, or send `skip`):", parse_mode="Markdown")
        return

    if step == "icon":
        icon = extract_icon(message)
        db.add_app(
            name=state["name"],
            version=state["version"],
            category=state["category"],
            platform=state["platform"],
            size=state["size"],
            description=state["description"],
            icon_url=icon,
            file_type=state["file_type"],
            file_source=state["file_source"]
        )
        user_states.pop(uid, None)
        bot.send_message(message.chat.id, f"🎉 **{state['name']}** is now live on **Clerk Mod Downloader**!", parse_mode="Markdown", reply_markup=main_menu())
