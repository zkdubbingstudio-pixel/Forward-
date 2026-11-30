import os
import re
import asyncio
from pyrogram import Client, filters
from pyrogram.errors import FloodWait

# Railway Variables se lega, warna fallback values use karega
API_ID = int(os.environ.get("API_ID", "38215355"))
API_HASH = os.environ.get("API_HASH", "3f095c170be8c744b8f3d7f9c75ae544")
STRING_SESSION = os.environ.get(
    "STRING_SESSION",
    "BQJHHrsAtmi69RLiphgguRlECmuFJAsIfDxoiltrkrZT7uT_ZccNEZOAePGTfKEw_6yHU2u7d3MYRcReebPbIS7T7D0IWYtGgUq1Gi1alZoNzL4_1i30indYto0sQ-__BDUmW4qLU3haeNkjpKfQW-gPgH5-tfKD8risTrLHAFgE1ltnF2bes97l1mGUDB9UW2ryyw_s_GBHqnSm9A49uWs7Y6SwKCyHpDcynL1YT88vLyzVE-5BYToHdN_-Po32r0UuZtMiPTEekq2LlvfDK5eK1slAS7v-jERieqNTptyOnj8DRKj4qqNj_1PpRT-LdCasnLVwz5RScQ6KXu_50TFTLmCNKwAAAAH8T9FUAA",
)
TARGET_CHAT = os.environ.get("TARGET_CHAT", "me")  # "me" = Saved Messages ya -100... channel ID
MAX_BATCH_SIZE = int(os.environ.get("MAX_BATCH_SIZE", "1000"))
BOT_HISTORY_LIMIT = int(os.environ.get("BOT_HISTORY_LIMIT", "200"))
ONLY_VIDEOS = os.environ.get("ONLY_VIDEOS", "false").lower() == "true"

# Agar TARGET_CHAT numeric (-100...) hai to int mein convert karein
if TARGET_CHAT.lstrip("-").isdigit():
    TARGET_CHAT = int(TARGET_CHAT)

app = Client(
    name="zk_restricted_userbot",
    api_id=API_ID,
    api_hash=API_HASH,
    session_string=STRING_SESSION,
    in_memory=True,
)

batch_state = {}


def is_allowed_message(msg) -> bool:
    if not msg or msg.empty or msg.service:
        return False
    if ONLY_VIDEOS:
        return bool(msg.video)
    return bool(msg.video or msg.document or msg.photo or msg.audio or msg.text or msg.caption)


def parse_telegram_link(link: str):
    """
    Supports:
    - https://t.me/c/123456789/45 -> (-100123456789, 45)
    - https://t.me/channel_username/45 -> ("channel_username", 45)
    - https://t.me/c/123456789/10/45 -> (-100123456789, 45)
    """
    link = link.strip()
    m_private = re.match(r"https?://t\.me/c/(\d+)/(?:\d+/)?(\d+)", link)
    if m_private:
        return int(f"-100{m_private.group(1)}"), int(m_private.group(2))

    m_public = re.match(r"https?://t\.me/([A-Za-z0-9_]+)/(?:\d+/)?(\d+)", link)
    if m_public:
        return m_public.group(1), int(m_public.group(2))

    return None, None


async def safe_copy(client: Client, dest_chat, msg) -> bool:
    while True:
        try:
            await msg.copy(chat_id=dest_chat)
            return True
        except FloodWait as e:
            await asyncio.sleep(e.value + 1)
        except Exception:
            return False


async def process_single_link(client: Client, status_msg, link: str):
    chat_ref, msg_id = parse_telegram_link(link)
    if not chat_ref or not msg_id:
        await status_msg.edit_text("❌ Invalid Telegram link.")
        return

    try:
        target_msg = await client.get_messages(chat_ref, msg_id)
        if not target_msg or target_msg.empty:
            await status_msg.edit_text("❌ Message nahi mila ya channel access nahi hai.")
            return

        ok = await safe_copy(client, TARGET_CHAT, target_msg)
        if ok:
            await status_msg.edit_text("✅ Media/Message target chat mein bhej diya gaya!")
        else:
            await status_msg.edit_text("⚠️ Message copy nahi ho paya.")
    except Exception as e:
        await status_msg.edit_text(f"❌ Error: `{e}`")


async def process_batch(client: Client, status_msg, start_link: str, end_link: str):
    start_chat, start_id = parse_telegram_link(start_link)
    end_chat, end_id = parse_telegram_link(end_link)

    if not start_chat or not end_chat:
        await status_msg.edit_text("❌ Dono start aur end links valid Telegram links hone chahiye.")
        return

    if str(start_chat) != str(end_chat):
        await status_msg.edit_text("❌ Start aur end link ek hi channel/chat ke hone chahiye.")
        return

    if start_id > end_id:
        start_id, end_id = end_id, start_id

    total = end_id - start_id + 1
    capped_note = ""
    if total > MAX_BATCH_SIZE:
        end_id = start_id + MAX_BATCH_SIZE - 1
        total = MAX_BATCH_SIZE
        capped_note = f"\n⚠️ Range `{MAX_BATCH_SIZE}` messages tak cap ki gayi hai."

    sent_count = 0
    chunk_size = 50
    await status_msg.edit_text(
        f"⏳ Batch shuru: `{start_id}` se `{end_id}` ({total} IDs scan honge){capped_note}"
    )

    for chunk_start in range(start_id, end_id + 1, chunk_size):
        chunk_end = min(chunk_start + chunk_size - 1, end_id)
        msg_ids = list(range(chunk_start, chunk_end + 1))

        try:
            messages = await client.get_messages(start_chat, msg_ids)
        except FloodWait as e:
            await asyncio.sleep(e.value + 1)
            messages = await client.get_messages(start_chat, msg_ids)
        except Exception:
            continue

        if not isinstance(messages, list):
            messages = [messages]

        for msg in messages:
            if is_allowed_message(msg):
                if await safe_copy(client, TARGET_CHAT, msg):
                    sent_count += 1
                    await asyncio.sleep(1.2)

        try:
            await status_msg.edit_text(
                f"🔄 Progress: `{chunk_end}` / `{end_id}` scan hua | Sent: `{sent_count}`"
            )
        except Exception:
            pass

    await status_msg.edit_text(f"✅ Batch complete! Total `{sent_count}` items bheje gaye.")


async def pull_from_bot_username(client: Client, status_msg, bot_username: str, limit: int):
    clean_username = bot_username.strip().lstrip("@")
    if not clean_username.lower().endswith("bot"):
        await status_msg.edit_text("❌ Valid bot username dein (jaise `@example_bot`).")
        return

    await status_msg.edit_text(f"🤖 `@{clean_username}` ke messages scan kiye ja rahe hain...")
    copied = 0
    scanned = 0

    try:
        async for msg in client.get_chat_history(clean_username, limit=limit):
            scanned += 1
            if is_allowed_message(msg):
                if await safe_copy(client, TARGET_CHAT, msg):
                    copied += 1
                    await asyncio.sleep(1.2)

        await status_msg.edit_text(
            f"✅ `@{clean_username}` se `{copied}` items bheje gaye (`{scanned}` messages scan hue)."
        )
    except Exception as e:
        await status_msg.edit_text(f"❌ Error: `{e}`")


@app.on_message(filters.me & filters.command("batch"))
async def batch_cmd(client: Client, message):
    user_id = message.from_user.id
    batch_state[user_id] = {"step": "waiting_start"}
    await message.reply_text("📌 `/batch` shuru: Ab **pehli (start)** video ki link bhejein.")


@app.on_message(filters.me & filters.text & ~filters.command(["batch"]))
async def text_handler(client: Client, message):
    user_id = message.from_user.id
    text = message.text.strip()

    if user_id in batch_state:
        state = batch_state[user_id]
        if state["step"] == "waiting_start":
            state["start_link"] = text
            state["step"] = "waiting_end"
            await message.reply_text("📌 Ab **aakhri (end)** video ki link bhejein.")
            return
        elif state["step"] == "waiting_end":
            start_link = state["start_link"]
            del batch_state[user_id]
            status = await message.reply_text("🔄 Batch start ho raha hai...")
            await process_batch(client, status, start_link, text)
            return

    if text.startswith("http://t.me/") or text.startswith("https://t.me/"):
        status = await message.reply_text("🔄 Link process ho raha hai...")
        await process_single_link(client, status, text)
        return

    if text.startswith("@") or re.fullmatch(r"[A-Za-z0-9_]{4,}bot", text, re.IGNORECASE):
        status = await message.reply_text("🔄 Bot messages scan ho rahe hain...")
        await pull_from_bot_username(client, status, text, limit=BOT_HISTORY_LIMIT)
        return


app.run()
