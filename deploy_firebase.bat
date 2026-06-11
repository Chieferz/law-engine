@echo off
REM LAWYER AGENT — Deploy to Firebase (Cloud Run + Hosting)
REM ต้องมี: gcloud CLI, firebase CLI, Docker Desktop
REM วิธีใช้: double-click ไฟล์นี้ หรือรันใน Command Prompt

echo ================================================
echo   LAWYER AGENT — Deploy to Firebase
echo ================================================

REM ──── CONFIG ────────────────────────────────────
set PROJECT_ID=lawyer-agent-th
set SERVICE=lawyer-agent
set REGION=asia-southeast1
set IMAGE=gcr.io/%PROJECT_ID%/%SERVICE%

REM ──── ตรวจสอบ tools ─────────────────────────────
where gcloud >nul 2>&1
if errorlevel 1 (
    echo ERROR: ไม่พบ gcloud CLI
    echo ดาวน์โหลด: https://cloud.google.com/sdk/docs/install
    pause & exit /b 1
)

where docker >nul 2>&1
if errorlevel 1 (
    echo ERROR: ไม่พบ Docker Desktop
    echo ดาวน์โหลด: https://www.docker.com/products/docker-desktop
    pause & exit /b 1
)

REM ──── Step 1: Set project ────────────────────────
echo.
echo [1/5] ตั้งค่า GCP Project...
gcloud config set project %PROJECT_ID%

REM ──── Step 2: Build Docker image ─────────────────
echo.
echo [2/5] Build Docker image...
docker build -t %IMAGE% .
if errorlevel 1 (echo ERROR: docker build ไม่สำเร็จ & pause & exit /b 1)

REM ──── Step 3: Push to Container Registry ─────────
echo.
echo [3/5] Push image ไปยัง GCP...
docker push %IMAGE%
if errorlevel 1 (echo ERROR: docker push ไม่สำเร็จ & pause & exit /b 1)

REM ──── Step 4: Deploy to Cloud Run ────────────────
echo.
echo [4/5] Deploy to Cloud Run...
gcloud run deploy %SERVICE% ^
    --image %IMAGE% ^
    --region %REGION% ^
    --platform managed ^
    --allow-unauthenticated ^
    --memory 1Gi ^
    --cpu 1 ^
    --max-instances 3 ^
    --set-env-vars="ANTHROPIC_API_KEY=%ANTHROPIC_API_KEY%"

if errorlevel 1 (echo ERROR: Cloud Run deploy ไม่สำเร็จ & pause & exit /b 1)

REM ──── Step 5: Deploy Firebase Hosting ────────────
echo.
echo [5/5] Deploy Firebase Hosting...
firebase deploy --only hosting

echo.
echo ================================================
echo   Deploy สำเร็จ!
echo   URL: https://%PROJECT_ID%.web.app
echo ================================================
pause
