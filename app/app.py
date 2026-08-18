import os
import json
import base64
import re
import hmac
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
STATIC = BASE / "static"
DB_PATH = Path(os.getenv("AGENT01_DB_PATH", str(BASE / "agent01_reviews.db")))
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

AGENT01_USERNAME = os.getenv("AGENT01_USERNAME", "").strip()
AGENT01_PASSWORD = os.getenv("AGENT01_PASSWORD", "").strip()
AUTH_ENABLED = bool(AGENT01_USERNAME and AGENT01_PASSWORD)

with open(DATA / "product_kb.json", "r", encoding="utf-8") as f:
    PRODUCT_KB = json.load(f)
with open(DATA / "ci_rules.json", "r", encoding="utf-8") as f:
    CI_RULES = json.load(f)
with open(DATA / "agent_system_prompt.txt", "r", encoding="utf-8") as f:
    SYSTEM_PROMPT = f.read()
AI_PROVIDER = os.getenv(
    "AI_PROVIDER",
    "local"
).strip().lower()

GEMINI_MODEL = os.getenv(
    "GEMINI_MODEL",
    "gemini-3.5-flash-lite"
).strip()

GEMINI_API_KEY = os.getenv(
    "GEMINI_API_KEY",
    ""
).strip()

OPENAI_MODEL = os.getenv(
    "OPENAI_MODEL",
    "gpt-5"
).strip()

OPENAI_API_KEY = os.getenv(
    "OPENAI_API_KEY",
    ""
).strip()

app = FastAPI(title="Agent 01_Brand Score 2026", version="0.1.1")
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.middleware("http")
async def shared_team_auth(request, call_next):
    # /health must stay public for hosting health checks.
    if request.url.path == "/health" or not AUTH_ENABLED:
        return await call_next(request)
    auth = request.headers.get("authorization", "")
    if not auth.lower().startswith("basic "):
        return Response(status_code=401, headers={"WWW-Authenticate": 'Basic realm="Agent 01_Brand Score 2026"'})
    try:
        decoded = base64.b64decode(auth.split(" ", 1)[1]).decode("utf-8")
        username, password = decoded.split(":", 1)
    except Exception:
        return Response(status_code=401, headers={"WWW-Authenticate": 'Basic realm="Agent 01_Brand Score 2026"'})
    ok_user = hmac.compare_digest(username, AGENT01_USERNAME)
    ok_pass = hmac.compare_digest(password, AGENT01_PASSWORD)
    if not (ok_user and ok_pass):
        return Response(status_code=401, headers={"WWW-Authenticate": 'Basic realm="Agent 01_Brand Score 2026"'})
    return await call_next(request)


@app.get("/health")
def health():
    return {
        "ok": True,
        "app": "Agent 01_Brand Score 2026",
        "version": "FREE PILOT 0.2",
        "ai_mode": ai_enabled(),
        "ai_provider": active_provider(),
        "model": active_model()
    }


def init_db():
    con = sqlite3.connect(DB_PATH)
    con.execute("""
        CREATE TABLE IF NOT EXISTS reviews (
          id TEXT PRIMARY KEY,
          created_at TEXT NOT NULL,
          analysis_id TEXT,
          human_score INTEGER,
          verdict TEXT,
          comment TEXT,
          ai_total_score INTEGER,
          content_type TEXT,
          filename TEXT
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS analyses (
          id TEXT PRIMARY KEY,
          created_at TEXT NOT NULL,
          filename TEXT,
          content_type TEXT,
          caption TEXT,
          total_score INTEGER,
          status TEXT,
          confidence INTEGER,
          payload_json TEXT
        )
    """)
    con.commit()
    con.close()

init_db()


def norm(s):
    return re.sub(r"\s+", " ", str(s or "").strip().lower())


def product_haystack(p):
    fields = [
        "Product_ID", "Group", "Subgroup", "Product_Name_EN", "Thai_Descriptor",
        "Technology_Type", "Pack_Map", "Key_Properties_TH", "Usage_TH", "Approvals",
        "Recommendations", "Compatibility_Symbols", "AI_Search_Keywords", "Short_Description_TH"
    ]
    return " | ".join(str(p.get(k) or "") for k in fields).lower()


def search_products(query: str, limit: int = 8):
    q = norm(query)
    if not q:
        return []
    tokens = [t for t in re.split(r"[^a-zA-Z0-9ก-๙#.+/-]+", q) if len(t) >= 2]
    scored = []
    for p in PRODUCT_KB["products"]:
        h = product_haystack(p)
        score = 0
        name = norm(p.get("Product_Name_EN"))
        if q in h:
            score += 12
        if name and name in q:
            score += 20
        for t in tokens:
            if t in h:
                score += 2
            if t in name:
                score += 4
        if score:
            scored.append((score, p))
    scored.sort(key=lambda x: (-x[0], x[1].get("Product_Name_EN", "")))
    return [p for _, p in scored[:limit]]


def search_sku(query: str, limit: int = 12):
    q = norm(query).replace(" ", "")
    out = []
    for s in PRODUCT_KB["skus"]:
        code = str(s.get("SKU_Code") or "").lower().replace(" ", "")
        if code and (code in q or q in code):
            out.append(s)
    return out[:limit]


def product_excerpt(products):
    keep = [
        "Product_ID", "Group", "Subgroup", "Product_Name_EN", "Thai_Descriptor",
        "Technology_Type", "Pack_Map", "Key_Properties_TH", "Usage_TH", "Dosage_Interval",
        "Approvals", "Recommendations", "Compatibility_Symbols", "Content_Status",
        "Visual_CI_Status", "Claim_Guardrail", "Human_Review_Required", "Confidence"
    ]
    return [{k: p.get(k) for k in keep} for p in products]


def ci_excerpt():
    return {
        "hard_rules": CI_RULES["hard_rules"],
        "design_principles": CI_RULES["design_principles"],
        "score_weights": CI_RULES["score_weights"],
        "thresholds": CI_RULES["thresholds"],
    }


def total_status(total: int):
    for t in CI_RULES["thresholds"]:
        if total >= t["min"]:
            return t["status"]
    return "HIGH BRAND RISK"


def try_json(text: str):
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except Exception:
        m = re.search(r"\{.*\}", text, flags=re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                pass
    return None


def active_provider():
    if AI_PROVIDER == "gemini" and GEMINI_API_KEY:
        return "gemini"

    if AI_PROVIDER == "openai" and OPENAI_API_KEY:
        return "openai"

    return "local"


def active_model():
    provider = active_provider()

    if provider == "gemini":
        return GEMINI_MODEL

    if provider == "openai":
        return OPENAI_MODEL

    return None


def ai_enabled():
    return active_provider() in {"gemini", "openai"}


def api_client():
    from openai import OpenAI

    provider = active_provider()

    if provider == "gemini":
        return OpenAI(
            api_key=GEMINI_API_KEY,
            base_url="https://generativelanguage.googleapis.com/v1beta/openai/"
        )

    if provider == "openai":
        return OpenAI(
            api_key=OPENAI_API_KEY
        )

    return None


def image_data_url(raw: bytes, content_type: str):
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:{content_type};base64,{b64}"


def analysis_schema_instruction():
    return r'''
Return ONLY valid JSON in exactly this shape:
{
  "detected": {"products": ["..."], "visible_claims": ["..."], "visible_text_summary": "..."},
  "scores": {"logo": 0, "racing_stripe": 0, "typography": 0, "visual_language": 0, "product_accuracy": 0, "claim_accuracy": 0, "clarity": 0},
  "total_score": 0,
  "status": "PASS|PASS WITH REVIEW|REVIEW|REVISION REQUIRED|HIGH BRAND RISK",
  "confidence": 0,
  "hard_rule_flags": [{"rule_id":"...", "severity":"critical|high|medium", "finding":"...", "action":"..."}],
  "verified": [{"topic":"...", "finding":"...", "source":"..."}],
  "review": [{"topic":"...", "finding":"...", "action":"...", "source":"..."}],
  "unsupported_or_missing": [{"topic":"...", "finding":"...", "action":"..."}],
  "recommended_revisions": [{"priority":1, "topic":"...", "instruction":"..."}],
  "summary_th": "..."
}
Every category score must stay within its maximum. total_score must equal their sum. Apply score caps from the system rules.
'''


def model_detect(raw: bytes, content_type: str, caption: str):
    client = api_client()

    if not client:
        return []

    prompt = (
        "Identify LIQUI MOLY product names, product codes, pack sizes "
        "and visible marketing claims in this uploaded artwork. "
        "Return concise text containing only what can reasonably be seen. "
        "Do not invent product facts."
    )

    if caption:
        prompt += f"\nCaption/context: {caption}"

    provider = active_provider()

    if provider == "gemini":
        response = client.chat.completions.create(
            model=active_model(),
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": prompt
                        },
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": image_data_url(raw, content_type)
                            }
                        }
                    ]
                }
            ]
        )

        text = response.choices[0].message.content or ""

    elif provider == "openai":
        response = client.responses.create(
            model=active_model(),
            input=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "input_text",
                            "text": prompt
                        },
                        {
                            "type": "input_image",
                            "image_url": image_data_url(raw, content_type),
                            "detail": "high"
                        }
                    ]
                }
            ],
            store=False
        )

        text = response.output_text or ""

    else:
        return []

    return search_products(
        text + " " + caption,
        limit=10
    )


def model_analyze(
    raw: bytes,
    content_type: str,
    caption: str,
    content_kind: str,
    products
):
    client = api_client()

    if not client:
        return None

    context = {
        "content_kind": content_kind,
        "caption": caption,
        "ci": ci_excerpt(),
        "product_knowledge": product_excerpt(products),
        "product_kb_note": (
            "Only these product records are supplied as likely matches. "
            "If a product fact or claim cannot be verified from the supplied "
            "knowledge, mark it REVIEW, MISSING DATA or UNSUPPORTED. "
            "Do not invent product facts."
        )
    }

    user_text = (
        "Audit the uploaded LIQUI MOLY Thailand content. "
        "Check visual CI, artwork/social content and product accuracy.\n"
        "Pay special attention to correct LIQUI MOLY logo use and correct "
        "Racing Stripe construction and placement.\n"
        "A bottom horizontal blue Racing Stripe must be continuous and unbroken.\n"
        "For a vertical Racing Stripe, Blue must be on the left and Red on the right.\n\n"
        + analysis_schema_instruction()
        + "\nCONTEXT:\n"
        + json.dumps(context, ensure_ascii=False)
    )

    provider = active_provider()

    if provider == "gemini":
        response = client.chat.completions.create(
            model=active_model(),
            messages=[
                {
                    "role": "system",
                    "content": SYSTEM_PROMPT
                },
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": user_text
                        },
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": image_data_url(raw, content_type)
                            }
                        }
                    ]
                }
            ]
        )

        text = response.choices[0].message.content or ""

    elif provider == "openai":
        response = client.responses.create(
            model=active_model(),
            instructions=SYSTEM_PROMPT,
            input=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "input_text",
                            "text": user_text
                        },
                        {
                            "type": "input_image",
                            "image_url": image_data_url(raw, content_type),
                            "detail": "high"
                        }
                    ]
                }
            ],
            store=False
        )

        text = response.output_text or ""

    else:
        return None

    return try_json(text)


def demo_analysis(filename: str, caption: str, content_kind: str, products):
    # Safe demo: no visual claims are presented as AI verification when API is disabled.
    scores = {
        "logo": 8,
        "racing_stripe": 7,
        "typography": 5,
        "visual_language": 7,
        "product_accuracy": 12 if products else 8,
        "claim_accuracy": 7 if caption else 5,
        "clarity": 3,
    }
    total = sum(scores.values())
    return {
        "detected": {
            "products": [p.get("Product_Name_EN") for p in products],
            "visible_claims": [],
            "visible_text_summary": "DEMO MODE: ยังไม่ได้ใช้ Vision AI วิเคราะห์ภาพจริง"
        },
        "scores": scores,
        "total_score": total,
        "status": "REVIEW",
        "confidence": 20,
        "hard_rule_flags": [],
        "verified": [],
        "review": [
            {
                "topic": "AI Engine",
                "finding": "ยังไม่ได้ตั้ง OPENAI_API_KEY จึงไม่สามารถตรวจภาพ/โลโก้/Racing Stripe ด้วย Vision AI ได้",
                "action": "ตั้งค่า OPENAI_API_KEY และ OPENAI_MODEL แล้วรันใหม่",
                "source": "Agent 01 runtime"
            }
        ],
        "unsupported_or_missing": [],
        "recommended_revisions": [
            {"priority": 1, "topic": "Setup", "instruction": "เปิด AI mode เพื่อรับ Brand Score ที่มาจากการตรวจภาพจริง"}
        ],
        "summary_th": "MVP ทำงานใน Demo Mode: ระบบค้น Product Knowledge ได้ แต่ Brand Score ภาพยังเป็นค่าทดสอบจนกว่าจะเชื่อม Vision AI"
    }


def sanitize_result(result):
    maxima = {"logo":15,"racing_stripe":15,"typography":10,"visual_language":15,"product_accuracy":25,"claim_accuracy":15,"clarity":5}
    scores = result.get("scores") or {}
    clean = {}
    for k, mx in maxima.items():
        try:
            v = int(round(float(scores.get(k, 0))))
        except Exception:
            v = 0
        clean[k] = max(0, min(mx, v))
    total = sum(clean.values())
    # Server-side hard caps in addition to model instruction.
    flags = result.get("hard_rule_flags") or []
    flag_ids = {str(x.get("rule_id", "")) for x in flags if isinstance(x, dict)}
    if "LOGO_REQUIRED" in flag_ids:
        total = min(total, 69)
    if "STRIPE_HORIZONTAL_BLUE_CONTINUOUS" in flag_ids:
        total = min(total, 79)
    result["scores"] = clean
    result["total_score"] = total
    result["status"] = total_status(total)
    try:
        result["confidence"] = max(0, min(100, int(result.get("confidence", 0))))
    except Exception:
        result["confidence"] = 0
    return result


@app.get("/")
def root():
    return FileResponse(STATIC / "index.html")


@app.get("/api/status")
def status():
    return {
        "name": "Agent 01_Brand Score 2026",
        "version": "FREE PILOT 0.2",
        "ai_mode": ai_enabled(),
        "ai_provider": active_provider(),
        "model": active_model(),
        "products": len(PRODUCT_KB.get("products", [])),
        "skus": len(PRODUCT_KB.get("skus", [])),
        "ci_rules": (
            len(CI_RULES.get("hard_rules", []))
            + len(CI_RULES.get("design_principles", []))
        ),
        "supported_uploads": [
            "image/jpeg",
            "image/png",
            "image/webp"
        ]
    }


@app.post("/api/analyze")
async def analyze(
    file: UploadFile = File(...),
    content_kind: str = Form("Artwork"),
    caption: str = Form("")
):
    if file.content_type not in {"image/jpeg", "image/png", "image/webp"}:
        raise HTTPException(415, "MVP รองรับ JPG, PNG และ WEBP ก่อน; PDF จะเพิ่มใน Production phase")
    raw = await file.read()
    if len(raw) > 12 * 1024 * 1024:
        raise HTTPException(413, "ไฟล์ใหญ่เกิน 12 MB")

    products = search_products(caption, limit=8)
    if ai_enabled():
        try:
            detected = model_detect(raw, file.content_type, caption)
            if detected:
                by_id = {p["Product_ID"]: p for p in products}
                for p in detected:
                    by_id[p["Product_ID"]] = p
                products = list(by_id.values())[:12]
            result = model_analyze(raw, file.content_type, caption, content_kind, products)
            if not result:
                raise RuntimeError("Model returned non-JSON output")
        except Exception as e:
            result = demo_analysis(file.filename or "upload", caption, content_kind, products)
            result["review"].append({
                "topic": "AI API error",
                "finding": str(e)[:300],
                "action": "ตรวจ OPENAI_API_KEY / OPENAI_MODEL / network แล้วลองอีกครั้ง",
                "source": "runtime"
            })
    else:
        result = demo_analysis(file.filename or "upload", caption, content_kind, products)

    result = sanitize_result(result)
    analysis_id = str(uuid.uuid4())
    result["analysis_id"] = analysis_id
    result["filename"] = file.filename
    result["content_kind"] = content_kind
    result["product_candidates"] = [
        {"Product_ID": p.get("Product_ID"), "Product_Name_EN": p.get("Product_Name_EN"), "Pack_Map": p.get("Pack_Map")}
        for p in products[:8]
    ]

    con = sqlite3.connect(DB_PATH)
    con.execute(
        "INSERT INTO analyses VALUES (?,?,?,?,?,?,?,?,?)",
        (
            analysis_id, datetime.now(timezone.utc).isoformat(), file.filename, content_kind,
            caption, result["total_score"], result["status"], result["confidence"],
            json.dumps(result, ensure_ascii=False)
        )
    )
    con.commit(); con.close()
    return result


class AskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=3000)


@app.post("/api/ask")
def ask(req: AskRequest):
    question = req.question.strip()
    products = search_products(question, limit=10)
    skus = search_sku(question, limit=10)
    ci_words = ["ci", "logo", "โลโก้", "stripe", "racing", "เส้น", "font", "ฟอนต์", "สี", "layout", "เลย์เอาต์"]
    wants_ci = any(w in question.lower() for w in ci_words)

    if ai_enabled():
        client = api_client()

    ctx = {
        "ci": ci_excerpt() if wants_ci else {"note": "CI not requested"},
        "products": product_excerpt(products),
        "sku_matches": skus,
    }

    prompt = (
        "ตอบคำถามเป็นภาษาไทยแบบกระชับ โดยอ้างเฉพาะ CONTEXT ที่ให้มา. "
        "แยก VERIFIED / CANDIDATE / MISSING DATA ตามความเหมาะสม. "
        "ห้ามเปลี่ยน Recommendations เป็น Approvals และห้ามเดา vehicle fitment. "
        "ถ้าถาม CI ให้เน้นการใช้ Logo และ Racing Stripe ที่ถูกต้อง รวมถึง blue stripe ด้านล่างต้องต่อเนื่องเมื่อใช้.\n\n"
        f"QUESTION: {question}\n\nCONTEXT:\n{json.dumps(ctx, ensure_ascii=False)}"
    )

    provider = active_provider()

    if provider == "gemini":
        response = client.chat.completions.create(
            model=active_model(),
            messages=[
                {
                    "role": "system",
                    "content": SYSTEM_PROMPT
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ]
        )

        answer = response.choices[0].message.content or ""

    elif provider == "openai":
        response = client.responses.create(
            model=active_model(),
            instructions=SYSTEM_PROMPT,
            input=prompt,
            store=False
        )

        answer = response.output_text or ""

    else:
        answer = ""

    return {
        "mode": "AI",
        "answer": answer,
        "matches": [p.get("Product_Name_EN") for p in products]
    }

    # Local retrieval answer in demo mode.
    lines = ["DEMO MODE — ค้นจาก Product Knowledge แบบ local retrieval"]
    if skus:
        for s in skus[:5]:
            lines.append(f"• {s.get('SKU_Code')} = {s.get('Product_Name_EN')} / {s.get('Pack_Size')}")
    if products:
        for p in products[:5]:
            lines.append(f"• {p.get('Product_Name_EN')} — {p.get('Short_Description_TH') or p.get('Thai_Descriptor')}")
            if p.get('Pack_Map'):
                lines.append(f"  ขนาด/รหัส: {p.get('Pack_Map')}")
            if p.get('Approvals'):
                lines.append(f"  Approvals: {p.get('Approvals')}")
            if p.get('Recommendations'):
                lines.append(f"  Recommendations: {p.get('Recommendations')}")
    if wants_ci:
        lines.append("• CI Hard Rule: โลโก้ LIQUI MOLY ต้องอยู่ใน Communication Design")
        lines.append("• Racing Stripe แนวตั้ง: Blue ซ้าย / Red ขวา")
        lines.append("• Racing Stripe ด้านล่าง: เส้น Blue ต้องต่อเนื่อง ไม่ขาด")
    if not products and not skus and not wants_ci:
        lines.append("ไม่พบข้อมูลที่ยืนยันได้จากฐาน V2 กรุณาระบุชื่อสินค้า รหัส SKU หรือคำถาม CI ให้เฉพาะเจาะจงขึ้น")
    return {"mode":"DEMO", "answer":"\n".join(lines), "matches":[p.get("Product_Name_EN") for p in products]}


class ReviewRequest(BaseModel):
    analysis_id: Optional[str] = None
    human_score: int = Field(ge=0, le=100)
    verdict: str = Field(default="Correct", max_length=30)
    comment: str = Field(default="", max_length=3000)
    ai_total_score: Optional[int] = Field(default=None, ge=0, le=100)
    content_type: str = Field(default="Artwork", max_length=40)
    filename: str = Field(default="", max_length=300)


@app.post("/api/review")
def review(req: ReviewRequest):
    rid = str(uuid.uuid4())
    con = sqlite3.connect(DB_PATH)
    con.execute(
        "INSERT INTO reviews VALUES (?,?,?,?,?,?,?,?,?)",
        (
            rid, datetime.now(timezone.utc).isoformat(), req.analysis_id, req.human_score,
            req.verdict, req.comment, req.ai_total_score, req.content_type, req.filename
        )
    )
    con.commit(); con.close()
    return {"ok": True, "review_id": rid}


@app.get("/api/dashboard")
def dashboard():
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute("SELECT COUNT(*), COALESCE(AVG(total_score),0), COALESCE(AVG(confidence),0) FROM analyses")
    count, avg_score, avg_conf = cur.fetchone()
    cur.execute("SELECT COUNT(*), COALESCE(AVG(human_score),0) FROM reviews")
    review_count, avg_human = cur.fetchone()
    cur.execute("SELECT status, COUNT(*) FROM analyses GROUP BY status ORDER BY COUNT(*) DESC")
    statuses = [{"status": r[0], "count": r[1]} for r in cur.fetchall()]
    cur.execute("SELECT created_at, filename, content_type, total_score, status FROM analyses ORDER BY created_at DESC LIMIT 10")
    recent = [dict(zip(["created_at","filename","content_type","score","status"], r)) for r in cur.fetchall()]
    con.close()
    return {
        "analyses": count,
        "average_brand_score": round(avg_score,1),
        "average_ai_confidence": round(avg_conf,1),
        "human_reviews": review_count,
        "average_human_score": round(avg_human,1),
        "statuses": statuses,
        "recent": recent
    }
