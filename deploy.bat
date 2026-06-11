@echo off
setlocal EnableDelayedExpansion
chcp 65001 >nul

echo.
echo ╔═══════════════════════════════════════════════════╗
echo ║   LAWYER AGENT — Deploy to Google Cloud Run       ║
echo ╚═══════════════════════════════════════════════════╝
echo.

REM ── ตรวจสอบ gcloud CLI ───────────────────────────────
where gcloud >nul 2>&1
if errorlevel 1 (
    echo [!] ไม่พบ gcloud CLI
    echo     ดาวน์โหลดที่: https://cloud.google.com/sdk/docs/install
    echo     แล้วรัน: gcloud init
    pause & exit /b 1
)

REM ── ตรวจสอบ ANTHROPIC_API_KEY ─────────────────────────
if "%ANTHROPIC_API_KEY%"=="" (
    set /p ANTHROPIC_API_KEY=ใส่ ANTHROPIC_API_KEY:
    if "!ANTHROPIC_API_KEY!"=="" (
        echo [!] ต้องมี ANTHROPIC_API_KEY
        pause & exit /b 1
    )
)

REM ── รับ Project ID ────────────────────────────────────
echo.
for /f "tokens=*" %%i in ('gcloud config get-value project 2^>nul') do set CURRENT_PROJECT=%%i
echo Project ปัจจุบัน: %CURRENT_PROJECT%
set /p PROJECT_ID=ใส่ Project ID (Enter เพื่อใช้ %CURRENT_PROJECT%):
if "%PROJECT_ID%"=="" set PROJECT_ID=%CURRENT_PROJECT%

if "%PROJECT_ID%"=="" (
    echo [!] ต้องมี Project ID
    echo     สร้าง project ใหม่ที่: https://console.cloud.google.com
    pause & exit /b 1
)

set SERVICE=lawyer-agent
set REGION=asia-southeast1

echo.
echo ┌─────────────────────────────────────────┐
echo   Project : %PROJECT_ID%
echo   Service : %SERVICE%
echo   Region  : %REGION% (Singapore)
echo └─────────────────────────────────────────┘
echo.
set /p CONFIRM=ยืนยัน deploy? (y/N):
if /i not "%CONFIRM%"=="y" ( echo ยกเลิก & pause & exit /b 0 )

REM ── Set project ────────────────────────────────────────
echo.
echo [1/4] ตั้งค่า project...
gcloud config set project %PROJECT_ID%

REM ── Enable APIs ────────────────────────────────────────
echo.
echo [2/4] เปิดใช้งาน Cloud Run API...
gcloud services enable run.googleapis.com cloudbuild.googleapis.com

REM ── Deploy โดยตรงจาก source (ไม่ต้อง Docker) ─────────
echo.
echo [3/4] Deploy to Cloud Run (จะใช้เวลา 3-5 นาที)...
echo       Google Cloud จะ build Docker image ให้อัตโนมัติ
echo.

gcloud run deploy %SERVICE% ^
    --source . ^
    --region %REGION% ^
    --platform managed ^
    --allow-unauthenticated ^
    --memory 2Gi ^
    --cpu 2 ^
    --timeout 300 ^
    --max-instances 5 ^
    --set-env-vars="ANTHROPIC_API_KEY=!ANTHROPIC_API_KEY!" ^
    --quiet

if errorlevel 1 (
    echo.
    echo [!] Deploy ไม่สำเร็จ — ดู error ด้านบน
    pause & exit /b 1
)

REM ── ดึง URL ────────────────────────────────────────────
echo.
echo [4/4] ดึง URL ของ service...
for /f "tokens=*" %%i in ('gcloud run services describe %SERVICE% --region %REGION% --format "value(status.url)" 2^>nul') do set SERVICE_URL=%%i

echo.
echo ╔═══════════════════════════════════════════════════╗
echo ║   Deploy สำเร็จ! 🎉
echo ║
echo ║   URL: !SERVICE_URL!
echo ║
echo ║   เปิดเว็บ: !SERVICE_URL!
echo ║   LAWYER AGENT: !SERVICE_URL!/agent
echo ╚═══════════════════════════════════════════════════╝
echo.

set /p OPEN=เปิด browser เลยไหม? (y/N):
if /i "%OPEN%"=="y" start "" "!SERVICE_URL!"

pause
