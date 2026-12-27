from fastapi import FastAPI, Depends, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from sqlalchemy import func
from pydantic import BaseModel
from typing import Optional
import os
import hashlib
import secrets
import smtplib
from email.message import EmailMessage
from database import SessionLocal, init_db, Article, User, ActivityLog

app = FastAPI(title="CurioHub Backend, Profiles, PDF Newsletters & Analytics")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

init_db()

PDF_DIR = "static/newsletters"
os.makedirs(PDF_DIR, exist_ok=True)

# =====================================================================
# EMAIL NOTIFICATION CONFIGURATION (Gmail SMTP via Environment Variables)
# =====================================================================
SENDER_EMAIL = os.getenv("SMTP_SENDER_EMAIL", "").strip()
SENDER_APP_PASSWORD = os.getenv("SMTP_APP_PASSWORD", "").replace(" ", "").strip()

def send_real_email(to_email: str, subject: str, html_content: str) -> tuple[bool, str]:
    if not SENDER_EMAIL or not SENDER_APP_PASSWORD:
        print(f"[EMAIL LOG] Missing SMTP env vars | To: {to_email} | Subject: {subject}")
        return False, "SMTP_SENDER_EMAIL or SMTP_APP_PASSWORD is not set"
    try:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = f"CurioHub Daily Briefing <{SENDER_EMAIL}>"
        msg["To"] = to_email
        msg.set_content("Enable HTML to view CurioHub Briefing.")
        msg.add_alternative(html_content, subtype="html")

        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=15) as smtp:
            smtp.login(SENDER_EMAIL, SENDER_APP_PASSWORD)
            smtp.send_message(msg)
        return True, "Sent"
    except Exception as e:
        print(f"[EMAIL ERROR] {e}")
        return False, str(e)

def send_welcome_email(to_email: str, subject: str, html_content: str) -> None:
    ok, err = send_real_email(to_email, subject, html_content)
    if not ok:
        print(f"[WELCOME EMAIL FAILED] {to_email}: {err}")

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    pwd_hash = hashlib.sha256((salt + password).encode("utf-8")).hexdigest()
    return f"{salt}${pwd_hash}"

def verify_password(plain_password: str, stored_password: str) -> bool:
    if "$" not in stored_password:
        return plain_password == stored_password
    salt, original_hash = stored_password.split("$", 1)
    check_hash = hashlib.sha256((salt + plain_password).encode("utf-8")).hexdigest()
    return secrets.compare_digest(check_hash, original_hash)

def serialize_user(u: User):
    return {
        "id": u.id,
        "name": u.name or "",
        "email": u.email,
        "phone": u.phone or "",
        "gender": u.gender or "",
        "avatar_url": u.avatar_url or ""
    }

class ArticleSchema(BaseModel):
    category: str
    subTag: str
    tagClass: str
    title: str
    desc: str
    img: str
    readTime: str
    fullBody: str
    newsletter_url: Optional[str] = None

class PdfExportSchema(BaseModel):
    id: int
    category: str
    title: str
    desc: str
    readTime: str
    fullBody: str
    user_email: Optional[str] = "Guest"
    user_name: Optional[str] = "Guest Reader"

class AuthSchema(BaseModel):
    mode: str = "login"
    name: str = ""
    email: str
    password: str
    phone: str = ""
    gender: str = ""

class ProfileUpdateSchema(BaseModel):
    email: str
    name: str = ""
    phone: str = ""
    gender: str = ""
    avatar_url: str = ""

class TrackSchema(BaseModel):
    event_type: str
    detail: str
    user_email: str = "Guest"

class NotifyEmailSchema(BaseModel):
    email: str

class PromoEmailSchema(BaseModel):
    emails: list[str]
    website_url: str = "https://your-curiohub-link.netlify.app"

# 1. Fetch All or Category-Filtered Articles
@app.get("/api/articles")
def get_articles(category: Optional[str] = None, db: Session = Depends(get_db)):
    if category and category != "All":
        return db.query(Article).filter(Article.category == category).all()
    return db.query(Article).all()

# 2. Add New Article
@app.post("/api/articles")
def add_article(item: ArticleSchema, db: Session = Depends(get_db)):
    new_article = Article(**item.model_dump())
    db.add(new_article)
    db.commit()
    db.refresh(new_article)
    return {"message": "Article saved successfully", "article": new_article}

# 3. Generate, Track & Download PDF Newsletter for Any Story
@app.post("/api/articles/export-pdf")
def export_article_pdf(item: PdfExportSchema, db: Session = Depends(get_db)):
    pdf_filename = f"CurioHub_Briefing_{item.id}.pdf"
    pdf_path = os.path.join(PDF_DIR, pdf_filename)

    try:
        from xhtml2pdf import pisa

        html_template = f"""
        <html>
        <head>
            <style>
                body {{ font-family: Helvetica, Arial, sans-serif; padding: 32px; color: #18181B; line-height: 1.6; }}
                .header {{ border-bottom: 2px solid #B93815; padding-bottom: 12px; margin-bottom: 22px; }}
                .brand {{ font-size: 26px; font-weight: bold; color: #B93815; }}
                .category {{ font-size: 11px; font-weight: bold; text-transform: uppercase; color: #52525B; margin-top: 4px; letter-spacing: 1px; }}
                h1 {{ font-size: 21px; color: #18181B; margin-top: 14px; margin-bottom: 8px; line-height: 1.3; }}
                .meta {{ font-size: 11px; color: #71717A; margin-bottom: 18px; }}
                .summary-box {{ background-color: #FAF9F6; border-left: 3px solid #B93815; padding: 10px 14px; font-size: 12px; margin-bottom: 18px; }}
                .body-content {{ font-size: 13px; color: #27272A; }}
                h3 {{ font-size: 15px; color: #18181B; margin-top: 16px; margin-bottom: 6px; }}
                ul {{ padding-left: 18px; }}
                li {{ margin-bottom: 6px; }}
                .footer {{ margin-top: 36px; border-top: 1px solid #E4E2DD; padding-top: 10px; font-size: 10px; color: #71717A; text-align: center; }}
            </style>
        </head>
        <body>
            <div class="header">
                <div class="brand">CurioHub</div>
                <div class="category">Daily Editorial Dispatch &bull; {item.category}</div>
            </div>
            <h1>{item.title}</h1>
            <div class="meta">Reading Time: {item.readTime} &bull; CurioHub Digital Newsroom</div>
            <div class="summary-box"><strong>Executive Summary:</strong> {item.desc}</div>
            <div class="body-content">
                {item.fullBody}
            </div>
            <div class="footer">
                CurioHub Independent Newsroom &copy; 2026 &bull; Generated for Personal Reading
            </div>
        </body>
        </html>
        """

        with open(pdf_path, "w+b") as pdf_file:
            pisa_status = pisa.CreatePDF(html_template, dest=pdf_file)
            if pisa_status.err:
                raise Exception("PDF rendering error")

        downloader_email = item.user_email.strip() if item.user_email else "Guest"
        downloader_label = f"{item.user_name} ({downloader_email})" if downloader_email != "Guest" and item.user_name else downloader_email

        download_log = ActivityLog(
            event_type="newsletter_download",
            detail=f"[{item.category}] {item.title}",
            user_email=downloader_label
        )
        db.add(download_log)

        db_article = db.query(Article).filter(Article.id == item.id).first()
        if db_article:
            db_article.newsletter_url = f"/static/newsletters/{pdf_filename}"

        db.commit()

        return FileResponse(pdf_path, media_type="application/pdf", filename=pdf_filename)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"PDF generation failed: {str(e)}")

# 4. Separate User Login & Registration
@app.post("/api/auth")
def login_or_register(user_data: AuthSchema, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    existing_user = db.query(User).filter(User.email == user_data.email).first()

    if user_data.mode == "login":
        if not existing_user:
            raise HTTPException(status_code=404, detail="No account found with this email. Please Create Account first.")
        if not verify_password(user_data.password, existing_user.password):
            raise HTTPException(status_code=401, detail="Incorrect password")
        return {
            "message": f"Welcome back, {existing_user.name}!",
            "user": serialize_user(existing_user)
        }
    else:
        if existing_user:
            raise HTTPException(status_code=400, detail="Email already registered. Please Sign In instead.")
        secure_pwd = hash_password(user_data.password)
        new_user = User(
            name=user_data.name or "Reader",
            email=user_data.email,
            password=secure_pwd,
            phone=user_data.phone or "",
            gender=user_data.gender or "",
            avatar_url=""
        )
        db.add(new_user)

        welcome_notif = ActivityLog(
            event_type="notification",
            detail=f"Welcome to CurioHub, {new_user.name}! Your reader profile is now active.",
            user_email=new_user.email
        )
        db.add(welcome_notif)
        db.commit()
        db.refresh(new_user)

        email_html = f"""
        <div style="font-family: Georgia, serif; max-width: 560px; margin: auto; padding: 24px; border: 1px solid #E4E2DD; background: #FAF9F6;">
            <p style="color: #B93815; font-size: 12px; font-weight: bold; letter-spacing: 1px;">CURIOHUB DAILY BRIEFING</p>
            <h2 style="color: #18181B;">Welcome to CurioHub, {new_user.name}!</h2>
            <p style="color: #3F3F46; line-height: 1.6;">Your reader profile is now active. You can update your personal details, upload a profile photo, and track your reading history anytime.</p>
            <p style="font-size: 12px; color: #71717A;">Registered Email: {new_user.email}</p>
        </div>
        """
        background_tasks.add_task(send_welcome_email, new_user.email, "Welcome to CurioHub — Reader Account Activated", email_html)

        return {
            "message": f"Account created! Welcome to CurioHub, {new_user.name}.",
            "user": serialize_user(new_user)
        }

# 5. Update Personal Profile Details & Profile Photo
@app.put("/api/user/profile")
def update_user_profile(data: ProfileUpdateSchema, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == data.email).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if data.name.strip():
        user.name = data.name.strip()
    user.phone = data.phone.strip()
    user.gender = data.gender.strip()
    user.avatar_url = data.avatar_url

    db.commit()
    db.refresh(user)
    return {
        "message": "Profile updated successfully!",
        "user": serialize_user(user)
    }

# 6. Get User Profile, Notifications & Reading History
@app.get("/api/user/profile")
def get_user_profile(email: str, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    read_logs = (
        db.query(ActivityLog)
        .filter(ActivityLog.user_email == email, ActivityLog.event_type == "article_read")
        .order_by(ActivityLog.id.desc())
        .limit(10)
        .all()
    )

    user_notifs = (
        db.query(ActivityLog)
        .filter(ActivityLog.user_email == email, ActivityLog.event_type == "notification")
        .order_by(ActivityLog.id.desc())
        .limit(10)
        .all()
    )

    latest_articles = db.query(Article).order_by(Article.id.desc()).limit(3).all()
    notifications_list = [{"title": n.detail, "time": n.timestamp, "type": "Account Alert"} for n in user_notifs]
    for art in latest_articles:
        notifications_list.append({
            "title": f"New in {art.category}: {art.title}",
            "time": "Latest Edition",
            "type": "Breaking Story"
        })

    profile_dict = serialize_user(user)
    profile_dict["articles_read_count"] = len(read_logs)
    profile_dict["notifications"] = notifications_list
    profile_dict["reading_history"] = [{"title": r.detail, "time": r.timestamp} for r in read_logs]
    return profile_dict

# 7. Send Instant Briefing Email Notification on Demand (Registered Users)
@app.post("/api/user/send-briefing")
def trigger_briefing_email(data: NotifyEmailSchema, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == data.email).first()
    if not user:
        raise HTTPException(status_code=404, detail="Registered user not found")

    top_stories = db.query(Article).limit(4).all()
    stories_html = "".join([f"<li style='margin-bottom:8px;'><strong>[{s.category}]</strong> {s.title}</li>" for s in top_stories])

    email_html = f"""
    <div style="font-family: Georgia, serif; max-width: 580px; margin: auto; padding: 24px; border: 1px solid #E4E2DD; background: #FAF9F6;">
        <p style="color: #B93815; font-size: 12px; font-weight: bold; letter-spacing: 1px;">CURIOHUB INSTANT DISPATCH</p>
        <h2 style="color: #18181B;">Hello {user.name}, Here Are Today's Top Stories</h2>
        <ul style="color: #27272A; line-height: 1.6; padding-left: 18px;">{stories_html}</ul>
        <p style="font-size: 12px; color: #71717A; margin-top: 20px;">Sent to {user.email} from CurioHub Reader Portal.</p>
    </div>
    """
    sent, err = send_real_email(user.email, "CurioHub Briefing: Today's Top Headlines", email_html)
    if not sent:
        status_code = 500 if "not set" in err else 502
        raise HTTPException(status_code=status_code, detail=f"Email delivery failed: {err}")

    log_entry = ActivityLog(
        event_type="notification",
        detail=f"Daily Briefing dispatched to {user.email}",
        user_email=user.email
    )
    db.add(log_entry)
    db.commit()

    return {"message": f"Briefing email successfully sent to {user.email}!"}

# 8. Send Promotional / Invitation Email to Any Email(s) (No Registration Required)
@app.post("/api/send-promo")
def send_promo_email(data: PromoEmailSchema):
    promo_html = f"""
    <div style="font-family: Georgia, serif; max-width: 600px; margin: auto; padding: 28px; border: 1px solid #E4E2DD; background-color: #FAF9F6; color: #18181B;">
        <p style="color: #B93815; font-size: 12px; font-weight: bold; letter-spacing: 1.5px; margin-bottom: 6px;">CURIOHUB &bull; DIGITAL NEWSROOM</p>
        <h1 style="font-size: 24px; line-height: 1.3; margin-top: 0; margin-bottom: 14px;">Stories Worth Your Time, Curated for Curious Minds</h1>
        <p style="font-size: 15px; color: #3F3F46; line-height: 1.6; margin-bottom: 18px;">
            Tired of endless scrolling and noisy feeds? <strong>CurioHub</strong> brings you crisp, well-researched briefings on technology, ideas, and the stories that actually matter—plus one-click PDF newsletters you can save and read anytime.
        </p>
        <div style="text-align: center; margin: 28px 0;">
            <a href="{data.website_url}" style="background-color: #B93815; color: #FFFFFF; text-decoration: none; padding: 13px 26px; font-size: 15px; font-weight: bold; border-radius: 4px; display: inline-block;">
                Explore CurioHub Now &rarr;
            </a>
        </div>
        <p style="font-size: 12px; color: #71717A; border-top: 1px solid #E4E2DD; padding-top: 14px; margin-top: 24px;">
            You received this invitation to explore CurioHub. Feel free to forward it to a friend who loves smart reads!
        </p>
    </div>
    """

    results = []
    for email in data.emails:
        clean_email = email.strip()
        if not clean_email:
            continue
        ok, err = send_real_email(
            clean_email,
            "You're Invited: Discover CurioHub — Smart Stories & Briefings",
            promo_html
        )
        results.append({"email": clean_email, "sent": ok, "detail": err})

    if not results:
        raise HTTPException(status_code=400, detail="Please provide at least one valid email address.")

    if not any(item["sent"] for item in results):
        first_err = results[0]["detail"]
        status_code = 500 if "not set" in first_err else 502
        raise HTTPException(status_code=status_code, detail=f"Promo email delivery failed: {first_err}")

    return {"results": results}

# 9. List All Registered Users
@app.get("/api/users")
def get_all_users(db: Session = Depends(get_db)):
    users = db.query(User).all()
    return [serialize_user(u) for u in users]

# 10. Frontend Telemetry Event Tracking Endpoint
@app.post("/api/track")
def track_activity(event: TrackSchema, db: Session = Depends(get_db)):
    log = ActivityLog(
        event_type=event.event_type,
        detail=event.detail,
        user_email=event.user_email or "Guest"
    )
    db.add(log)
    db.commit()
    return {"status": "recorded"}

# 11. Owner & Editorial Analytics Summary API
@app.get("/api/admin/stats")
def get_admin_stats(db: Session = Depends(get_db)):
    total_visits = db.query(ActivityLog).filter(ActivityLog.event_type == "page_visit").count()
    total_article_reads = db.query(ActivityLog).filter(ActivityLog.event_type == "article_read").count()
    total_newsletter_downloads = db.query(ActivityLog).filter(ActivityLog.event_type == "newsletter_download").count()
    users = db.query(User).all()

    topic_counts = (
        db.query(ActivityLog.detail, func.count(ActivityLog.id))
        .filter(ActivityLog.event_type == "topic_click")
        .group_by(ActivityLog.detail)
        .all()
    )

    newsletter_counts = (
        db.query(ActivityLog.detail, func.count(ActivityLog.id))
        .filter(ActivityLog.event_type == "newsletter_download")
        .group_by(ActivityLog.detail)
        .order_by(func.count(ActivityLog.id).desc())
        .all()
    )

    newsletter_logs = (
        db.query(ActivityLog)
        .filter(ActivityLog.event_type == "newsletter_download")
        .order_by(ActivityLog.id.desc())
        .limit(50)
        .all()
    )

    recent_logs = db.query(ActivityLog).order_by(ActivityLog.id.desc()).limit(25).all()

    return {
        "total_visits": total_visits,
        "total_users": len(users),
        "total_article_reads": total_article_reads,
        "total_newsletter_downloads": total_newsletter_downloads,
        "users": [{"id": u.id, "name": u.name, "email": u.email, "phone": u.phone, "gender": u.gender} for u in users],
        "topic_breakdown": [{"topic": t[0], "clicks": t[1]} for t in topic_counts],
        "newsletter_breakdown": [{"story": n[0], "downloads": n[1]} for n in newsletter_counts],
        "newsletter_logs": [
            {
                "id": nl.id,
                "user": nl.user_email,
                "story": nl.detail,
                "timestamp": nl.timestamp
            }
            for nl in newsletter_logs
        ],
        "recent_logs": [
            {
                "id": l.id,
                "event_type": l.event_type,
                "detail": l.detail,
                "user_email": l.user_email,
                "timestamp": l.timestamp
            }
            for l in recent_logs
        ]
    }