"""
Run this script ONCE on your local machine to generate a new SESSION_STRING.
Then paste the output into your Railway environment variable SESSION_STRING.

Usage:
    pip install telethon
    python generate_session.py
"""
from telethon.sync import TelegramClient
from telethon.sessions import StringSession

API_ID   = 34665549
API_HASH = "9b8c814bdbeddcb2855773c5be6b5492"

print("=== Telethon Session Generator ===")
print("This will ask for your phone number and the code Telegram sends you.\n")

with TelegramClient(StringSession(), API_ID, API_HASH) as client:
    session_string = client.session.save()

print("\n✅ Your SESSION_STRING (copy this entire line):")
print(session_string)
print("\nPaste this value into Railway as the SESSION_STRING environment variable.")
