# Flourite Bot — Railway Deployment Guide

## How to Deploy on Railway (24/7)

### Step 1 — Create a Railway account
Go to https://railway.app and sign up (free).

### Step 2 — Create a new project
Click **"New Project"** → **"Deploy from GitHub repo"** or **"Empty project"**.

### Step 3 — Upload your files
If using GitHub:
1. Create a new repo
2. Upload all files from this ZIP
3. Connect the repo to Railway

If deploying directly:
1. Use Railway CLI: `railway login` then `railway up`

### Step 4 — Set Environment Variables
In your Railway project, go to **Variables** and add these:

| Variable | Value |
|---|---|
| `API_TOKEN` | `8660518781:AAGlXi58zm5BWt3tssZ7ui4rh243s5AfP70` |
| `API_ID` | `34665549` |
| `API_HASH` | `9b8c814bdbeddcb2855773c5be6b5492` |
| `SESSION_STRING` | *(your session string from .env.example)* |
| `ADMIN_ID` | `7294172618` |

### Step 5 — Deploy
Railway will automatically install dependencies from `requirements.txt` and run `python bot.py`.

The bot restarts automatically if it crashes (`restartPolicyType = "always"`).

---

## How /reset works

When a user sends `/reset <args>` to your bot, the bot:
1. Checks if the user is authorized
2. Sends `/flourite <args>` to `@ResetFluoriteKeys_Bot` using your Telethon session
3. Waits for the response
4. Forwards the response back to the user

---

## Commands

| Command | Description |
|---|---|
| `/start` | Welcome message |
| `/login` | Login with credentials |
| `/reset <code>` | Reset a Flourite key (sends /flourite to the target bot) |
| `🛒 Store` | Buy keys |
| `🏛 Account` | View balance and history |
| `🔄 DRIP Key Reset` | Reset a DRIP key |
| `📁 Check File` | Send a file to DRIP bot for checking |
| `📞 Support` | Contact support |

---

## Session String Expired?

If the SESSION_STRING expires, generate a new one by running:

```bash
pip install telethon
python generate_session.py
```

Then update the `SESSION_STRING` variable in Railway.
