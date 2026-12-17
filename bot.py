import os
import random
import re
import requests

from lines import (
    DEFAULT_REPLIES,
    KAWAII_REPLIES,
    MOFUMOFU_REPLIES,
    STATIC_POSTS,
    WORD_TEMPLATES,
)

INSTANCE_URL = "https://hiyashi.net"
TOKEN = os.environ.get("MISSKEY_TOKEN")

if not TOKEN:
    raise ValueError("環境変数 MISSKEY_TOKEN が設定されていません。")

IGNORE_USERNAMES = {
    "sumahorotom",
    "rotom",
    "rotom_bot",
}

HEADERS = {
    "Content-Type": "application/json",
    "Authorization": f"Bearer {TOKEN}",
}

def api_post(endpoint: str, payload: dict = None) -> dict | list:
    if payload is None:
        payload = {}
    url = f"{INSTANCE_URL}/api/{endpoint}"
    res = requests.post(url, json=payload, headers=HEADERS, timeout=15)
    res.raise_for_status()
    return res.json() if res.text else {}

def is_bot_or_ignored(user: dict, my_user_id: str) -> bool:
    if not user or user.get("id") == my_user_id:
        return True
    if user.get("isBot"):
        return True

    username = (user.get("username") or "").lower()
    if username in IGNORE_USERNAMES:
        return True
    if "bot" in username or "rotom" in username:
        return True

    return False

def get_replied_note_ids(my_user_id: str) -> set:
    notes = api_post(
        "users/notes",
        {
            "userId": my_user_id,
            "limit": 100,
            "withReplies": True,
        },
    )
    replied_ids = set()
    for note in notes:
        if note.get("replyId"):
            replied_ids.add(note["replyId"])
    return replied_ids

def auto_follow_back(my_user_id: str):
    try:
        followers = api_post("users/followers", {"userId": my_user_id, "limit": 50})
        following = api_post("users/following", {"userId": my_user_id, "limit": 100})

        following_ids = {
            item["followee"]["id"]
            for item in following
            if item.get("followee") and item["followee"].get("id")
        }

        for item in followers:
            follower = item.get("follower")
            if not follower:
                continue

            target_id = follower.get("id")
            if (
                not target_id
                or is_bot_or_ignored(follower, my_user_id)
                or target_id in following_ids
                or follower.get("isFollowing")
                or follower.get("hasPendingFollowRequestFromYou")
            ):
                continue

            api_post("following/create", {"userId": target_id})
            following_ids.add(target_id)
            print(f"Followed back: {follower.get('username')} ({target_id})")
    except Exception as e:
        print(f"自動フォロバ処理スキップ: {e}")

def generate_reply_and_reaction(text: str) -> tuple[str, str]:
    if "もふもふ" in text:
        return random.choice(MOFUMOFU_REPLIES), "😗"

    if "かわいい" in text or "可愛い" in text:
        return random.choice(KAWAII_REPLIES), "😗"

    return random.choice(DEFAULT_REPLIES), "🐾"

def process_mentions(my_user_id: str, replied_ids: set):
    mentions = api_post(
        "notes/mentions",
        {
            "limit": 20,
        },
    )

    for note in reversed(mentions):
        note_id = note.get("id")
        user = note.get("user", {})

        if not note_id or is_bot_or_ignored(user, my_user_id):
            continue

        if note_id in replied_ids:
            continue

        if note.get("myReaction"):
            continue

        raw_text = note.get("text") or ""
        clean_text = re.sub(r"@[a-zA-Z0-9_.-]+(?:@[a-zA-Z0-9_.-]+)?", "", raw_text).strip()

        reply_body, reaction_emoji = generate_reply_and_reaction(clean_text)
        reply_visibility = "specified" if note.get("visibility") == "specified" else "home"

        try:
            api_post(
                "notes/reactions/create",
                {
                    "noteId": note_id,
                    "reaction": reaction_emoji,
                },
            )
        except Exception as e:
            print(f"リアクション送信スキップ ({note_id}): {e}")
            continue

        api_post(
            "notes/create",
            {
                "text": reply_body,
                "replyId": note_id,
                "visibility": reply_visibility,
            },
        )
        replied_ids.add(note_id)
        print(f"Replied to {note_id} ({reply_visibility}): {reply_body}")

def generate_normal_post() -> str:
    if random.random() < 0.7:
        try:
            tl_notes = api_post("notes/local-timeline", {"limit": 30})
            words = []
            for n in tl_notes:
                if n.get("user", {}).get("isBot") or not n.get("text"):
                    continue
                t = re.sub(r"https?://\S+|@[a-zA-Z0-9_.-]+|:[a-zA-Z0-9_]+:", "", n["text"])
                found = re.findall(r"[ァ-ヶー]{3,10}|[一-龠]{2,6}", t)
                words.extend(found)

            if words:
                word = random.choice(words)
                template = random.choice(WORD_TEMPLATES)
                return template.format(word=word)
        except Exception as e:
            print(f"TL取得スキップ: {e}")

    return random.choice(STATIC_POSTS)

def main():
    me = api_post("i")
    my_user_id = me["id"]

    auto_follow_back(my_user_id)

    replied_ids = get_replied_note_ids(my_user_id)
    process_mentions(my_user_id, replied_ids)

    post_text = generate_normal_post()
    api_post(
        "notes/create",
        {
            "text": post_text,
            "visibility": "home",
        },
    )
    print(f"Posted normal note (home): {post_text}")

if __name__ == "__main__":
    main()
