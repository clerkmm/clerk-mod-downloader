# Clerk Mod Downloader

A free APK and Windows EXE download portal with an Admin-only Telegram Bot for uploading, editing, deleting, and tracking stats.

## Free Setup (No Credit Card Required)
1. Create a free PostgreSQL database on **Neon.tech** or **Supabase.com** and copy the `DATABASE_URL`.
2. Create a Telegram bot via **@BotFather** to get your `BOT_TOKEN`, and get your numeric user ID from **@userinfobot** (`ADMIN_ID`).
3. Push this folder to GitHub and deploy as a Web Service on **Render.com** using `gunicorn app:app`.
4. Add `DATABASE_URL`, `BOT_TOKEN`, and `ADMIN_ID` in Render's Environment Variables.
5. Once live, open `https://your-render-url.onrender.com/set-webhook` once in your browser, then send `/start` to your Telegram bot.
