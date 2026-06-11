@echo off
REM LAWYER AGENT — Deploy to Cloudflare Pages + Workers
REM ต้องมี: Node.js, npm, Wrangler CLI
REM วิธีใช้: double-click หรือรันใน Command Prompt

echo ================================================
echo   LAWYER AGENT — Deploy to Cloudflare
echo ================================================

REM ──── ตรวจสอบ tools ─────────────────────────────
where npx >nul 2>&1
if errorlevel 1 (
    echo ERROR: ไม่พบ Node.js
    echo ดาวน์โหลด: https://nodejs.org
    pause & exit /b 1
)

REM ติดตั้ง Wrangler ถ้ายังไม่มี
npx wrangler --version >nul 2>&1
if errorlevel 1 (
    echo ติดตั้ง Wrangler...
    npm install -g wrangler
)

REM ──── Login Cloudflare ───────────────────────────
echo.
echo [1/4] Login Cloudflare...
npx wrangler login

REM ──── สร้าง D1 Database ─────────────────────────
echo.
echo [2/4] สร้าง Cloudflare D1 database...
npx wrangler d1 create lawyer-agent-db

REM ──── Import SQLite → D1 ────────────────────────
echo.
echo [3/4] นำเข้าข้อมูลไปยัง D1...
REM Export SQLite เป็น SQL dump ก่อน
python export_to_d1.py
npx wrangler d1 execute lawyer-agent-db --file=./d1_import.sql

REM ──── Deploy Worker ─────────────────────────────
echo.
echo [4/4] Deploy Cloudflare Worker...
npx wrangler deploy

echo.
echo ================================================
echo   Deploy สำเร็จ!
echo ================================================
pause
