import html
import json
import sys
import traceback
import uuid
from collections.abc import Generator
from datetime import datetime, timezone
from pathlib import Path

import requests

# Import all config values
from config import (
    BOT_TOKEN,
    CHANNEL_URL,
    DB_PATH,
    OWNER_API_KEY,
    OWNER_IDS,
    PRODUCER_NAME,
    REQUIRE_INIT_DATA,
    SHOP_NAME,
    SUPPORT_CONTACT,
    support_link,
)
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fpdf import FPDF
from pydantic import BaseModel
from security import owner_key_ok, verify_init_data
from sqlalchemy import Column, Float, Integer, String, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, declarative_base, sessionmaker
from starlette.concurrency import run_in_threadpool

# ---------- Paths / DB ----------

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
INDEX_FILE = BASE_DIR / "index.html"

DATABASE_URL = f"sqlite:///{DB_PATH}"

from sqlalchemy.pool import NullPool

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=NullPool,  # no pooling: avoids SQLite lock contention between workers
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

Base = declarative_base()

TELEGRAM_API = f"https://api.telegram.org/bot{BOT_TOKEN}"
TELEGRAM_FILE_API = f"https://api.telegram.org/file/bot{BOT_TOKEN}"


# ---------- Models ----------


class Beat(Base):
    __tablename__ = "beats"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    genre = Column(String, nullable=True)
    mood = Column(String, nullable=True)
    key = Column(String, nullable=True)  # tone
    bpm = Column(Integer, nullable=True)

    cover_file_id = Column(String, nullable=True)
    preview_file_id = Column(String, nullable=True)

    price_mp3 = Column(Float, nullable=True)
    price_wav = Column(Float, nullable=True)
    price_exclusive = Column(Float, nullable=True)

    # License delivery files for each license type (Telegram file_ids)
    mp3_license_file_id = Column(String, nullable=True)
    wav_license_file_id = Column(String, nullable=True)
    exclusive_license_file_id = Column(String, nullable=True)


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    beat_id = Column(Integer, nullable=False)
    license_type = Column(String, nullable=False)
    buyer_id = Column(Integer, nullable=True)
    buyer_username = Column(String, nullable=True)
    price = Column(Float, nullable=False)


class PendingOrder(Base):
    """Temporary storage for checkout data before payment confirmation."""
    __tablename__ = "pending_orders"

    id = Column(Integer, primary_key=True, index=True)
    order_key = Column(String, unique=True, index=True, nullable=False)  # unique key for lookup
    payload_json = Column(String, nullable=False)  # full CheckoutPayload as JSON
    payment_method = Column(String, nullable=False)  # "demo" here; a provider name in production
    created_at = Column(String, nullable=False)  # ISO timestamp
    status = Column(String, default="pending")  # pending, completed, failed


Base.metadata.create_all(bind=engine)

# ---------- Schemas ----------


class BeatCreate(BaseModel):
    title: str
    genre: str | None = None
    mood: str | None = None
    key: str | None = None
    bpm: int | None = None

    cover_file_id: str | None = None
    preview_file_id: str | None = None

    price_mp3: float | None = 20
    price_wav: float | None = 50
    price_exclusive: float | None = 150

    # license delivery files (Telegram file_ids)
    mp3_license_file_id: str | None = None
    wav_license_file_id: str | None = None
    exclusive_license_file_id: str | None = None


class BeatOut(BaseModel):
    id: int
    title: str
    genre: str | None
    mood: str | None
    key: str | None
    bpm: int | None
    cover_file_id: str | None
    preview_file_id: str | None
    price_mp3: float | None
    price_wav: float | None
    price_exclusive: float | None
    mp3_license_file_id: str | None
    wav_license_file_id: str | None
    exclusive_license_file_id: str | None

    class Config:
        from_attributes = True


class BeatPublic(BaseModel):
    """What anyone may see. License file ids are the product, so they stay server-side."""
    id: int
    title: str
    genre: str | None
    mood: str | None
    key: str | None
    bpm: int | None
    cover_file_id: str | None
    preview_file_id: str | None
    price_mp3: float | None
    price_wav: float | None
    price_exclusive: float | None

    class Config:
        from_attributes = True


class OrderCreate(BaseModel):
    beat_id: int
    license_type: str
    buyer_id: int | None = None
    buyer_username: str | None = None
    price: float


# checkout payload sent by app.js (buildCheckoutPayload)
class CheckoutItem(BaseModel):
    beat_id: int
    title: str
    license_type: str
    license_label: str
    price: float


class CheckoutBuyer(BaseModel):
    id: int
    username: str | None = None
    first_name: str | None = None
    last_name: str | None = None


class CheckoutPayload(BaseModel):
    buyer: CheckoutBuyer
    items: list[CheckoutItem]
    total: float
    init_data: str | None = None  # Telegram.WebApp.initData, signed by Telegram


# ---------- FastAPI app ----------

app = FastAPI(title=f"{SHOP_NAME} web app")

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


# ---------- Security helpers ----------

def require_owner(x_owner_key: str | None) -> None:
    if not owner_key_ok(x_owner_key, OWNER_API_KEY):
        raise HTTPException(status_code=401, detail="owner key required")


def support_line(prefix: str = "Questions? Contact") -> str:
    """'Questions? Contact @handle' or an empty string when no support contact is set."""
    return f"{prefix} {SUPPORT_CONTACT}" if SUPPORT_CONTACT else ""


LICENSE_PRICE = {"mp3": "price_mp3", "wav": "price_wav", "exclusive": "price_exclusive"}


def prepare_checkout(payload: CheckoutPayload) -> CheckoutPayload:
    """Never trust the cart from the browser.

    The buyer comes from Telegram's signed initData, and every price comes from the
    database. The client's own prices and total are ignored.
    """
    if not payload.items:
        raise HTTPException(status_code=400, detail="Cart is empty")

    buyer = payload.buyer
    if REQUIRE_INIT_DATA:
        user = verify_init_data(payload.init_data or "", BOT_TOKEN)
        if not user:
            raise HTTPException(status_code=401, detail="Open the shop from Telegram")
        buyer = CheckoutBuyer(id=user["id"], username=user.get("username"),
                              first_name=user.get("first_name"), last_name=user.get("last_name"))

    items: list[CheckoutItem] = []
    with SessionLocal() as db:
        for item in payload.items:
            field = LICENSE_PRICE.get(item.license_type)
            beat = db.query(Beat).filter(Beat.id == item.beat_id).first()
            price = getattr(beat, field) if (beat and field) else None
            if not price or price <= 0:
                raise HTTPException(status_code=400, detail=f"Item not available: {item.title}")
            items.append(CheckoutItem(beat_id=beat.id, title=beat.title, license_type=item.license_type,
                                      license_label=item.license_label, price=float(price)))
    return CheckoutPayload(buyer=buyer, items=items, total=round(sum(i.price for i in items), 2))


def claim_order(order_key: str) -> CheckoutPayload | None:
    """Atomically move an order from pending to processing.

    Payment providers retry webhooks. Only the first delivery wins, so a buyer can
    never receive the same purchase twice.
    """
    with SessionLocal() as db:
        updated = (db.query(PendingOrder)
                   .filter(PendingOrder.order_key == order_key, PendingOrder.status == "pending")
                   .update({"status": "processing"}))
        db.commit()
        if not updated:
            return None
        pending = db.query(PendingOrder).filter(PendingOrder.order_key == order_key).first()
        return CheckoutPayload(**json.loads(pending.payload_json))


def finish_order(order_key: str, status: str) -> None:
    with SessionLocal() as db:
        db.query(PendingOrder).filter(PendingOrder.order_key == order_key).update({"status": status})
        db.commit()


# ---------- Helpers ----------


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_telegram_file_path(file_id: str) -> str:
    """Ask Telegram for file_path for given file_id."""
    resp = requests.get(
        f"{TELEGRAM_API}/getFile", params={"file_id": file_id}, timeout=10
    )
    if resp.status_code != 200:
        raise HTTPException(status_code=500, detail="Telegram getFile failed")

    data = resp.json()
    if not data.get("ok") or "result" not in data:
        raise HTTPException(status_code=500, detail="Telegram getFile failed")

    return data["result"]["file_path"]


def proxy_with_range(
    request: Request,
    file_url: str,
    force_audio: bool = False,
) -> StreamingResponse:
    """
    Proxy remote file (Telegram) with Range support for audio seeking.
    """
    range_header = request.headers.get("range")
    headers = {}
    if range_header:
        headers["Range"] = range_header

    r = requests.get(file_url, headers=headers, stream=True)

    status_code = r.status_code
    if status_code not in (200, 206):
        raise HTTPException(status_code=502, detail="Error fetching file from Telegram")

    content_length = r.headers.get("Content-Length")
    content_type = r.headers.get("Content-Type", "")

    if force_audio and not content_type.startswith("audio"):
        content_type = "audio/mpeg"

    def iter_stream():
        for chunk in r.iter_content(chunk_size=1024 * 64):
            if chunk:
                yield chunk

    response_headers = {
        "Accept-Ranges": "bytes",
    }
    if content_length:
        response_headers["Content-Length"] = content_length
    if r.headers.get("Content-Range"):
        response_headers["Content-Range"] = r.headers["Content-Range"]

    return StreamingResponse(
        iter_stream(),
        status_code=status_code,
        media_type=content_type,
        headers=response_headers,
    )


# ---------- PDF license (demo) ----------

# One line of terms per license type. The full agreement lives in the production version.
LICENSE_TERMS = {
    "mp3": ("MP3 lease", "MP3", "Non-exclusive. Streaming and one music video. No Content ID."),
    "wav": ("WAV lease", "WAV", "Non-exclusive. Streaming, videos and radio. No Content ID."),
    "exclusive": ("Exclusive rights", "WAV + stems", "Exclusive. Unlimited use, Content ID allowed."),
}


def generate_license_pdf(
    license_type: str,
    beat_title: str,
    buyer_username: str,
    price: float,
    effective_date: str | None = None,
) -> bytes:
    """A one-page license summary. Marked as a demo, so it is never mistaken for a real contract."""
    title, fmt, terms = LICENSE_TERMS.get(license_type, LICENSE_TERMS["mp3"])
    effective_date = effective_date or datetime.now(timezone.utc).strftime("%B %d, %Y")
    buyer = buyer_username if (buyer_username or "").startswith("@") else f"@{buyer_username or 'buyer'}"

    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 18)
    pdf.cell(0, 12, f"{title.upper()}: LICENSE SUMMARY", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "I", 10)
    pdf.set_text_color(180, 30, 30)
    pdf.cell(0, 8, "DEMO: generated by a portfolio project, not a legal document", align="C",
             new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 0, 0)
    pdf.ln(6)
    rows = [
        ("Date", effective_date),
        ("Producer", PRODUCER_NAME),
        ("Licensee", buyer),
        ("Beat", beat_title),
        ("Format", fmt),
        ("Price", f"${price:.2f}"),
        ("Terms", terms),
        ("Credit", f"Prod. by {PRODUCER_NAME}"),
    ]
    for label, value in rows:
        pdf.set_font("Helvetica", "B", 11)
        pdf.cell(35, 8, label, new_x="RIGHT")
        pdf.set_font("Helvetica", "", 11)
        pdf.multi_cell(0, 8, value, new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())


def send_license_pdf(chat_id: int, pdf_bytes: bytes, filename: str, caption: str = "") -> None:
    """
    Send a PDF file to Telegram chat.
    """
    try:
        files = {
            "document": (filename, pdf_bytes, "application/pdf")
        }
        data = {
            "chat_id": chat_id,
            "caption": caption,
            "parse_mode": "HTML",
        }
        resp = requests.post(
            f"{TELEGRAM_API}/sendDocument",
            data=data,
            files=files,
            timeout=30,
        )
        if resp.status_code != 200:
            print("sendDocument PDF error:", resp.text, file=sys.stderr)
    except requests.RequestException as e:
        print("sendDocument PDF exception:", e, file=sys.stderr)


def send_license_file(chat_id: int, file_id: str, caption: str = "") -> None:
    """
    Send one license file or archive to the buyer by Telegram file_id.
    """
    if not file_id:
        return

    try:
        resp = requests.post(
            f"{TELEGRAM_API}/sendDocument",
            json={
                "chat_id": chat_id,
                "document": file_id,
                "caption": caption,
                "parse_mode": "HTML",
            },
            timeout=15,
        )
        if resp.status_code != 200:
            print("sendDocument error:", resp.text, file=sys.stderr)
    except requests.RequestException as e:
        print("sendDocument exception:", e, file=sys.stderr)


def send_telegram_message(chat_id: int, text: str, parse_mode: str = "HTML") -> bool:
    """Send a text message to Telegram chat."""
    try:
        resp = requests.post(
            f"{TELEGRAM_API}/sendMessage",
            json={
                "chat_id": chat_id,
                "text": text,
                "parse_mode": parse_mode,
            },
            timeout=15,
        )
        return resp.status_code == 200
    except requests.RequestException as e:
        print(f"sendMessage exception: {e}", file=sys.stderr)
        return False


def notify_owners_of_purchase(payload: CheckoutPayload, payment_method: str = "Demo") -> None:
    """
    Send a sale report to every shop owner.
    """
    buyer_username = f"@{payload.buyer.username}" if payload.buyer.username else "—"
    buyer_name = payload.buyer.first_name or "Unknown"
    buyer_id = payload.buyer.id
    
    # Build items list
    items_lines = []
    for item in payload.items:
        items_lines.append(f"▸ <b>{item.title}</b>")
        items_lines.append(f"   {item.license_label} — ${item.price:.2f}")
    items_text = "\n".join(items_lines)
    
    owner_msg = f"""💰 <b>NEW SALE</b>
━━━━━━━━━━━━━━━━━━━━

👤 <b>Customer</b>
    Name: {buyer_name}
    Username: {buyer_username}
    ID: <code>{buyer_id}</code>

💳 <b>Payment</b>: {payment_method}
💵 <b>Total</b>: <code>${payload.total:.2f}</code>

🎵 <b>Purchased</b>:
{items_text}

━━━━━━━━━━━━━━━━━━━━
🕐 {datetime.now(timezone.utc).strftime("%d.%m.%Y %H:%M")}"""

    for owner_id in OWNER_IDS:
        try:
            send_telegram_message(owner_id, owner_msg)
            print(f"[Owner Notify] Sent to {owner_id}", file=sys.stderr)
        except Exception as e:
            print(f"[Owner Notify] Failed to notify owner {owner_id}: {e}", file=sys.stderr)


def deliver_purchase_to_user(payload: CheckoutPayload, payment_method: str = "Demo") -> None:
    """
    Complete purchase delivery:
    1. Notify the owners of the purchase
    2. Send thank you message
    3. Send beat files (MP3/WAV/STEMS based on license)
    4. Send auto-generated PDF License Agreement
    """
    # Notify the owners first
    notify_owners_of_purchase(payload, payment_method)
    
    db: Session = SessionLocal()
    try:
        chat_id = payload.buyer.id
        buyer_name = payload.buyer.first_name or payload.buyer.username or "there"
        buyer_username = payload.buyer.username or payload.buyer.first_name or "User"
        effective_date = datetime.now(timezone.utc).strftime("%B %d, %Y")
        
        # Build list of purchased items for thank you message
        items_list = []
        for item in payload.items:
            items_list.append(f"• {item.title} ({item.license_label})")
        items_text = "\n".join(items_list)
        
        # 1. Send thank you message first
        thank_you_msg = f"""🎉 <b>Thank you for your purchase, {buyer_name}!</b>

Your order has been confirmed and your files are ready.

<b>Order Summary:</b>
{items_text}

<b>Total:</b> ${payload.total:.2f}

Your files and license agreements are attached below. 👇

{support_line()}""".rstrip()
        
        send_telegram_message(chat_id, thank_you_msg)
        
        # Small delay to ensure message order
        import time
        time.sleep(0.5)

        # Process each purchased item
        for item in payload.items:
            beat = db.query(Beat).filter(Beat.id == item.beat_id).first()
            if not beat:
                print(f"[Delivery] Beat not found: {item.beat_id}", file=sys.stderr)
                continue

            # 2. Send the beat files (MP3/WAV/STEMS)
            file_id: str | None = None
            if item.license_type == "mp3":
                file_id = beat.mp3_license_file_id
            elif item.license_type == "wav":
                file_id = beat.wav_license_file_id
            elif item.license_type == "exclusive":
                file_id = beat.exclusive_license_file_id

            if file_id:
                caption = f"🎵 <b>{beat.title}</b>\n📋 {item.license_label}"
                send_license_file(chat_id, file_id, caption=caption)
            else:
                print(f"[Delivery] No file_id for {beat.title} ({item.license_type})", file=sys.stderr)
                # Notify user that file is missing
                send_telegram_message(
                    chat_id, 
                    f"⚠️ File for <b>{beat.title}</b> ({item.license_label}) is being prepared. "
                    + (f"Contact {SUPPORT_CONTACT} if you don't receive it within 24 hours."
                       if SUPPORT_CONTACT else "It will arrive within 24 hours.")
                )

            # 3. Generate and send PDF License Agreement
            try:
                pdf_bytes = generate_license_pdf(
                    license_type=item.license_type,
                    beat_title=beat.title,
                    buyer_username=buyer_username,
                    price=item.price,
                    effective_date=effective_date,
                )
                
                # Create safe filename
                safe_title = "".join(c for c in beat.title if c.isalnum() or c in (" ", "-", "_")).strip()
                safe_title = safe_title.replace(" ", "_")[:30]
                filename = f"License_{safe_title}_{item.license_type.upper()}.pdf"
                
                caption = f"📄 <b>License Agreement</b>\n{beat.title} — {item.license_label}"
                send_license_pdf(chat_id, pdf_bytes, filename, caption=caption)
                
                print(f"[Delivery] PDF sent for {beat.title}", file=sys.stderr)
                
            except Exception as e:
                print(f"[Delivery] PDF generation error for {beat.title}: {e}", file=sys.stderr)
                traceback.print_exc()

            # the demo keeps the catalogue intact, even after an exclusive

            # Small delay between items
            time.sleep(0.3)

    except Exception as e:
        print(f"[Delivery] Exception: {e}", file=sys.stderr)
        traceback.print_exc()
    finally:
        db.close()


def send_license_files_for_checkout(payload: CheckoutPayload) -> None:
    """
    Legacy function - redirects to new deliver_purchase_to_user
    """
    deliver_purchase_to_user(payload)


# ---------- Routes: Web UI & Beats API ----------


def public_config() -> dict:
    """Shop settings the Mini App needs; nothing secret."""
    return {
        "shop_name": SHOP_NAME,
        "producer_name": PRODUCER_NAME,
        "support_contact": SUPPORT_CONTACT,
        "support_url": support_link(),
        "channel_url": CHANNEL_URL,
        "demo": True,
    }


@app.get("/", response_class=HTMLResponse)
def index():
    if not INDEX_FILE.exists():
        raise HTTPException(status_code=500, detail="index.html not found")
    page = INDEX_FILE.read_text(encoding="utf-8")
    cfg = public_config()
    page = page.replace("{{SHOP_NAME}}", html.escape(cfg["shop_name"]))
    page = page.replace("{{PRODUCER_NAME}}", html.escape(cfg["producer_name"]))
    page = page.replace("{{SHOP_CONFIG}}", json.dumps(cfg).replace("</", "<\\/"))
    return page


@app.get("/api/config")
def get_config():
    return public_config()


@app.get("/health")
def health():
    """Liveness plus a real database round trip, so a broken DB shows up as unhealthy."""
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
    except SQLAlchemyError as e:
        return JSONResponse({"status": "error", "db": str(e)[:200]}, status_code=503)
    return {"status": "ok"}


@app.get("/api/beats", response_model=list[BeatPublic])
def list_beats():
    with SessionLocal() as db:
        return db.query(Beat).order_by(Beat.id.desc()).all()


@app.get("/api/beats/{beat_id}", response_model=BeatPublic)
def get_beat(beat_id: int):
    db = SessionLocal()
    beat = db.query(Beat).filter(Beat.id == beat_id).first()
    if not beat:
        raise HTTPException(status_code=404, detail="Beat not found")
    return beat


@app.post("/api/beats", response_model=BeatOut)
def create_beat(beat_in: BeatCreate, x_owner_key: str | None = Header(default=None)):
    require_owner(x_owner_key)
    db = SessionLocal()
    beat = Beat(
        title=beat_in.title,
        genre=beat_in.genre,
        mood=beat_in.mood,
        key=beat_in.key,
        bpm=beat_in.bpm,
        cover_file_id=beat_in.cover_file_id,
        preview_file_id=beat_in.preview_file_id,
        price_mp3=beat_in.price_mp3,
        price_wav=beat_in.price_wav,
        price_exclusive=beat_in.price_exclusive,
        mp3_license_file_id=beat_in.mp3_license_file_id,
        wav_license_file_id=beat_in.wav_license_file_id,
        exclusive_license_file_id=beat_in.exclusive_license_file_id,
    )
    db.add(beat)
    db.commit()
    db.refresh(beat)
    return beat


@app.delete("/api/beats/{identifier}")
def delete_beat(identifier: str, x_owner_key: str | None = Header(default=None)):
    """
    Delete beat by numeric ID or by title (case-insensitive).
    Used by /removebeat in the bot.
    """
    require_owner(x_owner_key)
    db = SessionLocal()

    if identifier.isdigit():
        beat = db.query(Beat).filter(Beat.id == int(identifier)).first()
    else:
        beat = db.query(Beat).filter(Beat.title.ilike(identifier)).first()

    if not beat:
        raise HTTPException(status_code=404, detail="Beat not found")

    deleted_id = beat.id
    deleted_title = beat.title

    db.delete(beat)
    db.commit()
    return {"status": "ok", "deleted_id": deleted_id, "title": deleted_title}


@app.post("/api/orders")
def create_order(order_in: OrderCreate, x_owner_key: str | None = Header(default=None)):
    """Manual order entry for the owner. Real purchases go through /api/checkout_*."""
    require_owner(x_owner_key)
    db = SessionLocal()
    order = Order(
        beat_id=order_in.beat_id,
        license_type=order_in.license_type,
        buyer_id=order_in.buyer_id,
        buyer_username=order_in.buyer_username,
        price=order_in.price,
    )
    db.add(order)
    db.commit()
    db.refresh(order)
    return {"status": "ok", "id": order.id}


# ---------- Media proxy from Telegram ----------


@app.get("/media/cover/{beat_id}")
def get_cover(beat_id: int, request: Request):
    db = SessionLocal()
    beat = db.query(Beat).filter(Beat.id == beat_id).first()
    if not beat or not beat.cover_file_id:
        raise HTTPException(status_code=404, detail="Cover not found")

    file_path = get_telegram_file_path(beat.cover_file_id)
    file_url = f"{TELEGRAM_FILE_API}/{file_path}"
    return proxy_with_range(request, file_url, force_audio=False)


@app.get("/media/preview/{beat_id}")
def get_preview(beat_id: int, request: Request):
    db = SessionLocal()
    beat = db.query(Beat).filter(Beat.id == beat_id).first()
    if not beat or not beat.preview_file_id:
        raise HTTPException(status_code=404, detail="Preview not found")

    file_path = get_telegram_file_path(beat.preview_file_id)
    file_url = f"{TELEGRAM_FILE_API}/{file_path}"
    return proxy_with_range(request, file_url, force_audio=True)


# ---------- Demo checkout ----------


@app.post("/api/checkout_demo")
async def checkout_demo(payload: CheckoutPayload):
    """Free checkout for the demo: same checks as a real one, then delivery right away.

    The production version creates a CryptoBot or NOWPayments invoice here and delivers
    from the payment webhook instead.
    """
    payload = prepare_checkout(payload)
    order_key = f"DEMO_{uuid.uuid4().hex[:16]}"
    with SessionLocal() as db:
        db.add(PendingOrder(order_key=order_key, payload_json=payload.json(), payment_method="demo",
                            created_at=datetime.now(timezone.utc).isoformat(), status="pending"))
        db.commit()
    await deliver(order_key, "Demo")
    return {"status": "ok", "order_key": order_key, "total": payload.total}


async def deliver(order_key: str, method: str) -> None:
    """Deliver an order once, even if it is triggered twice."""
    cp = claim_order(order_key)
    if cp is None:
        print(f"[{method}] {order_key}: unknown or already handled", file=sys.stderr)
        return
    try:
        await run_in_threadpool(deliver_purchase_to_user, cp, method)  # blocking Telegram calls
    except Exception:
        finish_order(order_key, "failed")  # stays visible for a manual retry
        traceback.print_exc()
        return
    finish_order(order_key, "completed")
    print(f"[{method}] {order_key}: delivered", file=sys.stderr)
