"""Web push sender (engine side).

Reads the phone subscriptions that the app saved in data/push.json and sends them
a notification. Needs the GitHub secrets VAPID_PUBLIC_KEY, VAPID_PRIVATE_KEY and
VAPID_SUBJECT. If anything is missing or fails, it never stops the poller.

  python -m src.push --test      -> send a test notification to every saved device
"""
import json
import os
import sys

from .common import DATA, load_json, save_json

PUSH_FILE = DATA / "push.json"


def configured():
    return bool(os.environ.get("VAPID_PRIVATE_KEY") and os.environ.get("VAPID_SUBJECT"))


def send_all(title, body, match_id=None, tag=None):
    """Send to every saved subscription. Returns (sent, removed)."""
    data = load_json(PUSH_FILE, {"subscriptions": []}) or {"subscriptions": []}
    subs = data.get("subscriptions", [])
    if not subs:
        print("[push] no saved devices, skipping")
        return 0, 0
    if not configured():
        print("[push] VAPID_PRIVATE_KEY / VAPID_SUBJECT not set, skipping")
        return 0, 0
    try:
        from pywebpush import WebPushException, webpush
    except ImportError:
        print("[push] pywebpush is not installed, skipping")
        return 0, 0

    payload = json.dumps({"title": title, "body": body, "matchId": match_id, "tag": tag or match_id or "match-radar"})
    keep, sent, removed = [], 0, 0
    for sub in subs:
        info = {"endpoint": sub["endpoint"], "keys": sub["keys"]}
        try:
            webpush(subscription_info=info, data=payload,
                    vapid_private_key=os.environ["VAPID_PRIVATE_KEY"],
                    vapid_claims={"sub": os.environ["VAPID_SUBJECT"]}, ttl=600)
            sent += 1
            keep.append(sub)
        except WebPushException as e:
            code = getattr(getattr(e, "response", None), "status_code", None)
            if code in (404, 410):  # the phone unsubscribed or the subscription expired
                removed += 1
                print(f"[push] removing expired device ({code})")
            else:
                keep.append(sub)
                print(f"[push] send failed (status {code})")
        except Exception as e:
            keep.append(sub)
            print(f"[push] send failed: {type(e).__name__}")
    if removed:
        save_json(PUSH_FILE, {"subscriptions": keep})
    print(f"[push] sent {sent}, removed {removed}")
    return sent, removed


if __name__ == "__main__":
    if "--test" in sys.argv:
        send_all("Match Radar", "Test notification from the engine: it works.", None, "test")
