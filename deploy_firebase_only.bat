@echo off
setlocal EnableDelayedExpansion
chcp 65001 >nul

echo.
echo ╔══════════════════════════════════════════════════════╗
echo ║   LAWYER AGENT — Deploy ด้วย Firebase CLI เท่านั้น  ║
echo ║   ไม่ต้อง gcloud CLI                                ║
echo ╚══════════════════════════════════════════════════════╝
echo.

REM ──────────────────────────────────────────────────────
REM Step 0: ตรวจสอบ Node.js (จำเป็นสำหรับ firebase-tools)
REM ──────────────────────────────────────────────────────
where node >nul 2>&1
if errorlevel 1 (
    echo [!] ไม่พบ Node.js
    echo     ดาวน์โหลดที่: https://nodejs.org (LTS)
    pause & exit /b 1
)
echo [OK] Node.js พร้อม

REM ──────────────────────────────────────────────────────
REM Step 1: ติดตั้ง Firebase CLI ถ้ายังไม่มี
REM ──────────────────────────────────────────────────────
where firebase >nul 2>&1
if errorlevel 1 (
    echo.
    echo [1/6] ติดตั้ง Firebase CLI...
    npm install -g firebase-tools
    if errorlevel 1 (echo [!] ติดตั้งไม่สำเร็จ & pause & exit /b 1)
) else (
    echo [OK] Firebase CLI พร้อม
)

REM ──────────────────────────────────────────────────────
REM Step 2: Login Firebase
REM ──────────────────────────────────────────────────────
echo.
echo [2/6] Login Firebase (จะเปิด browser)...
firebase login --no-localhost
if errorlevel 1 (
    echo [!] Login ไม่สำเร็จ
    pause & exit /b 1
)
echo [OK] Login สำเร็จ

REM ──────────────────────────────────────────────────────
REM Step 3: เลือก / สร้าง Firebase Project
REM ──────────────────────────────────────────────────────
echo.
echo [3/6] ตั้งค่า Firebase Project
echo.
echo โปรเจกต์ที่มีอยู่:
firebase projects:list
echo.
set /p PROJECT_ID=ใส่ Project ID (หรือ Enter เพื่อสร้างใหม่ที่ console.firebase.google.com):
if "!PROJECT_ID!"=="" (
    echo เปิด https://console.firebase.google.com เพื่อสร้างโปรเจกต์ใหม่
    start "" "https://console.firebase.google.com"
    set /p PROJECT_ID=ใส่ Project ID หลังสร้างเสร็จ:
)
if "!PROJECT_ID!"=="" (echo [!] ต้องมี Project ID & pause & exit /b 1)

REM อัปเดต .firebaserc
echo { "projects": { "default": "!PROJECT_ID!" } } > .firebaserc
firebase use !PROJECT_ID!
if errorlevel 1 (echo [!] ตั้งค่า project ไม่สำเร็จ & pause & exit /b 1)
echo [OK] Project: !PROJECT_ID!

REM ──────────────────────────────────────────────────────
REM Step 4: ตั้งค่า ANTHROPIC_API_KEY เป็น Firebase Secret
REM ──────────────────────────────────────────────────────
echo.
echo [4/6] ตั้งค่า ANTHROPIC_API_KEY (จะเก็บเป็น secret ปลอดภัย)
echo.

REM ตรวจสอบว่ามี secret แล้วหรือยัง
firebase functions:secrets:get ANTHROPIC_API_KEY >nul 2>&1
if errorlevel 1 (
    set /p API_KEY=ใส่ ANTHROPIC_API_KEY (sk-ant-...):
    if "!API_KEY!"=="" (echo [!] ต้องมี API key & pause & exit /b 1)
    echo !API_KEY! | firebase functions:secrets:set ANTHROPIC_API_KEY
    if errorlevel 1 (echo [!] ตั้งค่า secret ไม่สำเร็จ & pause & exit /b 1)
    echo [OK] เก็บ ANTHROPIC_API_KEY ใน Firebase Secret Manager
) else (
    echo [OK] ANTHROPIC_API_KEY มีอยู่แล้ว (ข้าม)
    set /p UPDATE_KEY=อัปเดต key ใหม่ไหม? (y/N):
    if /i "!UPDATE_KEY!"=="y" (
        set /p API_KEY=ใส่ ANTHROPIC_API_KEY ใหม่:
        echo !API_KEY! | firebase functions:secrets:set ANTHROPIC_API_KEY
    )
)

REM อ้างอิง secret ใน main.py (เพิ่ม runWith config)
REM ── อัปเดต functions/main.py เพื่อใช้ secret ──────────
python -c "
import re, sys
path = 'functions/main.py'
content = open(path, 'r', encoding='utf-8').read()
if 'secrets=' not in content:
    old = '@https_fn.on_request('
    new = '@https_fn.on_request(\n    secrets=[\"ANTHROPIC_API_KEY\"],'
    content = content.replace(old, new, 1)
    open(path, 'w', encoding='utf-8').write(content)
    print('Updated functions/main.py to reference secret')
else:
    print('functions/main.py already has secrets config')
" 2>nul

REM ──────────────────────────────────────────────────────
REM Step 5: คัดลอกไฟล์ Python ไปยัง functions/
REM ──────────────────────────────────────────────────────
echo.
echo [5/6] เตรียมไฟล์สำหรับ deploy...

REM สร้าง functions/ directory ถ้ายังไม่มี
if not exist functions\ mkdir functions

REM คัดลอก Python files ที่จำเป็น
copy /Y app.py functions\app.py >nul
copy /Y search_engine.py functions\search_engine.py >nul
copy /Y lawyer_agent_strategy.py functions\lawyer_agent_strategy.py >nul
copy /Y lawyer_agent_tool.py functions\lawyer_agent_tool.py >nul 2>nul
copy /Y thai_law.db functions\thai_law.db >nul

if errorlevel 1 (
    echo [!] คัดลอกไฟล์บางส่วนไม่สำเร็จ (อาจไม่มีบางไฟล์ — ไม่เป็นไร)
)
echo [OK] คัดลอกไฟล์เสร็จแล้ว

REM ── แก้ Flask ให้ไม่รัน debug server ใน Cloud Functions ──
python -c "
import re
path = 'functions/app.py'
content = open(path, 'r', encoding='utf-8').read()
# ป้องกัน app.run() ถูกเรียกใน Cloud Functions
if 'if __name__' in content:
    print('app.py has __name__ guard - OK')
else:
    print('WARNING: app.py may try to run Flask server directly')
" 2>nul

REM ──────────────────────────────────────────────────────
REM Step 6: Deploy ไปยัง Firebase
REM ──────────────────────────────────────────────────────
echo.
echo [6/6] Deploy ไปยัง Firebase (ใช้เวลา ~5 นาที)...
echo       Firebase จะ build และ deploy ให้อัตโนมัติ
echo.

firebase deploy --only functions,hosting

if errorlevel 1 (
    echo.
    echo [!] Deploy ไม่สำเร็จ — ดู error ด้านบน
    echo.
    echo วิธีแก้ปัญหาที่พบบ่อย:
    echo   - "Billing not enabled" → เปิด Blaze plan ที่ console.firebase.google.com
    echo     (Cloud Functions ต้องการ Blaze plan แต่ฟรีถึง 2M requests/เดือน)
    echo   - "Permission denied" → รัน: firebase login --reauth
    echo   - "Python runtime" → ตรวจสอบ firebase.json ว่า source=functions
    pause & exit /b 1
)

REM ── ดึง URL ──────────────────────────────────────────
echo.
for /f "tokens=*" %%i in ('firebase hosting:channel:list 2^>nul ^| findstr "web.app"') do set HOSTING_URL=%%i
set APP_URL=https://!PROJECT_ID!.web.app

echo.
echo ╔══════════════════════════════════════════════════════╗
echo ║   Deploy สำเร็จ!
echo ║
echo ║   URL: !APP_URL!
echo ║   LAWYER AGENT: !APP_URL!/agent
echo ║   Search: !APP_URL!/search
echo ║
echo ║   จัดการที่: https://console.firebase.google.com
echo ╚══════════════════════════════════════════════════════╝

set /p OPEN=เปิด browser เลยไหม? (y/N):
if /i "!OPEN!"=="y" start "" "!APP_URL!"

pause
