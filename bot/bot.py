import asyncio
import logging
import re

import requests
from config import (
    API_URL,
    BOT_TOKEN,
    OWNER_API_KEY,
    OWNER_IDS,
    SHOP_NAME,
    SUPPORT_CONTACT,
    WEBAPP_URL,
)
from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
    Update,
    WebAppInfo,
)
from telegram.ext import (
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

OWNER_HEADERS = {"X-Owner-Key": OWNER_API_KEY}


def md_escape(text: str) -> str:
    """Escape Telegram Markdown (v1) special characters."""
    return re.sub(r"([_*`\[])", r"\\\1", text)

logging.basicConfig(
    format="%(asctime)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# ---------- Constants ----------

PUBLIC_WEBAPP_URL = WEBAPP_URL
API_BEATS = f"{API_URL.rstrip('/')}/api/beats"

# Conversation States
(
    ADD_TITLE, ADD_GENRE, ADD_MOOD, ADD_KEY, ADD_BPM,
    ADD_PRICE_MP3, ADD_PRICE_WAV, ADD_PRICE_EXCLUSIVE,
    ADD_COVER, ADD_PREVIEW,
    ADD_FILE_MP3, ADD_FILE_WAV, ADD_FILE_EXCLUSIVE,
    ADD_CONFIRM,
) = range(14)

REMOVE_SELECT = 20
EDIT_SELECT, EDIT_FIELD, EDIT_VALUE = 21, 22, 23


# ---------- Helpers ----------

def is_owner(user_id: int) -> bool:
    return user_id in OWNER_IDS


def _get_json_error(resp: requests.Response) -> str:
    try:
        data = resp.json()
        return data.get("detail") or data.get("error") or str(resp.text)
    except (ValueError, AttributeError):
        return resp.text


def skip_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        [["⏭ Skip"], ["❌ Cancel"]],
        resize_keyboard=True,
        one_time_keyboard=True
    )


def confirm_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        [["✅ Confirm & Save"], ["❌ Cancel"]],
        resize_keyboard=True,
        one_time_keyboard=True
    )


def owner_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("➕ Add Beat", callback_data="owner_add")],
        [InlineKeyboardButton("📋 List Beats", callback_data="owner_list")],
        [InlineKeyboardButton("🗑 Remove Beat", callback_data="owner_remove")],
    ])


# ---------- /start ----------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    first_name = user.first_name or "there"
    
    # Main store button
    keyboard = [[
        InlineKeyboardButton(
            "🎵 Browse Beats",
            web_app=WebAppInfo(url=PUBLIC_WEBAPP_URL),
        )
    ]]
    
    # owner button for the shop owner
    if is_owner(user.id):
        keyboard.append([
            InlineKeyboardButton("⚙️ Owner", callback_data="owner_panel")
        ])
    
    welcome_text = f"""🔴 *{md_escape(SHOP_NAME)}*

Hey {first_name}! Browse beats, pick a license and get the files with a license summary right here. This is a demo, checkout is free.

Tap below to open the store."""
    
    await update.message.reply_text(
        welcome_text,
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


# ---------- /help ----------

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    
    # Help is now button-based
    keyboard = [[
        InlineKeyboardButton(
            "🎵 Open Store",
            web_app=WebAppInfo(url=PUBLIC_WEBAPP_URL),
        )
    ]]
    
    if is_owner(user.id):
        keyboard.append([
            InlineKeyboardButton("⚙️ Owner Panel", callback_data="owner_panel")
        ])
    
    help_text = f"""🔴 *{md_escape(SHOP_NAME)} Help*

Browse beats and pick a license. Demo checkout is free: files and a license summary arrive in this chat."""
    if SUPPORT_CONTACT:
        help_text += f"\n\nNeed support? Contact {md_escape(SUPPORT_CONTACT)}"
    
    await update.message.reply_text(
        help_text,
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


# ---------- /catalog ----------

async def catalog_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [[
        InlineKeyboardButton(
            "🎵 Browse Beats",
            web_app=WebAppInfo(url=PUBLIC_WEBAPP_URL),
        )
    ]]
    
    await update.message.reply_text(
        "Tap to browse available beats:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


# ---------- Owner Panel ----------

async def owner_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show the owner panel from a command or a callback."""
    user = update.effective_user
    
    if not is_owner(user.id):
        text = "❌ You don't have owner access."
        if update.callback_query:
            await update.callback_query.answer(text, show_alert=True)
        else:
            await update.message.reply_text(text)
        return
    
    panel_text = """⚙️ *Owner Panel*

Manage your beat catalog:"""
    
    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.message.edit_text(
            panel_text,
            parse_mode="Markdown",
            reply_markup=owner_menu_keyboard(),
        )
    else:
        await update.message.reply_text(
            panel_text,
            parse_mode="Markdown",
            reply_markup=owner_menu_keyboard(),
        )


async def send_owner_panel_new(message, user):
    """Send the owner panel as a new message (for back navigation)."""
    if not is_owner(user.id):
        return
    
    panel_text = """⚙️ *Owner Panel*

Manage your beat catalog:"""
    
    await message.reply_text(
        panel_text,
        parse_mode="Markdown",
        reply_markup=owner_menu_keyboard(),
    )


async def owner_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle owner panel button callbacks (non-conversation callbacks only)."""
    query = update.callback_query
    user = query.from_user
    
    if not is_owner(user.id):
        await query.answer("❌ Not authorized", show_alert=True)
        return
    
    await query.answer()
    
    if query.data == "owner_panel":
        await owner_panel(update, context)
    elif query.data == "owner_list":
        await list_beats_inline(update, context)
    elif query.data == "owner_back":
        # Send new message instead of editing (go back behavior)
        await send_owner_panel_new(query.message, user)


async def list_beats_inline(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """List all beats (inline from the owner panel)."""
    try:
        resp = await asyncio.to_thread(requests.get, API_BEATS, timeout=20)
        if resp.status_code >= 400:
            await update.callback_query.message.reply_text(
                f"❌ Failed to load beats: {_get_json_error(resp)}"
            )
            return
        
        beats = resp.json()
        if not beats:
            await update.callback_query.message.reply_text(
                "📭 No beats in catalog yet.\n\nUse /addbeat to add your first beat!"
            )
            return
        
        text = "📋 *Beat Catalog*\n━━━━━━━━━━━━━━━━━━━━━\n\n"
        
        for b in beats:
            bid = b.get("id")
            title = b.get("title", "Untitled")
            genre = b.get("genre", "-")
            bpm = b.get("bpm", "-")
            price_mp3 = b.get("price_mp3", 20)
            
            # File status indicators
            has_mp3 = "✅" if b.get("mp3_license_file_id") else "❌"
            has_wav = "✅" if b.get("wav_license_file_id") else "❌"
            has_exc = "✅" if b.get("exclusive_license_file_id") else "❌"
            
            text += f"*{title}*  `[ID: {bid}]`\n"
            text += f"├ Genre: {genre} | BPM: {bpm}\n"
            text += f"├ MP3: ${price_mp3}\n"
            text += f"└ Files: MP3{has_mp3} WAV{has_wav} EXC{has_exc}\n\n"
        
        keyboard = [[InlineKeyboardButton("⬅️ Back", callback_data="owner_back")]]
        
        await update.callback_query.message.edit_text(
            text,
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        
    except Exception as e:
        logger.exception("Error fetching beats")
        await update.callback_query.message.reply_text(f"❌ Error: {e}")


# ---------- /listbeats command ----------

async def listbeats_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """List all beats via command."""
    user = update.effective_user
    
    if not is_owner(user.id):
        await update.message.reply_text("❌ Owner only command.")
        return
    
    await update.message.reply_text("⏳ Loading beats...")
    
    try:
        resp = await asyncio.to_thread(requests.get, API_BEATS, timeout=20)
        if resp.status_code >= 400:
            await update.message.reply_text(f"❌ Error: {_get_json_error(resp)}")
            return
        
        beats = resp.json()
        if not beats:
            await update.message.reply_text("📭 No beats found.")
            return
        
        text = "📋 *All Beats*\n━━━━━━━━━━━━━━━━━━━━━\n\n"
        
        for b in beats:
            bid = b.get("id")
            title = b.get("title", "Untitled")
            genre = b.get("genre") or "-"
            bpm = b.get("bpm") or "-"
            
            has_mp3 = "✅" if b.get("mp3_license_file_id") else "❌"
            has_wav = "✅" if b.get("wav_license_file_id") else "❌"
            has_exc = "✅" if b.get("exclusive_license_file_id") else "❌"
            
            text += f"`{bid}` │ *{title}*\n"
            text += f"    {genre} • {bpm} BPM\n"
            text += f"    Files: {has_mp3}MP3 {has_wav}WAV {has_exc}EXC\n\n"
        
        await update.message.reply_text(text, parse_mode="Markdown")
        
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {e}")


# ---------- /addbeat flow ----------

async def addbeat_start_from_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Start addbeat flow from inline button callback."""
    query = update.callback_query
    user = query.from_user
    
    if not is_owner(user.id):
        return ConversationHandler.END
    
    context.user_data.clear()
    context.user_data["step"] = 1
    
    await query.message.reply_text(
        """
➕ *Add New Beat*
━━━━━━━━━━━━━━━━━━━━━

*Step 1/13 — Beat Title*

Send the name of your beat.

Example: `Dark Trap Banger`
""",
        parse_mode="Markdown",
        reply_markup=ReplyKeyboardMarkup(
            [["❌ Cancel"]],
            resize_keyboard=True
        ),
    )
    return ADD_TITLE


async def addbeat_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not is_owner(user.id):
        await update.message.reply_text("❌ Owner only command.")
        return ConversationHandler.END
    
    context.user_data.clear()
    context.user_data["step"] = 1
    
    await update.message.reply_text(
        """
➕ *Add New Beat*
━━━━━━━━━━━━━━━━━━━━━

*Step 1/13 — Beat Title*

Send the name of your beat.

Example: `Dark Trap Banger`
""",
        parse_mode="Markdown",
        reply_markup=ReplyKeyboardMarkup(
            [["❌ Cancel"]],
            resize_keyboard=True
        ),
    )
    return ADD_TITLE


async def addbeat_title(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message.text == "❌ Cancel":
        return await cancel(update, context)
    
    context.user_data["title"] = update.message.text.strip()
    
    await update.message.reply_text(
        """
*Step 2/13 — Genre*

What genre is this beat?

Examples: `trap`, `drill`, `rnb`, `club`
""",
        parse_mode="Markdown",
        reply_markup=skip_keyboard(),
    )
    return ADD_GENRE


async def addbeat_genre(update: Update, context: ContextTypes.DEFAULT_TYPE):
    txt = update.message.text.strip()
    if txt == "❌ Cancel":
        return await cancel(update, context)
    
    context.user_data["genre"] = None if txt == "⏭ Skip" else txt
    
    await update.message.reply_text(
        """
*Step 3/13 — Mood*

What's the mood/vibe?

Examples: `dark`, `sad`, `aggressive`, `chill`
""",
        parse_mode="Markdown",
        reply_markup=skip_keyboard(),
    )
    return ADD_MOOD


async def addbeat_mood(update: Update, context: ContextTypes.DEFAULT_TYPE):
    txt = update.message.text.strip()
    if txt == "❌ Cancel":
        return await cancel(update, context)
    
    context.user_data["mood"] = None if txt == "⏭ Skip" else txt
    
    await update.message.reply_text(
        """
*Step 4/13 — Key/Tone*

What key is this beat in?

Examples: `Am`, `C#m`, `Fm`, `Gmaj`
""",
        parse_mode="Markdown",
        reply_markup=skip_keyboard(),
    )
    return ADD_KEY


async def addbeat_key(update: Update, context: ContextTypes.DEFAULT_TYPE):
    txt = update.message.text.strip()
    if txt == "❌ Cancel":
        return await cancel(update, context)
    
    context.user_data["key"] = None if txt == "⏭ Skip" else txt
    
    await update.message.reply_text(
        """
*Step 5/13 — BPM*

What's the tempo?

Send a number like `140` or `88`
""",
        parse_mode="Markdown",
        reply_markup=skip_keyboard(),
    )
    return ADD_BPM


async def addbeat_bpm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    txt = update.message.text.strip()
    if txt == "❌ Cancel":
        return await cancel(update, context)
    
    if txt == "⏭ Skip":
        context.user_data["bpm"] = None
    else:
        try:
            context.user_data["bpm"] = int(txt)
        except ValueError:
            await update.message.reply_text(
                "⚠️ Please send a number (e.g. `140`) or tap *⏭ Skip*",
                parse_mode="Markdown",
                reply_markup=skip_keyboard(),
            )
            return ADD_BPM
    
    await update.message.reply_text(
        """
*Step 6/13 — MP3 License Price*

How much for the MP3 lease?

Default: `$20`
""",
        parse_mode="Markdown",
        reply_markup=ReplyKeyboardMarkup(
            [["$20 (default)"], ["⏭ Skip"], ["❌ Cancel"]],
            resize_keyboard=True
        ),
    )
    return ADD_PRICE_MP3


async def addbeat_price_mp3(update: Update, context: ContextTypes.DEFAULT_TYPE):
    txt = update.message.text.strip()
    if txt == "❌ Cancel":
        return await cancel(update, context)
    
    if txt in ["⏭ Skip", "$20 (default)"]:
        context.user_data["price_mp3"] = 20
    else:
        try:
            price = float(txt.replace("$", ""))
            context.user_data["price_mp3"] = price
        except ValueError:
            await update.message.reply_text("⚠️ Enter a valid price (number).")
            return ADD_PRICE_MP3
    
    await update.message.reply_text(
        """
*Step 7/13 — WAV + Stems Price*

How much for WAV + Stems lease?

Default: `$50`
""",
        parse_mode="Markdown",
        reply_markup=ReplyKeyboardMarkup(
            [["$50 (default)"], ["⏭ Skip"], ["❌ Cancel"]],
            resize_keyboard=True
        ),
    )
    return ADD_PRICE_WAV


async def addbeat_price_wav(update: Update, context: ContextTypes.DEFAULT_TYPE):
    txt = update.message.text.strip()
    if txt == "❌ Cancel":
        return await cancel(update, context)
    
    if txt in ["⏭ Skip", "$50 (default)"]:
        context.user_data["price_wav"] = 50
    else:
        try:
            price = float(txt.replace("$", ""))
            context.user_data["price_wav"] = price
        except ValueError:
            await update.message.reply_text("⚠️ Enter a valid price (number).")
            return ADD_PRICE_WAV
    
    await update.message.reply_text(
        """
*Step 8/13 — Exclusive Price*

How much for Exclusive rights?

Default: `$150`
""",
        parse_mode="Markdown",
        reply_markup=ReplyKeyboardMarkup(
            [["$150 (default)"], ["⏭ Skip"], ["❌ Cancel"]],
            resize_keyboard=True
        ),
    )
    return ADD_PRICE_EXCLUSIVE


async def addbeat_price_exclusive(update: Update, context: ContextTypes.DEFAULT_TYPE):
    txt = update.message.text.strip()
    if txt == "❌ Cancel":
        return await cancel(update, context)
    
    if txt in ["⏭ Skip", "$150 (default)"]:
        context.user_data["price_exclusive"] = 150
    else:
        try:
            price = float(txt.replace("$", ""))
            context.user_data["price_exclusive"] = price
        except ValueError:
            await update.message.reply_text("⚠️ Enter a valid price (number).")
            return ADD_PRICE_EXCLUSIVE
    
    await update.message.reply_text(
        """
*Step 9/13 — Cover Image*

Send the *cover art* for this beat.

📸 Send as photo or image file.
""",
        parse_mode="Markdown",
        reply_markup=ReplyKeyboardMarkup(
            [["❌ Cancel"]],
            resize_keyboard=True
        ),
    )
    return ADD_COVER


async def addbeat_cover(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    
    if msg.text == "❌ Cancel":
        return await cancel(update, context)
    
    file_id: str | None = None
    if msg.photo:
        file_id = msg.photo[-1].file_id
    elif msg.document and msg.document.mime_type and msg.document.mime_type.startswith("image"):
        file_id = msg.document.file_id
    
    if not file_id:
        await update.message.reply_text(
            "⚠️ Please send an *image* (photo or image file).",
            parse_mode="Markdown",
        )
        return ADD_COVER
    
    context.user_data["cover_file_id"] = file_id
    
    await update.message.reply_text(
        """
*Step 10/13 — Preview Audio*

Send the *preview snippet* (tagged version).

🎵 This is what customers will hear in the store.
""",
        parse_mode="Markdown",
        reply_markup=ReplyKeyboardMarkup(
            [["❌ Cancel"]],
            resize_keyboard=True
        ),
    )
    return ADD_PREVIEW


async def addbeat_preview(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    
    if msg.text == "❌ Cancel":
        return await cancel(update, context)
    
    file_id: str | None = None
    if msg.audio:
        file_id = msg.audio.file_id
    elif msg.voice:
        file_id = msg.voice.file_id
    elif msg.document:
        file_id = msg.document.file_id
    
    if not file_id:
        await update.message.reply_text(
            "⚠️ Send an *audio file* (mp3, voice, or document).",
            parse_mode="Markdown",
        )
        return ADD_PREVIEW
    
    context.user_data["preview_file_id"] = file_id
    
    await update.message.reply_text(
        """
*Step 11/13 — MP3 License File*

Send the *FULL MP3* file that customers receive when they buy the MP3 license.

📁 Send as document for best quality.
""",
        parse_mode="Markdown",
        reply_markup=skip_keyboard(),
    )
    return ADD_FILE_MP3


async def addbeat_file_mp3(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    txt = msg.text.strip() if msg.text else ""
    
    if txt == "❌ Cancel":
        return await cancel(update, context)
    
    if txt == "⏭ Skip":
        context.user_data["mp3_license_file_id"] = None
    else:
        file_id: str | None = None
        if msg.document:
            file_id = msg.document.file_id
        elif msg.audio:
            file_id = msg.audio.file_id
        
        if not file_id:
            await update.message.reply_text(
                "⚠️ Send an *audio/document* file or tap *⏭ Skip*.",
                parse_mode="Markdown",
                reply_markup=skip_keyboard(),
            )
            return ADD_FILE_MP3
        
        context.user_data["mp3_license_file_id"] = file_id
    
    await update.message.reply_text(
        """
*Step 12/13 — WAV + Stems File*

Send the *ZIP file* containing WAV and stems for the WAV license.

📦 Usually a .zip with all trackouts.
""",
        parse_mode="Markdown",
        reply_markup=skip_keyboard(),
    )
    return ADD_FILE_WAV


async def addbeat_file_wav(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    txt = msg.text.strip() if msg.text else ""
    
    if txt == "❌ Cancel":
        return await cancel(update, context)
    
    if txt == "⏭ Skip":
        context.user_data["wav_license_file_id"] = None
    else:
        file_id: str | None = None
        if msg.document:
            file_id = msg.document.file_id
        
        if not file_id:
            await update.message.reply_text(
                "⚠️ Send a *document/ZIP* file or tap *⏭ Skip*.",
                parse_mode="Markdown",
                reply_markup=skip_keyboard(),
            )
            return ADD_FILE_WAV
        
        context.user_data["wav_license_file_id"] = file_id
    
    await update.message.reply_text(
        """
*Step 13/13 — Exclusive Package*

Send the *complete package* for Exclusive buyers.

📦 Usually includes WAV, stems, and project file (FLP/ALS).
""",
        parse_mode="Markdown",
        reply_markup=skip_keyboard(),
    )
    return ADD_FILE_EXCLUSIVE


async def addbeat_file_exclusive(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    txt = msg.text.strip() if msg.text else ""
    
    if txt == "❌ Cancel":
        return await cancel(update, context)
    
    if txt == "⏭ Skip":
        context.user_data["exclusive_license_file_id"] = None
    else:
        file_id: str | None = None
        if msg.document:
            file_id = msg.document.file_id
        
        if not file_id:
            await update.message.reply_text(
                "⚠️ Send a *document/ZIP* file or tap *⏭ Skip*.",
                parse_mode="Markdown",
                reply_markup=skip_keyboard(),
            )
            return ADD_FILE_EXCLUSIVE
        
        context.user_data["exclusive_license_file_id"] = file_id
    
    # Show summary
    d = context.user_data
    
    summary = f"""
📋 *Beat Summary*
━━━━━━━━━━━━━━━━━━━━━

*Title:* {d.get('title', '-')}
*Genre:* {d.get('genre') or '-'}
*Mood:* {d.get('mood') or '-'}
*Key:* {d.get('key') or '-'}
*BPM:* {d.get('bpm') or '-'}

*Prices:*
├ MP3: ${d.get('price_mp3', 20)}
├ WAV: ${d.get('price_wav', 50)}
└ Exclusive: ${d.get('price_exclusive', 150)}

*Files:*
├ Cover: {'✅' if d.get('cover_file_id') else '❌'}
├ Preview: {'✅' if d.get('preview_file_id') else '❌'}
├ MP3 File: {'✅' if d.get('mp3_license_file_id') else '❌'}
├ WAV/Stems: {'✅' if d.get('wav_license_file_id') else '❌'}
└ Exclusive: {'✅' if d.get('exclusive_license_file_id') else '❌'}

━━━━━━━━━━━━━━━━━━━━━
*Confirm to save this beat?*
"""
    
    await update.message.reply_text(
        summary,
        parse_mode="Markdown",
        reply_markup=confirm_keyboard(),
    )
    return ADD_CONFIRM


async def addbeat_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    txt = update.message.text.strip()
    
    if txt == "❌ Cancel":
        return await cancel(update, context)
    
    if txt != "✅ Confirm & Save":
        await update.message.reply_text(
            "Tap *✅ Confirm & Save* or *❌ Cancel*",
            parse_mode="Markdown",
            reply_markup=confirm_keyboard(),
        )
        return ADD_CONFIRM
    
    await update.message.reply_text(
        "⏳ Saving beat to database...",
        reply_markup=ReplyKeyboardRemove(),
    )
    
    d = context.user_data
    data = {
        "title": d.get("title"),
        "genre": d.get("genre"),
        "mood": d.get("mood"),
        "key": d.get("key"),
        "bpm": d.get("bpm"),
        "cover_file_id": d.get("cover_file_id"),
        "preview_file_id": d.get("preview_file_id"),
        "mp3_license_file_id": d.get("mp3_license_file_id"),
        "wav_license_file_id": d.get("wav_license_file_id"),
        "exclusive_license_file_id": d.get("exclusive_license_file_id"),
        "price_mp3": d.get("price_mp3", 20),
        "price_wav": d.get("price_wav", 50),
        "price_exclusive": d.get("price_exclusive", 150),
    }
    
    try:
        resp = await asyncio.to_thread(requests.post, API_BEATS, json=data, headers=OWNER_HEADERS, timeout=20)
        if resp.status_code >= 400:
            await update.message.reply_text(f"❌ Error: {_get_json_error(resp)}")
            return ConversationHandler.END
        
        body = resp.json()
        beat_id = body.get("id")
        
        success_text = f"""
✅ *Beat Added Successfully!*
━━━━━━━━━━━━━━━━━━━━━

*{d.get('title')}*
ID: `{beat_id}`

The beat is now live in your store!
"""
        
        keyboard = [[
            InlineKeyboardButton(
                "🎵 View Store",
                web_app=WebAppInfo(url=PUBLIC_WEBAPP_URL),
            )
        ]]
        
        await update.message.reply_text(
            success_text,
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        
    except Exception as e:
        logger.exception("Error saving beat")
        await update.message.reply_text(f"❌ Error: {e}")
    
    context.user_data.clear()
    return ConversationHandler.END


# ---------- /removebeat ----------

async def removebeat_start_from_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Start removebeat flow from inline button callback."""
    query = update.callback_query
    user = query.from_user
    
    if not is_owner(user.id):
        return ConversationHandler.END
    
    await query.message.reply_text("⏳ Loading beats...")
    
    try:
        resp = await asyncio.to_thread(requests.get, API_BEATS, timeout=20)
        if resp.status_code >= 400:
            await query.message.reply_text(f"❌ Error: {_get_json_error(resp)}")
            return ConversationHandler.END
        
        beats = resp.json()
        if not beats:
            await query.message.reply_text("📭 No beats to remove.")
            return ConversationHandler.END
        
        text = "🗑 *Remove Beat*\n━━━━━━━━━━━━━━━━━━━━━\n\n"
        
        for b in beats:
            text += f"`{b.get('id')}` — {b.get('title', 'Untitled')}\n"
        
        text += "\n*Send the ID* of the beat to delete:"
        
        await query.message.reply_text(
            text,
            parse_mode="Markdown",
            reply_markup=ReplyKeyboardMarkup(
                [["❌ Cancel"]],
                resize_keyboard=True
            ),
        )
        return REMOVE_SELECT
        
    except Exception as e:
        await query.message.reply_text(f"❌ Error: {e}")
        return ConversationHandler.END


async def removebeat_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not is_owner(user.id):
        await update.message.reply_text("❌ Owner only command.")
        return ConversationHandler.END
    
    await update.message.reply_text("⏳ Loading beats...")
    
    try:
        resp = await asyncio.to_thread(requests.get, API_BEATS, timeout=20)
        if resp.status_code >= 400:
            await update.message.reply_text(f"❌ Error: {_get_json_error(resp)}")
            return ConversationHandler.END
        
        beats = resp.json()
        if not beats:
            await update.message.reply_text("📭 No beats to remove.")
            return ConversationHandler.END
        
        text = "🗑 *Remove Beat*\n━━━━━━━━━━━━━━━━━━━━━\n\n"
        
        for b in beats:
            text += f"`{b.get('id')}` — {b.get('title', 'Untitled')}\n"
        
        text += "\n*Send the ID* of the beat to delete:"
        
        await update.message.reply_text(
            text,
            parse_mode="Markdown",
            reply_markup=ReplyKeyboardMarkup(
                [["❌ Cancel"]],
                resize_keyboard=True
            ),
        )
        return REMOVE_SELECT
        
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {e}")
        return ConversationHandler.END


async def removebeat_select(update: Update, context: ContextTypes.DEFAULT_TYPE):
    txt = update.message.text.strip()
    
    if txt == "❌ Cancel":
        return await cancel(update, context)
    
    await update.message.reply_text(f"⏳ Removing beat `{txt}`...", parse_mode="Markdown")
    
    try:
        url = f"{API_BEATS}/{txt}"
        resp = await asyncio.to_thread(requests.delete, url, headers=OWNER_HEADERS, timeout=20)
        
        if resp.status_code == 404:
            await update.message.reply_text(
                "❌ Beat not found. Check the ID and try again.",
                reply_markup=ReplyKeyboardRemove(),
            )
            return ConversationHandler.END
        
        if resp.status_code >= 400:
            await update.message.reply_text(
                f"❌ Error: {_get_json_error(resp)}",
                reply_markup=ReplyKeyboardRemove(),
            )
            return ConversationHandler.END
        
        await update.message.reply_text(
            "✅ Beat removed successfully!",
            reply_markup=ReplyKeyboardRemove(),
        )
        
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {e}")
    
    return ConversationHandler.END


# ---------- /cancel ----------

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    
    await update.message.reply_text(
        "❌ Operation cancelled.",
        reply_markup=ReplyKeyboardRemove(),
    )
    context.user_data.clear()
    
    # back to the owner panel
    if is_owner(user.id):
        await send_owner_panel_new(update.message, user)
    
    return ConversationHandler.END


# ---------- Main ----------

def main():
    # Delete existing webhook
    try:
        delete_url = f"https://api.telegram.org/bot{BOT_TOKEN}/deleteWebhook"
        requests.post(delete_url, json={"drop_pending_updates": True}, timeout=10)
        logger.info("Webhook cleared")
    except Exception as e:
        logger.warning(f"Webhook clear failed: {e}")
    
    app = ApplicationBuilder().token(BOT_TOKEN).build()
    
    # Commands
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("catalog", catalog_command))
    app.add_handler(CommandHandler(["owner", "admin"], owner_panel))
    app.add_handler(CommandHandler("listbeats", listbeats_command))
    
    # Owner callbacks (excluding add/remove which are handled by ConversationHandlers)
    app.add_handler(CallbackQueryHandler(owner_callback, pattern="^owner_(panel|list|back)$"))
    
    # Add beat conversation (supports both command and inline button)
    addbeat_conv = ConversationHandler(
        entry_points=[
            CommandHandler("addbeat", addbeat_start),
            CallbackQueryHandler(addbeat_start_from_callback, pattern="^owner_add$"),
        ],
        states={
            ADD_TITLE: [MessageHandler(filters.TEXT & ~filters.COMMAND, addbeat_title)],
            ADD_GENRE: [MessageHandler(filters.TEXT & ~filters.COMMAND, addbeat_genre)],
            ADD_MOOD: [MessageHandler(filters.TEXT & ~filters.COMMAND, addbeat_mood)],
            ADD_KEY: [MessageHandler(filters.TEXT & ~filters.COMMAND, addbeat_key)],
            ADD_BPM: [MessageHandler(filters.TEXT & ~filters.COMMAND, addbeat_bpm)],
            ADD_PRICE_MP3: [MessageHandler(filters.TEXT & ~filters.COMMAND, addbeat_price_mp3)],
            ADD_PRICE_WAV: [MessageHandler(filters.TEXT & ~filters.COMMAND, addbeat_price_wav)],
            ADD_PRICE_EXCLUSIVE: [MessageHandler(filters.TEXT & ~filters.COMMAND, addbeat_price_exclusive)],
            ADD_COVER: [MessageHandler(~filters.COMMAND, addbeat_cover)],
            ADD_PREVIEW: [MessageHandler(~filters.COMMAND, addbeat_preview)],
            ADD_FILE_MP3: [MessageHandler(~filters.COMMAND, addbeat_file_mp3)],
            ADD_FILE_WAV: [MessageHandler(~filters.COMMAND, addbeat_file_wav)],
            ADD_FILE_EXCLUSIVE: [MessageHandler(~filters.COMMAND, addbeat_file_exclusive)],
            ADD_CONFIRM: [MessageHandler(filters.TEXT & ~filters.COMMAND, addbeat_confirm)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )
    app.add_handler(addbeat_conv)
    
    # Remove beat conversation (supports both command and inline button)
    removebeat_conv = ConversationHandler(
        entry_points=[
            CommandHandler("removebeat", removebeat_start),
            CallbackQueryHandler(removebeat_start_from_callback, pattern="^owner_remove$"),
        ],
        states={
            REMOVE_SELECT: [MessageHandler(filters.TEXT & ~filters.COMMAND, removebeat_select)]
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )
    app.add_handler(removebeat_conv)
    
    # Generic cancel
    app.add_handler(CommandHandler("cancel", cancel))
    
    logger.info("🤖 Bot starting...")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
