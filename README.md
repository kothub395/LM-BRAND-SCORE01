# Agent 01_Brand Score 2026

LIQUI MOLY Thailand Brand Governance MVP สำหรับ Headbutt Creative Group

## เป้าหมาย

ทำให้ขั้นตอนตรวจสื่อเป็นงานง่าย ๆ:

**Upload Artwork / Social Post → AI Brand Score → Recommended Revision → Human Review → Learning Dataset**

พร้อมช่อง **Ask LIQUI MOLY** สำหรับถาม Product Knowledge และ CI Rule

## สิ่งที่ MVP ทำได้แล้ว

1. Upload JPG / PNG / WEBP และ Preview ภาพ
2. เลือก `Artwork` หรือ `Social Post`
3. ตรวจ 7 คะแนน: Logo, Racing Stripe, Typography, Visual/Layout, Product Accuracy, Claim Accuracy, Communication Clarity
4. ให้คะแนนรวม 0–100 + Status + AI Confidence
5. Hard Rule Gate สำหรับ Logo และ Racing Stripe
6. ตรวจ Product Knowledge จาก Product Master V2: 98 products / 157 SKU
7. แยก Approvals ออกจาก Recommendations และไม่ถือ Compatibility symbol เป็น Approval
8. Ask LIQUI MOLY — ถามชื่อสินค้า, SKU, ขนาด, approvals/recommendations และ CI rules
9. Human Review: คะแนน 0–100 + Correct / Partially Correct / Incorrect + comment
10. Dashboard เก็บจำนวน checks, average score, human review และ recent checks ใน SQLite

## CI Hard Rules ที่ล็อกไว้ใน MVP

- LIQUI MOLY logo ต้องเป็นส่วนหนึ่งของ Communication Design
- Racing Stripe เป็น Brand Asset ควบคุม ไม่ใช่ decorative bar อิสระ
- Vertical Racing Stripe: **Blue ซ้าย / Red ขวา**
- Racing Stripe ใช้เป็นเส้นตรงแนวนอน/แนวตั้ง ไม่โค้ง ไม่ perspective
- เมื่อใช้ Horizontal Racing Stripe ด้านล่าง: **เส้น Blue ต้องต่อเนื่อง ไม่ขาด**
- ระบบประเมินตำแหน่ง Logo/Racing Stripe ตาม composition ไม่บังคับมุมเดียวทุกงาน
- Design Character: Big / Clear / Direct / Consistent
- Latin hierarchy อ้าง DIN Pro; Thai typography ใช้ Thailand Working Standard โดยไม่รวม/แจกไฟล์ฟอนต์ใน Web App package

## Product Knowledge Authority

- Motor Oils / Lubricant: Product Master V2 จาก Catalogue 2026
- Additive & Service Products: Content current/in use 2026 แต่ legacy visual design ไม่ใช้ train New CI
- Recommendations **ไม่ใช่** Approvals
- ถ้า source ไม่มีข้อมูล Agent ต้องตอบ Missing/Unsupported ไม่เดา

## Quick Start — Demo Mode

Demo Mode ใช้ Product Knowledge local search ได้ แต่ยังไม่ตรวจภาพด้วย Vision AI

```bash
cd Agent_01_Brand_Score_2026
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
python run.py
```

เปิด `http://127.0.0.1:8011`

## เปิด Real AI Mode

ตั้ง API key ที่ backend เท่านั้น ห้ามใส่ API key ใน browser/frontend

```bash
export OPENAI_API_KEY="..."
export OPENAI_MODEL="gpt-5"
python run.py
```

หรือใช้ `.env`/Secret Manager ตามระบบ deploy ของคุณ

Backend ใช้ OpenAI Responses API กับ image input และตั้ง `store=False` ใน request ของ MVP

## โครงสร้าง

```text
Agent_01_Brand_Score_2026/
├─ app/
│  ├─ app.py
│  ├─ data/
│  │  ├─ product_kb.json
│  │  ├─ ci_rules.json
│  │  └─ agent_system_prompt.txt
│  └─ static/
│     └─ index.html
├─ requirements.txt
├─ run.py
├─ Dockerfile
├─ .env.example
└─ README.md
```

## Scoring V1

| Dimension | Max |
|---|---:|
| Logo Compliance | 15 |
| Racing Stripe Compliance | 15 |
| Typography | 10 |
| Visual / Layout | 15 |
| Product Accuracy | 25 |
| Claim Accuracy | 15 |
| Communication Clarity | 5 |
| **Total** | **100** |

Status: 90–100 PASS, 80–89 PASS WITH REVIEW, 70–79 REVIEW, 60–69 REVISION REQUIRED, ต่ำกว่า 60 HIGH BRAND RISK

### Hard Caps

- Missing mandatory logo → total capped at 69
- Critical bottom-blue Racing Stripe continuity failure → capped at 79
- Unsupported misleading product claim → instruction exists in AI prompt; production version should add deterministic server-side claim cap after claim-rule classification

## Production Roadmap

### Phase 1 — Calibration / Internal Pilot
- ใช้ Final Approved Artwork อย่างน้อย 30–50 ชิ้นเป็น evaluation set
- ใช้ Pending Approval 20–30 ชิ้นเป็น pre-check set
- เปรียบเทียบ AI score กับ Headbutt score และปรับ weights/rules
- เพิ่ม CI Rule Map ให้ครบทุกหน้า/ทุก hard measurement ที่ต้องการตรวจ
- เพิ่ม PDF upload และ multi-page audit
- เพิ่ม export Brand Audit Report PDF/CSV

### Phase 2 — Team Deployment
- Login / Role: Headbutt, Brand Develop, Marketing, In-house Creative
- PostgreSQL แทน SQLite
- Object storage สำหรับภาพ audit + retention policy
- Version control: CI version / Product KB version / Prompt version
- Admin UI สำหรับแก้ Rule, Weight, Product Master และ Claim Guardrail
- Audit trail: ใคร upload, ใคร review, ใคร final approve

### Phase 3 — Brand Intelligence
- Monthly Brand Health Dashboard
- Top recurring CI issues / Product claim risks
- Human–AI agreement rate
- Compare Headbutt vs In-house / Partner touchpoints โดยใช้ governance metric ไม่ใช่การจับผิดบุคคล
- Generate Monthly Brand Intelligence Report

### Phase 4 — Multi-brand Scale
- นำ architecture เดียวกันไป CWORKS / Dynavolt / SBS / Carlack 68 / MOLY CARE
- Brand selector + knowledge isolation ต่อแบรนด์

## ข้อจำกัดของ MVP

- Vision score จะมีความหมายจริงเมื่อเปิด OPENAI_API_KEY
- PDF ยังไม่เปิดในหน้า Upload ของ MVP
- Measurement ระดับ pixel เช่น S, X, 1.5X, 2X และ exact stripe ratio ยังเป็น AI visual judgment; production ควรเพิ่ม computer-vision measurement service เพื่อให้ deterministic มากขึ้น
- Final Approval ต้องเป็น Human Authorized Reviewer เสมอ
