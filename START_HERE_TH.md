# เริ่มจากไฟล์นี้ — LoadWise Rover

ตอนนี้โครงการมีโค้ดและผลรันบน Windows แล้ว สมาชิกทีมให้เริ่มที่ [README](README.md) และ [คู่มือเข้าทีม](docs/TEAM_ONBOARDING.md) แล้วใช้ [พรอมป์สำหรับสมาชิก](CODEX_TEAMMATE_PROMPT.txt) กับ clone ของตัวเอง ขั้นตอนเริ่มจาก ZIP ด้านล่างเป็นบันทึกสำหรับการตั้งต้นครั้งแรก

## เริ่มบนคอมของเจ้าของโปรเจกต์

1. แตก ZIP แล้วเปิดโฟลเดอร์ `loadwise-rover` เป็นโปรเจกต์ใน Codex
2. ตรวจว่าเห็น `AGENTS.md`, `CODEX_MASTER_PROMPT.txt`, `src/` และ `bench/`
3. ส่งข้อความด้านล่างให้ Codex:

> อ่าน START_HERE_TH.md, AGENTS.md และ CODEX_MASTER_PROMPT.txt ให้ครบ แล้วลงมือทำตาม เรามีทีม 5 คนและยังไม่ได้เริ่ม ใช้ starter ในโฟลเดอร์นี้เป็นฐาน ติดตั้ง dependencies ที่จำเป็น ตั้งค่าและทดสอบจริง พร้อมจัด private GitHub repo ให้เพื่อนทำต่อได้ ถ้าติดล็อกอินหรือสิทธิ์ที่ไม่มีให้บอกเฉพาะสิ่งที่ฉันต้องทำ แล้วทำงานส่วนอื่นต่อ

Codex ต้องอ่านไฟล์จริงในโฟลเดอร์นี้ หากยังมองไม่เห็น ให้เลือกโฟลเดอร์ที่แตก ZIP แล้วให้ถูกก่อน

## สิ่งที่ Codex ได้รับคำสั่งให้ทำ

- ตรวจเครื่องและติดตั้งเครื่องมือที่จำเป็นตามระบบที่รองรับ
- ใช้โค้ด starter เดิม รัน build/tests และเก็บผลจริง
- เลือกวิธีตั้งค่า QNX ให้ตรงเครื่องและสิทธิ์ใช้งาน
- สร้างหรือเชื่อม private GitHub repo ของโปรเจกต์เมื่อมีบัญชีและสิทธิ์ที่เหมาะสม
- ทำ bootstrap/preflight, CI และคู่มือสำหรับเพื่อน แล้วลองจาก fresh clone
- แบ่งงาน 5 คน ใช้ branch/pull request และอัปเดตสถานะงานให้คนถัดไปทำต่อได้
- พัฒนา QNX, simulator และเดโมตาม master prompt พร้อมแยกผลที่ทดสอบแล้วจากงานที่ยังไม่เสร็จ

## ให้เพื่อนทำต่ออย่างไร

เมื่อ Codex ตั้ง GitHub เสร็จ ให้เจ้าของโปรเจกต์ยืนยัน GitHub handle ของเพื่อนเพื่อเพิ่มสิทธิ์ แล้วแต่ละคน clone จาก URL จริงใน `docs/TEAM_ONBOARDING.md`

เพื่อนเปิด clone ของตัวเองใน Codex และใช้ `CODEX_TEAMMATE_PROMPT.txt` พร้อมบอกงานหรือบทบาทที่ได้รับ ไม่ต้องเริ่มสร้าง repo ใหม่คนละอัน

ใช้ GitHub เป็นที่เก็บโค้ดหลัก ส่วน CAD/คลิปขนาดใหญ่ค่อยใช้ Drive หรือที่เก็บ assets ที่ทีมตกลงกัน โดยมีเวอร์ชันและ checksum ตาม `docs/ASSETS.md`

## สถานะจริงของ ZIP

มี C++ governor, Python plant แบบ 1 มิติ, tests และตัวอย่าง search/reduce/replay จาก starter เดิมแล้ว
ทดสอบ integrity บน Linux x86_64 ผ่าน 124 C++ checks และ 16 Python tests; ดู `results/pack_validation/`

QNX/Gazebo integration, ระบบ bootstrap อัตโนมัติ และ GitHub repo ยังเป็นงานที่ Codex ต้องลงมือทำบนเครื่องและบัญชีที่เข้าถึงได้ ชุดนี้ไม่มี proprietary SDK, license, VM image หรือ credentials

ถ้าคุณทำงานต่อใน repo เดิมไปแล้ว ให้ Codex เปรียบเทียบและรวมเฉพาะไฟล์ที่ต้องใช้ โดยเก็บงานเดิมไว้
