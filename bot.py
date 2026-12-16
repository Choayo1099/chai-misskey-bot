import os
import random
import re
import requests

INSTANCE_URL = "https://hiyashi.net"
TOKEN = os.environ.get("MISSKEY_TOKEN")

if not TOKEN:
    raise ValueError("環境変数 MISSKEY_TOKEN が設定されていません。")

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


def get_replied_note_ids(my_user_id: str) -> set:
    """直近100件の自分のノートから返信済みIDを取得して二重返信を防ぐ"""
    notes = api_post(
        "users/notes",
        {
            "userId": my_user_id,
            "limit": 100,
            "includeReplies": True,
        },
    )
    replied_ids = set()
    for note in notes:
        if note.get("replyId"):
            replied_ids.add(note["replyId"])
    return replied_ids


def auto_follow_back(my_user_id: str):
    """未フォローのフォロワーを自動的にフォローバックする"""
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
                or target_id == my_user_id
                or follower.get("isBot")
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


def generate_reply_and_reaction(text: str) -> tuple[str, str | None]:
    """メンション内容に応じた返信テキストと、押すリアクション絵文字を返す"""
    # 機能1: もふもふ
    if "もふもふ" in text:
        choices = [
            "しょうがないなぁ、特別にもふもふさせてやるよ！ほら、襟巻き毛のツヤが違うだろ？🐾",
            "うわっ、いきなり触るなよな！…まぁ、お前ならちょっとくらい撫でてもいいけどさ。",
            "ふふん、オレのもふもふは最高だろ？減るもんじゃないし、好きなだけもふっていいぞ！",
            "今は毛づくろいしたばっかりなんだから、あんまり乱すなよな〜！…でも、悪くないな。",
        ]
        return random.choice(choices), "😗"

    # 機能2: かわいいね
    if "かわいい" in text or "可愛い" in text:
        choices = [
            "か、かわいいって言うな！オレはかっこいいんだぞ！！",
            "はぁ！？誰がかわいいだ！…べ、別に嬉しくなんかないからな！",
            "なっ…急にそういうこと言うなよ！顔が赤くなるだろ…！",
            "ふふん、やっとオレの魅力に気づいたか？…って、だからかっこいいって言えよな！",
        ]
        return random.choice(choices), "😗"

    # その他のメンション（リアクションなし）
    default_choices = [
        "ん？呼んだか？オレに何か用かよ！🐾",
        "おっ、どうした？ひやしすきーのパトロール中だったんだぞ！",
        "なんだなんだ？遊びたいのか？相手してやってもいいぞ！",
    ]
    return random.choice(default_choices), None


def process_mentions(my_user_id: str, replied_ids: set):
    """未返信のメンションを取得してホーム範囲で返信・リアクションする"""
    mentions = api_post(
        "notes/mentions",
        {
            "limit": 20,
        },
    )

    for note in reversed(mentions):
        note_id = note.get("id")
        user = note.get("user", {})

        if not note_id or user.get("id") == my_user_id or user.get("isBot"):
            continue
        if note_id in replied_ids:
            continue

        raw_text = note.get("text") or ""
        clean_text = re.sub(r"@[a-zA-Z0-9_.-]+(?:@[a-zA-Z0-9_.-]+)?", "", raw_text).strip()

        reply_body, reaction_emoji = generate_reply_and_reaction(clean_text)

        # ダイレクト(specified)以外はすべてホーム(home)で返信する
        reply_visibility = "specified" if note.get("visibility") == "specified" else "home"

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

        # 対象機能かつ未リアクション（myReactionが空）の場合のみリアクションを押す
        if reaction_emoji and not note.get("myReaction"):
            try:
                api_post(
                    "notes/reactions/create",
                    {
                        "noteId": note_id,
                        "reaction": reaction_emoji,
                    },
                )
                print(f"Reacted to {note_id} with {reaction_emoji}")
            except Exception as e:
                print(f"リアクション送信スキップ: {e}")


def generate_normal_post() -> str:
    """藍ちゃん風の単語拾い＋チャイちゃんの日常つぶやきを生成"""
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
                templates = [
                    f"「{word}」ってなんだ？なんか美味いものか？",
                    f"さっきみんなが「{word}」って言ってたな。オレも気になるぞ！",
                    f"ふふん、「{word}」のことならオレに任せろ！…たぶん！",
                    f"今日のひやしすきーは「{word}」が流行ってるのか？",
                    f"「{word}」…名前がなんか強そうだな！",
                ]
                return random.choice(templates)
        except Exception as e:
            print(f"TL取得スキップ: {e}")

    static_posts = [
        "ふあぁ〜…今日も襟巻きのもふもふ具合が完璧だな！🐾",
        "おーい、みんなちゃんと休憩してるか？無理しすぎるなよな！",
        "このピンクのケープ、動きやすくてお気に入りなんだよな〜！",
        "ひやしすきーのパトロール異常なし！…ちょっとお腹空いたかも。",
        "肉球の手入れは毎日欠かさないんだぞ。ぷにぷにだろ？🐾",
    ]
    return random.choice(static_posts)


def main():
    me = api_post("i")
    my_user_id = me["id"]

    # 1. 自動フォローバック処理
    auto_follow_back(my_user_id)

    # 2. 直近100件の返信履歴を取得してメンションに返信・リアクション
    replied_ids = get_replied_note_ids(my_user_id)
    process_mentions(my_user_id, replied_ids)

    # 3. 通常投稿（15分おき実行を想定し、約25%の確率＝平均1時間に1回ホームへ投稿）
    if random.random() < 0.25:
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
