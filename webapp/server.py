import sys
import os
import json
import uuid
import tempfile
from pathlib import Path
from typing import Optional, List, Generator
from datetime import datetime

import requests
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, StreamingResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel
from sqlalchemy import create_engine, Column, Integer, String, Float
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from fpdf import FPDF

# Import all config values
from config import (
    ADMIN_API_KEY,
    ADMIN_IDS,
    BOT_TOKEN,
    CRYPTOBOT_TOKEN,
    DB_PATH,
    NOWPAY_API_KEY,
    NOWPAY_IPN_SECRET,
    NOWPAY_PUBLIC_KEY,
    REQUIRE_INIT_DATA,
    WEBAPP_URL,
)
from security import admin_key_ok, verify_cryptobot, verify_init_data, verify_nowpayments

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

# ---------- External payment config ----------

CRYPTOBOT_API_URL = "https://pay.crypt.bot/api"
NOWPAY_API_URL = "https://api.nowpayments.io/v1"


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
    payment_method = Column(String, nullable=False)  # "paypal" or "crypto"
    created_at = Column(String, nullable=False)  # ISO timestamp
    status = Column(String, default="pending")  # pending, completed, failed


Base.metadata.create_all(bind=engine)

# ---------- Schemas ----------


class BeatCreate(BaseModel):
    title: str
    genre: Optional[str] = None
    mood: Optional[str] = None
    key: Optional[str] = None
    bpm: Optional[int] = None

    cover_file_id: Optional[str] = None
    preview_file_id: Optional[str] = None

    price_mp3: Optional[float] = 20
    price_wav: Optional[float] = 50
    price_exclusive: Optional[float] = 150

    # license delivery files (Telegram file_ids)
    mp3_license_file_id: Optional[str] = None
    wav_license_file_id: Optional[str] = None
    exclusive_license_file_id: Optional[str] = None


class BeatOut(BaseModel):
    id: int
    title: str
    genre: Optional[str]
    mood: Optional[str]
    key: Optional[str]
    bpm: Optional[int]
    cover_file_id: Optional[str]
    preview_file_id: Optional[str]
    price_mp3: Optional[float]
    price_wav: Optional[float]
    price_exclusive: Optional[float]
    mp3_license_file_id: Optional[str]
    wav_license_file_id: Optional[str]
    exclusive_license_file_id: Optional[str]

    class Config:
        orm_mode = True


class BeatPublic(BaseModel):
    """What anyone may see. License file ids are the product, so they stay server-side."""
    id: int
    title: str
    genre: Optional[str]
    mood: Optional[str]
    key: Optional[str]
    bpm: Optional[int]
    cover_file_id: Optional[str]
    preview_file_id: Optional[str]
    price_mp3: Optional[float]
    price_wav: Optional[float]
    price_exclusive: Optional[float]

    class Config:
        orm_mode = True


class OrderCreate(BaseModel):
    beat_id: int
    license_type: str
    buyer_id: Optional[int] = None
    buyer_username: Optional[str] = None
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
    username: Optional[str] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None


class CheckoutPayload(BaseModel):
    buyer: CheckoutBuyer
    items: List[CheckoutItem]
    total: float
    init_data: Optional[str] = None  # Telegram.WebApp.initData, signed by Telegram


# ---------- FastAPI app ----------

app = FastAPI(title="KENNYLAB WebApp")

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


# ---------- Security helpers ----------

def require_admin(x_admin_key: Optional[str]) -> None:
    if not admin_key_ok(x_admin_key, ADMIN_API_KEY):
        raise HTTPException(status_code=401, detail="admin key required")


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

    items: List[CheckoutItem] = []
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


def claim_order(order_key: str) -> Optional[CheckoutPayload]:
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


# ---------- PDF License Generator ----------

LICENSE_TEMPLATES = {
    "mp3": {
        "title": "NON-EXCLUSIVE MP3 LICENSE",
        "format": "MP3 (high quality)",
        "term": "10 Years",
        "streams": "30,000",
        "videos": "1",
        "content_id": False,
        "publishing_licensee": "0%",
    },
    "wav": {
        "title": "NON-EXCLUSIVE WAV + STEMS LICENSE",
        "format": "WAV + STEMS (studio quality)",
        "term": "10 Years",
        "streams": "50,000",
        "videos": "2",
        "content_id": False,
        "publishing_licensee": "0%",
    },
    "exclusive": {
        "title": "EXCLUSIVE RIGHTS LICENSE",
        "format": "WAV + STEMS + FLP (full project)",
        "term": "Lifetime",
        "streams": "Unlimited",
        "videos": "Unlimited",
        "content_id": True,
        "publishing_licensee": "50% (negotiable)",
    },
}


class LicensePDF(FPDF):
    """Custom PDF class for license agreements."""
    
    def header(self):
        self.set_font("Helvetica", "B", 12)
        self.set_text_color(180, 30, 30)
        self.cell(0, 10, "KENNY BRXKS", align="C", new_x="LMARGIN", new_y="NEXT")
        self.set_text_color(0, 0, 0)
        self.ln(5)
    
    def footer(self):
        self.set_y(-25)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(128, 128, 128)
        self.cell(0, 5, "This license agreement is legally binding.", align="C", new_x="LMARGIN", new_y="NEXT")
        self.cell(0, 5, "Contact: @kenny_buy | t.me/KENNYWAVY", align="C", new_x="LMARGIN", new_y="NEXT")
        self.cell(0, 5, f"Page {self.page_no()}", align="C")


def generate_license_pdf(
    license_type: str,
    beat_title: str,
    buyer_username: str,
    price: float,
    effective_date: Optional[str] = None,
) -> bytes:
    """
    Generate a PDF license agreement.
    Returns the PDF as bytes.
    """
    template = LICENSE_TEMPLATES.get(license_type, LICENSE_TEMPLATES["mp3"])
    
    if not effective_date:
        effective_date = datetime.now().strftime("%B %d, %Y")
    
    # Clean username
    if buyer_username and not buyer_username.startswith("@"):
        buyer_username = f"@{buyer_username}"
    elif not buyer_username:
        buyer_username = "[Telegram User]"
    
    pdf = LicensePDF()
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=25)
    
    # Title
    pdf.set_font("Helvetica", "B", 18)
    pdf.set_text_color(180, 30, 30)
    pdf.cell(0, 12, template["title"], align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)
    
    pdf.set_font("Helvetica", "B", 14)
    pdf.set_text_color(0, 0, 0)
    pdf.cell(0, 10, "LICENSE AGREEMENT", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(8)
    
    # Info box
    pdf.set_fill_color(245, 245, 245)
    pdf.set_font("Helvetica", "", 11)
    
    info_lines = [
        ("Effective Date:", effective_date),
        ("Producer / Licensor:", "KENNY BRXKS"),
        ("Customer / Licensee:", buyer_username),
        ("Beat Title:", beat_title),
        ("Price Paid:", f"${price:.2f}"),
        ("Format Delivered:", template["format"]),
        ("License Type:", template["title"]),
        ("Term:", template["term"]),
    ]
    
    for label, value in info_lines:
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(55, 7, label, new_x="RIGHT")
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 7, value, new_x="LMARGIN", new_y="NEXT")
    
    pdf.ln(8)
    
    # Sections
    def add_section(number: int, title: str, content: list):
        pdf.set_font("Helvetica", "B", 11)
        pdf.set_text_color(180, 30, 30)
        pdf.cell(0, 8, f"{number}. {title}", new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(0, 0, 0)
        pdf.set_font("Helvetica", "", 10)
        for line in content:
            if line.startswith("-"):
                pdf.set_x(15)
                pdf.multi_cell(0, 5, line, new_x="LMARGIN", new_y="NEXT")
            else:
                pdf.multi_cell(0, 5, line, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(3)
    
    # 1. Grant of License
    add_section(1, "GRANT OF LICENSE", [
        "Licensor grants Licensee a limited, non-exclusive, non-transferable license to record one (1) new song (\"New Song\") using the Beat.",
        "Licensee may modify length, arrangement, pitch, or tempo.",
    ])
    
    # 2. Delivery
    add_section(2, "DELIVERY", [
        f"Licensee receives the Beat in {template['format']} format, delivered via Telegram Bot."
    ])
    
    # 3. Permitted Uses
    permitted = [
        "- Release the New Song on all digital streaming platforms (Spotify, Apple Music, YouTube, etc.).",
        f"- Up to {template['videos']} music video(s).",
        "- Radio play (terrestrial and online).",
        "- Live performances.",
        f"- Monetization allowed up to {template['streams']} total audio + video streams.",
    ]
    add_section(3, "PERMITTED USES", permitted)
    
    # 4. Restrictions
    restrictions = [
        "- Licensee may NOT sell, sublicense, transfer, or re-license the Beat.",
        "- Licensee may NOT distribute or sell the Beat in its original form.",
        "- Licensee may NOT register copyright of the Beat.",
    ]
    if not template["content_id"]:
        restrictions.insert(0, "- Licensee may NOT register the Beat with Content ID services (YouTube CID, Facebook Rights Manager, etc.).")
    add_section(4, "RESTRICTIONS", restrictions)
    
    # 5. Ownership
    add_section(5, "OWNERSHIP", [
        "Producer retains 100% of all rights to the Beat and master recording.",
        "Licensee owns their lyrics and vocal performance only.",
    ])
    
    # 6. Credit
    add_section(6, "CREDIT", [
        "Credit must be displayed as: \"Prod. by KENNY BRXKS\""
    ])
    
    # 7. Publishing
    add_section(7, "PUBLISHING", [
        "Producer owns 100% of publishing for the Beat.",
        f"Licensee owns {template['publishing_licensee']} publishing unless agreed in writing.",
    ])
    
    # 8. Termination
    term_text = "License is perpetual and does not expire." if template["term"] == "Lifetime" else f"License automatically terminates after {template['term']} or upon violation of terms."
    add_section(8, "TERMINATION", [term_text])
    
    # 9. Indemnification
    add_section(9, "INDEMNIFICATION", [
        "Licensee agrees to hold Licensor harmless from any misuse of the Beat or New Song."
    ])
    
    # Signature line
    pdf.ln(10)
    pdf.set_font("Helvetica", "I", 9)
    pdf.set_text_color(100, 100, 100)
    pdf.cell(0, 6, "This agreement was automatically generated upon successful payment.", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 6, f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S UTC')}", align="C")
    
    # Return as bytes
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
    except Exception as e:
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
    except Exception as e:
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
    except Exception as e:
        print(f"sendMessage exception: {e}", file=sys.stderr)
        return False


def notify_admins_of_purchase(payload: CheckoutPayload, payment_method: str = "Crypto") -> None:
    """
    Send notification to all admins about a new purchase.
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
    
    admin_msg = f"""💰 <b>NEW SALE</b>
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
🕐 {datetime.now().strftime("%d.%m.%Y %H:%M")}"""

    for admin_id in ADMIN_IDS:
        try:
            send_telegram_message(admin_id, admin_msg)
            print(f"[Admin Notify] Sent to {admin_id}", file=sys.stderr)
        except Exception as e:
            print(f"[Admin Notify] Failed to notify admin {admin_id}: {e}", file=sys.stderr)


def deliver_purchase_to_user(payload: CheckoutPayload, payment_method: str = "Crypto") -> None:
    """
    Complete purchase delivery:
    1. Notify admins of the purchase
    2. Send thank you message
    3. Send beat files (MP3/WAV/STEMS based on license)
    4. Send auto-generated PDF License Agreement
    5. Remove beat from catalog if EXCLUSIVE license
    """
    # Notify admins first
    notify_admins_of_purchase(payload, payment_method)
    
    db: Session = SessionLocal()
    try:
        chat_id = payload.buyer.id
        buyer_name = payload.buyer.first_name or payload.buyer.username or "there"
        buyer_username = payload.buyer.username or payload.buyer.first_name or "User"
        effective_date = datetime.now().strftime("%B %d, %Y")
        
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

Questions? Contact @kenny_buy"""
        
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
            file_id: Optional[str] = None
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
                    f"Contact @kenny_buy if you don't receive it within 24 hours."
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
                import traceback
                traceback.print_exc()

            # 4. Remove beat from catalog if EXCLUSIVE license purchased
            if item.license_type == "exclusive":
                print(f"[Delivery] Removing beat {beat.id} ({beat.title}) - EXCLUSIVE purchased", file=sys.stderr)
                db.delete(beat)
                db.commit()
                
                # Notify buyer that beat has been removed
                send_telegram_message(
                    chat_id,
                    f"✅ <b>{beat.title}</b> has been removed from the catalog. "
                    f"You now have exclusive rights to this beat."
                )
            
            # Small delay between items
            time.sleep(0.3)

    except Exception as e:
        print(f"[Delivery] Exception: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
    finally:
        db.close()


def send_license_files_for_checkout(payload: CheckoutPayload) -> None:
    """
    Legacy function - redirects to new deliver_purchase_to_user
    """
    deliver_purchase_to_user(payload)


# ---------- Routes: Web UI & Beats API ----------


@app.get("/", response_class=HTMLResponse)
def index():
    if not INDEX_FILE.exists():
        raise HTTPException(status_code=500, detail="index.html not found")
    return INDEX_FILE.read_text(encoding="utf-8")


@app.get("/api/beats", response_model=List[BeatPublic])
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
def create_beat(beat_in: BeatCreate, x_admin_key: Optional[str] = Header(default=None)):
    require_admin(x_admin_key)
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
def delete_beat(identifier: str, x_admin_key: Optional[str] = Header(default=None)):
    """
    Delete beat by numeric ID or by title (case-insensitive).
    Used by /removebeat in the bot.
    """
    require_admin(x_admin_key)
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
def create_order(order_in: OrderCreate, x_admin_key: Optional[str] = Header(default=None)):
    """Legacy manual order entry for admins. Real purchases go through /api/checkout_*."""
    require_admin(x_admin_key)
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


# ---------- CryptoBot checkout ----------


@app.post("/api/checkout_cryptobot")
def checkout_cryptobot(payload: CheckoutPayload):
    """
    CryptoBot checkout - allows user to choose their preferred cryptocurrency.
    """
    if not CRYPTOBOT_TOKEN:
        raise HTTPException(status_code=500, detail="CRYPTOBOT_TOKEN is not configured")

    payload = prepare_checkout(payload)
    amount = float(payload.total)
    if amount <= 0:
        raise HTTPException(status_code=400, detail="Total must be > 0")

    # Store checkout data in database for webhook retrieval
    order_key = f"CB_{uuid.uuid4().hex[:16]}"
    
    db = SessionLocal()
    try:
        pending = PendingOrder(
            order_key=order_key,
            payload_json=payload.json(),
            payment_method="cryptobot",
            created_at=datetime.now().isoformat(),
            status="pending",
        )
        db.add(pending)
        db.commit()
    finally:
        db.close()

    headers = {
        "Crypto-Pay-API-Token": CRYPTOBOT_TOKEN,
        "Content-Type": "application/json",
    }
    
    # CryptoBot API: use USDT as base currency
    body = {
        "asset": "USDT",
        "amount": str(round(amount, 2)),
        "description": "KENNYLAB Beat License",
        "payload": order_key,
        "allow_comments": False,
        "allow_anonymous": True,
    }

    try:
        r = requests.post(
            f"{CRYPTOBOT_API_URL}/createInvoice",
            headers=headers,
            json=body,
            timeout=15,
        )
        data = r.json()
        print(f"[CryptoBot] createInvoice response: {data}", file=sys.stderr)
        
        if r.status_code != 200 or not data.get("ok"):
            error_msg = data.get("error", {}).get("name", "Unknown error")
            print(f"CryptoBot createInvoice error: {error_msg} - {data}", file=sys.stderr)
            raise HTTPException(status_code=502, detail=f"CryptoBot error: {error_msg}")

        result = data.get("result") or {}
        pay_url = result.get("pay_url") or result.get("bot_invoice_url") or result.get("mini_app_invoice_url")
        if not pay_url:
            print(f"[CryptoBot] No pay_url in result: {result}", file=sys.stderr)
            raise HTTPException(status_code=502, detail="CryptoBot response missing pay_url")

        print(f"[CryptoBot] Invoice created: {pay_url}", file=sys.stderr)
        return {"invoice_url": pay_url}
    except HTTPException:
        raise
    except Exception as e:
        print(f"checkout_crypto exception: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=502, detail="Crypto checkout error")


@app.post("/webhook/cryptobot")
async def cryptobot_webhook(request: Request):
    """CryptoBot payment notification. Set in CryptoBot: <WEBAPP_URL>/webhook/cryptobot"""
    body = await request.body()
    if not verify_cryptobot(body, request.headers.get("crypto-pay-api-signature"), CRYPTOBOT_TOKEN):
        print("[CryptoBot] rejected webhook with a bad or missing signature", file=sys.stderr)
        raise HTTPException(status_code=401, detail="bad signature")

    data = json.loads(body)
    if data.get("update_type") != "invoice_paid":
        return {"ok": True}
    invoice = data.get("payload") or {}
    if str(invoice.get("status", "")).lower() != "paid" or not invoice.get("payload"):
        return {"ok": True}
    await deliver(invoice["payload"], "CryptoBot")
    return {"ok": True}


async def deliver(order_key: str, method: str) -> None:
    """Deliver an order once, however many times the provider calls us."""
    cp = claim_order(order_key)
    if cp is None:
        print(f"[{method}] {order_key}: unknown or already handled", file=sys.stderr)
        return
    try:
        await run_in_threadpool(deliver_purchase_to_user, cp, method)  # blocking Telegram calls
    except Exception:
        finish_order(order_key, "failed")  # stays visible for a manual retry
        import traceback
        traceback.print_exc()
        return
    finish_order(order_key, "completed")
    print(f"[{method}] {order_key}: delivered", file=sys.stderr)



# ---------- NOWPayments checkout ----------


@app.post("/api/checkout_nowpay")
def checkout_nowpay(payload: CheckoutPayload):
    """
    Creates NOWPayments invoice - user can choose any cryptocurrency.
    """
    if not NOWPAY_API_KEY:
        raise HTTPException(status_code=500, detail="NOWPayments API key not configured")

    payload = prepare_checkout(payload)
    total = float(payload.total)
    if total <= 0:
        raise HTTPException(status_code=400, detail="Total must be > 0")

    # Generate unique order key and store in database
    order_key = f"NP_{uuid.uuid4().hex[:16]}"
    
    db = SessionLocal()
    try:
        pending = PendingOrder(
            order_key=order_key,
            payload_json=payload.json(),
            payment_method="nowpay",
            created_at=datetime.now().isoformat(),
            status="pending",
        )
        db.add(pending)
        db.commit()
    finally:
        db.close()

    headers = {
        "x-api-key": NOWPAY_API_KEY,
        "Content-Type": "application/json",
    }
    
    # Build description from items
    items_desc = ", ".join([item.title for item in payload.items])
    
    body = {
        "price_amount": round(total, 2),
        "price_currency": "usd",
        "order_id": order_key,
        "order_description": f"KENNYLAB: {items_desc[:100]}",
        "ipn_callback_url": f"{WEBAPP_URL.rstrip('/')}/webhook/nowpay",
        "success_url": f"{WEBAPP_URL.rstrip('/')}?payment=success",
        "cancel_url": f"{WEBAPP_URL.rstrip('/')}?payment=cancel",
    }

    try:
        r = requests.post(
            f"{NOWPAY_API_URL}/invoice",
            headers=headers,
            json=body,
            timeout=20,
        )
        data = r.json()
        print(f"[NOWPayments] createInvoice response: {data}", file=sys.stderr)
        
        if r.status_code not in (200, 201):
            error_msg = data.get("message", "Unknown error")
            print(f"NOWPayments createInvoice error: {error_msg}", file=sys.stderr)
            raise HTTPException(status_code=502, detail=f"NOWPayments error: {error_msg}")

        invoice_url = data.get("invoice_url")
        if not invoice_url:
            raise HTTPException(status_code=502, detail="NOWPayments response missing invoice_url")

        print(f"[NOWPayments] Invoice created: {invoice_url}", file=sys.stderr)
        return {"invoice_url": invoice_url}
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"NOWPayments checkout exception: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=502, detail="Crypto checkout error")


@app.post("/webhook/nowpay")
async def nowpay_webhook(request: Request):
    """NOWPayments IPN. Needs NOWPAY_IPN_SECRET from the NOWPayments dashboard."""
    try:
        data = json.loads(await request.body())
    except ValueError:
        raise HTTPException(status_code=400, detail="bad json")
    if not verify_nowpayments(data, request.headers.get("x-nowpayments-sig"), NOWPAY_IPN_SECRET):
        print("[NOWPayments] rejected IPN with a bad or missing signature", file=sys.stderr)
        raise HTTPException(status_code=401, detail="bad signature")

    # "partially_paid" and earlier states are not enough to hand over files
    if str(data.get("payment_status", "")).lower() not in ("finished", "confirmed", "sending"):
        return {"ok": True}
    if data.get("order_id"):
        await deliver(str(data["order_id"]), "NOWPayments")
    return {"ok": True}
