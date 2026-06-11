@echo off
setlocal EnableDelayedExpansion
chcp 65001 >nul

echo.
echo ╔══════════════════════════════════════════════════════╗
echo ║   LAWYER AGENT — Push to GitHub (สำหรับ Render.com) ║
echo ╚══════════════════════════════════════════════════════╝
echo.

REM ── ตรวจสอบ Git ──────────────────────────────────────────
where git >nul 2>&1
if errorlevel 1 (
    echo [!] ไม่พบ Git
    echo     ดาวน์โหลด: https://git-scm.com/download/win
    pause & exit /b 1
)
echo [OK] Git พร้อม

REM ── ถาม GitHub repo URL ──────────────────────────────────
echo.
echo ขั้นตอน:
echo   1. ไปที่ github.com → New repository → ชื่อ "law-engine"
echo   2. อย่า init README (ให้ว่างเปล่า)
echo   3. Copy URL ของ repo
echo.
set /p REPO_URL=วาง GitHub repo URL ที่นี่ (เช่น https://github.com/username/law-engine.git):
if "!REPO_URL!"=="" (echo [!] ต้องมี repo URL & pause & exit /b 1)

REM ── Init Git และ push ─────────────────────────────────────
echo.
echo กำลัง push ไฟล์ไปยัง GitHub...

git init
git add .
git commit -m "Initial commit: LAWYER AGENT law search engine"
git branch -M main
git remote remove origin >nul 2>&1
git remote add origin !REPO_URL!
git push -u origin main

if errorlevel 1 (
    echo.
    echo [!] Push ไม่สำเร็จ — ตรวจสอบ:
    echo     - repo URL ถูกต้องไหม
    echo     - login GitHub แล้วหรือยัง (รัน: git config --global credential.helper manager)
    pause & exit /b 1
)

echo.
echo ╔══════════════════════════════════════════════════════╗
echo ║   Push สำเร็จ!
echo ║
echo ║   ขั้นต่อไป — ทำใน Render.com:
echo ║   1. ไป https://render.com → New → Web Service
echo ║   2. Connect GitHub repo "law-engine"
echo ║   3. Render จะอ่าน render.yaml อัตโนมัติ
echo ║   4. ตั้งค่า ANTHROPIC_API_KEY ใน Environment
echo ║   5. กด Deploy
echo ╚══════════════════════════════════════════════════════╝
echo.

set /p OPEN=เปิด Render.com เลยไหม? (y/N):
if /i "!OPEN!"=="y" start "" "https://dashboard.render.com/new/web"

pause
