# Talib Club — Book Layout Formatter

A local React/Vite interface and FastAPI DOCX formatting service. Upload a manuscript to download a ZIP containing Canva, Spine Print, and Saddle-Stitch A5 editions.

## Run locally

On Windows, run `start.ps1` from PowerShell. It installs missing dependencies, starts the API and frontend, and opens the app:

```powershell
./start.ps1
```

With Docker Desktop, from this directory:

```sh
docker compose up --build
```

Open [http://localhost:5173](http://localhost:5173). The local API uses port `8002`; its health check is at [http://localhost:8002/health](http://localhost:8002/health). The development frontend proxies `/api` to the local formatter service.

For development without Docker, install Python dependencies with `pip install -r backend/requirements.txt`, run `uvicorn main:app --app-dir backend --reload --port 8002`, then run `npm install && npm run dev` from `frontend/`.

## เปิดเว็บให้เครื่องอื่นใช้งานผ่านอินเทอร์เน็ต

โปรเจกต์นี้ใช้ Render Blueprint สร้างทั้งหน้าเว็บและ API พร้อมตั้ง URL เชื่อมต่อและ CORS ให้อัตโนมัติ

1. สร้าง repository บน GitHub แล้ว push โฟลเดอร์โปรเจกต์นี้ขึ้นไป โดย `.gitignore` กันไฟล์ใน `work/` และ `outputs/` ซึ่งอาจมีต้นฉบับหรือไฟล์ที่สร้างแล้วไว้ให้
2. ใน Render เลือก **New → Blueprint** แล้วเชื่อม repository นั้น
3. Deploy Blueprint จาก `render.yaml` แล้วเปิด URL ของ `talib-club-formatter-web` บนโทรศัพท์หรือคอมพิวเตอร์เครื่องอื่น

Blueprint จะสร้างเว็บหน้าเดียวแบบ static และ API แยกกันใน region Singapore จากนั้นเชื่อม URL ให้เอง ไฟล์ต้นฉบับจะถูกประมวลผลในหน่วยความจำโดยไม่บันทึกไฟล์อัปโหลดลงเซิร์ฟเวอร์ จำกัดไฟล์อัปโหลดไว้ที่ 25 MB ส่วนการบันทึกพจนานุกรมและเทมเพลตกลางต้องใช้รหัสผู้ดูแลจากตัวแปร `TALIB_ADMIN_TOKEN` ใน Environment ของ API service

Blueprint ใช้แผนฟรีเพื่อเริ่มต้นได้ แต่ API จะพักหลังไม่มีคำขอ 15 นาที และอาจใช้เวลาประมาณหนึ่งนาทีในการตื่นเมื่อมีคนเรียกครั้งถัดไป การแก้พจนานุกรมหรือเทมเพลตที่บันทึกลงไฟล์ของ API อาจหายเมื่อ service พักหรือเริ่มใหม่ หากต้องการให้ API เปิดตลอดและเก็บค่าที่แก้ไว้ ให้เปลี่ยนเป็นแผนแบบเสียเงินและเพิ่ม persistent disk ให้ API

## Typography and fonts

The preview uses installed Sarabun/Amiri family fonts when present and system fallbacks otherwise, without blocking on a remote font request. Put licensed `THSarabunPSK.ttf`, bold/italic variants, and `KFGQPCUthmanicScriptHAFS.ttf` under `frontend/public/fonts/` to use bundled preview fonts. Word users need the required font families installed for exact rendering; proprietary fonts are not embedded.

## Layout options

The UI is in Thai. Choose one of three output profiles (Canva, perfect bound, or saddle stitch) and one of eight editable book layout templates from `data/talib_templates.json`. The pre-export inspector classifies paragraphs and table cells and allows a manual class override for uncertain blocks. Component values can be edited live, saved as templates, and duplicated to add further choices. The custom dictionary can be edited in the UI or through `GET/PUT /dictionary`.

The service sets A5 dimensions, edition margins, page background, font/theme/language properties, precision Thai segmentation, Arabic run properties, and alternating page footers. Existing cover/TOC material stays in the manuscript. It preserves an existing blank front-matter section, or creates one before the first chapter when a cover is detected. Citation definitions at the end of the manuscript are converted to native Word footnotes; images, tables, callouts, and hyperlinks remain in the DOCX package.

Run the OOXML checker on an exported edition:

```sh
python backend/tests/verify_docx.py path/to/book_Canva.docx --profile canva
python backend/tests/verify_docx.py path/to/book_SpinePrint.docx --profile spine
python backend/tests/verify_docx.py path/to/book_SaddleStitch.docx --profile saddle
```

LibreOffice PDF preview is not included in this version. Verify complex manuscripts in Word before print production.
