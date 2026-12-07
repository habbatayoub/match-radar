import os
import urllib.parse
import urllib.request


def send(text, silent=False):
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat = os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        print("[notify] Telegram not configured, would have sent:\n" + text)
        return False
    data = urllib.parse.urlencode({
        "chat_id": chat,
        "text": text,
        "disable_notification": "true" if silent else "false",
    }).encode()
    try:
        urllib.request.urlopen(
            urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=data),
            timeout=20,
        )
        return True
    except Exception as e:  # never print the URL (it contains the token)
        print(f"[notify] Telegram send failed: {type(e).__name__}")
        return False
