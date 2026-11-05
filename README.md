# JadTrip open places (Thailand)

ข้อมูลร้านอาหาร คาเฟ่ ที่พัก ที่เที่ยว วัด ทั่วไทย จาก [Overture Maps Foundation](https://overturemaps.org) สำหรับช่องค้นหาตอนปักหมุดของเว็บ [JadTrip](https://jadtrip.com)

## ทำงานอย่างไร

- ทุกวันจันทร์ GitHub จะตรวจว่า Overture ออกข้อมูลรุ่นใหม่หรือยัง ถ้ามี จะสร้างไฟล์ข้อมูลของไทยใหม่ แล้วเผยแพร่เป็น **Release** ชื่อ `op-<รุ่น>` (เช่น `op-2026-11-18.0`)
- หลังบ้าน JadTrip (ปลั๊กอินวางแผนทริป → ตั้งค่า → ข้อมูลร้านแบบเปิด) จะเห็นว่ามีรุ่นใหม่ แล้วกดปุ่มเดียวเพื่อดาวน์โหลดและนำเข้า
- ไม่ต้องแก้อะไรในที่เก็บนี้ ไฟล์ `status.json` จะถูกอัปเดตทุกสัปดาห์โดยอัตโนมัติ (ทำให้ GitHub ไม่หยุดงานตามเวลาที่ตั้งไว้)

## สั่งสร้างเอง

แท็บ **Actions** → **build open places** → **Run workflow** (ปล่อยช่องว่างไว้ = รุ่นล่าสุด, ติ๊ก *force* = สร้างซ้ำรุ่นเดิม)

## ไฟล์

| ไฟล์ | หน้าที่ |
|---|---|
| `.github/workflows/build.yml` | ขั้นตอนอัตโนมัติ (ตรวจรุ่น → ดึงข้อมูลไทย → สร้างไฟล์ → เผยแพร่) |
| `build/newest.py` | หารุ่นล่าสุดจากรายการรุ่นของ Overture |
| `build/extract.py` | ดึงเฉพาะสถานที่ในประเทศไทยจากไฟล์ของ Overture |
| `build/build.py` | คัดประเภท จังหวัด ความน่าเชื่อถือ ตัดซ้ำ แล้วแบ่งเป็นไฟล์ `op_001.tsv.gz …` + `manifest.json` |
| `build/geo_prov.json`, `build/prov_slugs.json` | ขอบเขต 77 จังหวัด (ชุดเดียวกับปลั๊กอิน) |
| `build/NOTICE.tpl` | เครดิตและสัญญาอนุญาตของข้อมูล |

## Licence / attribution

Data: Overture Maps Foundation (overturemaps.org). Sources keep their licences — CDLA-Permissive-2.0 (Meta, Microsoft and others),
Apache-2.0 (Foursquare, see its NOTICE), CC0 (AllThePlaces). Details in `NOTICE.txt` of every release. Build scripts: MIT.
