# วิธีเอา Agent 01_Brand Score 2026 ขึ้นใช้งานกับทีม HEADBUTT แบบง่าย

## แนะนำ: GitHub + Render

### ก่อนเริ่ม
เตรียม 3 อย่าง:
1. บัญชี GitHub
2. บัญชี Render
3. OpenAI API key สำหรับเปิด Vision AI

## A. ทดลองออนไลน์ก่อน (ง่ายที่สุด)
1. สร้าง GitHub repository ใหม่ เช่น `agent-01-brand-score-2026`
2. Upload **ไฟล์ทั้งหมดในโฟลเดอร์นี้** ไปที่ root ของ repository
3. เข้า Render → New → Blueprint
4. Connect GitHub repository นี้
5. Render จะอ่าน `render.yaml`
6. ใส่ Secret 3 ค่าเมื่อระบบถาม:
   - `OPENAI_API_KEY` = API key ของ Headbutt
   - `AGENT01_USERNAME` = เช่น `headbutt`
   - `AGENT01_PASSWORD` = รหัสทีมที่คาดเดายาก
7. Deploy
8. เมื่อขึ้น Live จะได้ URL รูปแบบ `https://agent-01-brand-score-2026.onrender.com`
9. ส่ง URL + Username + Password ให้ทีม HEADBUTT

> Free plan เหมาะสำหรับทดลองเท่านั้น: ระบบอาจ sleep เมื่อไม่มีการใช้งาน และ SQLite/ข้อมูล Human Review ไม่ควรถือว่าเป็นที่เก็บถาวร

## B. ใช้งานจริงกับทีมและเก็บคะแนน Human Review
ใช้ `render.production.yaml` เป็น Blueprint Path แทน `render.yaml` หรือสร้าง paid web service + persistent disk แล้วตั้ง:
- Mount path: `/var/data`
- `AGENT01_DB_PATH=/var/data/agent01_reviews.db`

วิธีนี้ทำให้ SQLite feedback คงอยู่ข้าม restart/redeploy สำหรับ internal pilot ที่รัน instance เดียว

## Workflow ทีม
1. เปิด URL
2. Login ด้วย shared team password
3. Upload Artwork หรือ Social Post
4. ใส่ Caption/Brief ถ้ามี
5. กด CHECK BRAND
6. อ่าน Brand Score + Hard Rule + Recommended Revision
7. Reviewer ของ Headbutt ใส่ Human Score และ Comment
8. ถ้าต้องการข้อมูลสินค้า/CI ใช้ Ask LIQUI MOLY

## สิ่งที่ต้องระวัง
- ห้ามใส่ `OPENAI_API_KEY` ใน HTML, JavaScript หรือส่งให้ทีมงาน
- API key อยู่ใน Render Secret เท่านั้น
- V1 ใช้ shared password; Production ระยะถัดไปควรเปลี่ยนเป็น user account รายบุคคล + audit trail
- Final Approval ยังต้องเป็น Human Authorized Reviewer
