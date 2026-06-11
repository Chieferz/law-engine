# วิธี Deploy LAWYER AGENT

## ✅ วิธีที่ 1: Google Cloud Run (แนะนำ)

### ต้องติดตั้งก่อน
1. [Google Cloud SDK (gcloud)](https://cloud.google.com/sdk/docs/install)
2. สร้าง project ใน [Google Cloud Console](https://console.cloud.google.com)

### ขั้นตอน
```
1. เปิด Command Prompt ใน folder นี้
2. gcloud auth login      ← login Google account
3. set ANTHROPIC_API_KEY=sk-ant-xxxx
4. double-click deploy.bat
```

**ค่าใช้จ่าย**: Cloud Run free tier = 2 ล้าน requests/เดือน ฟรี  
**URL**: จะได้ URL เช่น `https://lawyer-agent-xxxxx-as.a.run.app`

---

## ⚠️ ทำไมไม่ใช้ Cloudflare Workers?
Cloudflare Workers มี CPU time limit 50ms ซึ่งไม่พอสำหรับการเรียก Anthropic API (ใช้เวลา 10-30+ วิ)  
Cloudflare เหมาะสำหรับ static sites เท่านั้น  
**Google Cloud Run** ไม่มี timeout ปัญหานี้ (ตั้งได้ถึง 3600 วิ)

---

## 🔧 ทดสอบบนเครื่องก่อน
```
pip install flask anthropic python-docx reportlab pythainlp
set ANTHROPIC_API_KEY=sk-ant-xxxx
python app.py
เปิด http://localhost:5000
```
