"""
LAWYER AGENT — Web App
Flask web application สำหรับค้นหาคำพิพากษาฎีกาและ chat กับ LAWYER AGENT

วิธีรัน:
    pip install flask python-docx reportlab
    set ANTHROPIC_API_KEY=sk-ant-...
    python app.py
    เปิด http://localhost:5000
"""

import os, sys, json, io, re
from pathlib import Path
from datetime import datetime

from flask import (Flask, render_template_string, request, jsonify,
                   send_file, redirect, url_for, Response)

# ── Import search engine & agent ──────────────────────────────────────────────
BASE_DIR = Path(__file__).parent
sys.path.insert(0, str(BASE_DIR))

from search_engine import LawSearchEngine, DEFAULT_DB_PATH
from lawyer_agent_tool import handle_tool_call
from lawyer_agent_strategy import run_agent, LAW_SEARCH_TOOL, SYSTEM_PROMPT

app = Flask(__name__)
app.secret_key = os.urandom(24)

# singleton engine
_engine = LawSearchEngine()

CATEGORIES = [
    "กฎหมายอาญา", "กฎหมายแพ่ง", "กฎหมายพาณิชย์",
    "กฎหมายครอบครัว", "กฎหมายที่ดิน", "กฎหมายแรงงาน",
    "กฎหมายภาษี", "กฎหมายปกครอง", "กฎหมายทรัพย์สินทางปัญญา",
]

# ─── HTML Base Template ───────────────────────────────────────────────────────

BASE_HTML = """<!DOCTYPE html>
<html lang="th">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{% block title %}LAWYER AGENT{% endblock %} — ระบบค้นหาฎีกาไทย</title>
<link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
<link href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.0/font/bootstrap-icons.css" rel="stylesheet">
<style>
  :root{--primary:#1a3a5c;--accent:#c8a96e;--bg:#f8f6f2}
  body{background:var(--bg);font-family:'Sarabun',sans-serif}
  .navbar{background:var(--primary)!important}
  .navbar-brand{color:var(--accent)!important;font-weight:700;font-size:1.3rem}
  .nav-link{color:#ccd6e0!important}
  .nav-link:hover,.nav-link.active{color:var(--accent)!important}
  .hero{background:linear-gradient(135deg,var(--primary) 0%,#2d6a9f 100%);color:#fff;padding:2.5rem 0}
  .hero h1{font-size:2rem;font-weight:700}
  .hero .lead{color:#a8d4f5}
  .search-box{background:#fff;border-radius:12px;padding:1.5rem;box-shadow:0 4px 20px rgba(0,0,0,.1)}
  .search-box .form-control,.search-box .form-select{border-radius:8px;border:1.5px solid #d0d7de}
  .search-box .btn-search{background:var(--primary);color:#fff;border-radius:8px;padding:.6rem 2rem;font-weight:600}
  .search-box .btn-search:hover{background:#2d6a9f;color:#fff}
  .case-card{background:#fff;border-radius:10px;border:1px solid #e2e8f0;margin-bottom:1rem;transition:.2s}
  .case-card:hover{box-shadow:0 4px 16px rgba(0,0,0,.1);border-color:#a8d4f5}
  .case-card .case-id{color:var(--primary);font-weight:700;font-size:1.1rem}
  .badge-guilty{background:#dc3545}
  .badge-acquit{background:#198754}
  .badge-law{background:var(--primary)}
  .law-card{background:#fff;border-radius:10px;border-left:4px solid var(--accent);padding:1rem 1.2rem;margin-bottom:.8rem}
  .chat-container{height:calc(100vh - 200px);display:flex;flex-direction:column}
  .chat-messages{flex:1;overflow-y:auto;padding:1rem;background:#fff;border-radius:10px;border:1px solid #e2e8f0}
  .msg-user{background:var(--primary);color:#fff;border-radius:18px 18px 4px 18px;padding:.8rem 1.2rem;max-width:75%;margin-left:auto;margin-bottom:.8rem}
  .msg-agent{background:#fff;border:1px solid #e2e8f0;border-radius:4px 18px 18px 18px;padding:.8rem 1.2rem;max-width:85%;margin-bottom:.8rem}
  .msg-agent pre,.msg-agent code{white-space:pre-wrap;font-family:inherit}
  .chat-input-area{background:#fff;border-radius:10px;border:1px solid #e2e8f0;padding:1rem;margin-top:.8rem}
  .stat-card{background:#fff;border-radius:10px;padding:1.2rem;text-align:center;border:1px solid #e2e8f0}
  .stat-card .num{font-size:2rem;font-weight:700;color:var(--primary)}
  .highlight{background:#fff3cd;padding:0 2px;border-radius:3px}
  .pagination .page-link{color:var(--primary)}
  .pagination .page-item.active .page-link{background:var(--primary);border-color:var(--primary)}
  .spinner-search{display:none}
  .exporting{display:none}
  @media(max-width:576px){.hero h1{font-size:1.4rem}}
</style>
<link href="https://fonts.googleapis.com/css2?family=Sarabun:wght@400;600;700&display=swap" rel="stylesheet">
</head>
<body>
<nav class="navbar navbar-expand-lg">
  <div class="container">
    <a class="navbar-brand" href="/"><i class="bi bi-balance-scale me-2"></i>LAWYER AGENT</a>
    <button class="navbar-toggler" type="button" data-bs-toggle="collapse" data-bs-target="#nav">
      <span class="navbar-toggler-icon"></span></button>
    <div class="collapse navbar-collapse" id="nav">
      <ul class="navbar-nav ms-auto">
        <li class="nav-item"><a class="nav-link {% if page=='home' %}active{% endif %}" href="/"><i class="bi bi-search me-1"></i>ค้นหาฎีกา</a></li>
        <li class="nav-item"><a class="nav-link {% if page=='agent' %}active{% endif %}" href="/agent"><i class="bi bi-robot me-1"></i>LAWYER AGENT</a></li>
        <li class="nav-item"><a class="nav-link" href="/stats"><i class="bi bi-bar-chart me-1"></i>สถิติ</a></li>
      </ul>
    </div>
  </div>
</nav>
{% block content %}{% endblock %}
<script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/js/bootstrap.bundle.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/marked/marked.min.js"></script>
{% block scripts %}{% endblock %}
</body></html>"""

# ─── Home / Search page ───────────────────────────────────────────────────────

HOME_HTML = BASE_HTML.replace("{% block title %}LAWYER AGENT{% endblock %}","ค้นหาคำพิพากษาฎีกา").replace("{% block content %}{% endblock %}","""
{% block content %}
<div class="hero">
  <div class="container">
    <h1><i class="bi bi-balance-scale me-2"></i>ระบบค้นหาคำพิพากษาฎีกาไทย</h1>
    <p class="lead">ค้นหาคำพิพากษาศาลฎีกาและตัวบทกฎหมาย พร้อม AI วิเคราะห์กลยุทธ์คดี</p>
  </div>
</div>
<div class="container mt-4">
  <div class="search-box">
    <form method="GET" action="/search" id="searchForm">
      <div class="row g-3">
        <div class="col-12">
          <div class="input-group input-group-lg">
            <span class="input-group-text bg-white"><i class="bi bi-search text-muted"></i></span>
            <input type="text" name="q" class="form-control form-control-lg"
              placeholder="ค้นหา เช่น หมิ่นประมาท, ยักยอก, ละเมิด, สัญญา..."
              value="{{ q }}" autofocus required>
            <button class="btn btn-search btn-lg" type="submit">ค้นหา</button>
          </div>
        </div>
        <div class="col-md-3">
          <select name="search_type" class="form-select">
            <option value="all" {% if search_type=='all' %}selected{% endif %}>ทั้งคดีและกฎหมาย</option>
            <option value="cases" {% if search_type=='cases' %}selected{% endif %}>เฉพาะคำพิพากษา</option>
            <option value="laws" {% if search_type=='laws' %}selected{% endif %}>เฉพาะตัวบทกฎหมาย</option>
          </select>
        </div>
        <div class="col-md-3">
          <select name="category" class="form-select">
            <option value="">ทุกหมวดกฎหมาย</option>
            {% for cat in categories %}
            <option value="{{ cat }}" {% if category==cat %}selected{% endif %}>{{ cat }}</option>
            {% endfor %}
          </select>
        </div>
        <div class="col-md-2">
          <input type="number" name="year_from" class="form-control" placeholder="ปีเริ่มต้น" value="{{ year_from }}">
        </div>
        <div class="col-md-2">
          <input type="number" name="year_to" class="form-control" placeholder="ปีสิ้นสุด" value="{{ year_to }}">
        </div>
        <div class="col-md-2">
          <select name="is_guilty" class="form-select">
            <option value="">ทุกผล</option>
            <option value="1" {% if is_guilty=='1' %}selected{% endif %}>ตัดสินว่าผิด</option>
            <option value="0" {% if is_guilty=='0' %}selected{% endif %}>ยกฟ้อง</option>
          </select>
        </div>
      </div>
    </form>
  </div>

  {% if not q %}
  <div class="row mt-4">
    <div class="col-12"><h5 class="text-muted mb-3"><i class="bi bi-clock-history me-2"></i>หมวดกฎหมายยอดนิยม</h5></div>
    {% for cat in categories %}
    <div class="col-6 col-md-3 mb-2">
      <a href="/search?q={{ cat }}&search_type=cases" class="btn btn-outline-secondary w-100 text-start">
        <i class="bi bi-folder me-1"></i>{{ cat }}</a>
    </div>
    {% endfor %}
  </div>
  {% endif %}
</div>
{% endblock %}""").replace("{% block scripts %}{% endblock %}","")


# ─── Search Results Template ──────────────────────────────────────────────────

RESULTS_HTML = """<!DOCTYPE html>
<html lang="th">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ผลการค้นหา "{{ q }}" — LAWYER AGENT</title>
<link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
<link href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.0/font/bootstrap-icons.css" rel="stylesheet">
<link href="https://fonts.googleapis.com/css2?family=Sarabun:wght@400;600;700&display=swap" rel="stylesheet">
<style>
:root{--primary:#1a3a5c;--accent:#c8a96e;--bg:#f8f6f2}
body{background:var(--bg);font-family:'Sarabun',sans-serif}
.navbar{background:var(--primary)!important}.navbar-brand{color:var(--accent)!important;font-weight:700}
.nav-link{color:#ccd6e0!important}.nav-link:hover{color:var(--accent)!important}
.case-card{background:#fff;border-radius:10px;border:1px solid #e2e8f0;padding:1.2rem;margin-bottom:1rem;transition:.2s;cursor:pointer}
.case-card:hover{box-shadow:0 4px 16px rgba(0,0,0,.1);border-color:#a8d4f5;text-decoration:none}
.case-id{color:var(--primary);font-weight:700;font-size:1.05rem}
.law-card{background:#fff;border-radius:10px;border-left:4px solid var(--accent);padding:1rem;margin-bottom:.8rem}
.badge-guilty{background:#dc3545;color:#fff;padding:2px 8px;border-radius:4px;font-size:.8rem}
.badge-acquit{background:#198754;color:#fff;padding:2px 8px;border-radius:4px;font-size:.8rem}
.verdict-text{color:#555;font-size:.92rem;line-height:1.6}
.search-summary{background:var(--primary);color:#fff;padding:.8rem 1rem;border-radius:8px;margin-bottom:1.2rem}
.filter-bar{background:#fff;border-radius:8px;padding:.8rem 1rem;border:1px solid #e2e8f0;margin-bottom:1rem}
.btn-analyze{background:var(--accent);color:#1a3a5c;font-weight:700;border:none;border-radius:8px;padding:.5rem 1.2rem}
.btn-analyze:hover{background:#b8941a;color:#fff}
</style>
</head>
<body>
<nav class="navbar navbar-expand-lg">
  <div class="container">
    <a class="navbar-brand" href="/"><i class="bi bi-balance-scale me-2"></i>LAWYER AGENT</a>
    <div class="ms-auto d-flex gap-2">
      <a href="/agent" class="btn btn-sm btn-outline-light"><i class="bi bi-robot me-1"></i>AI วิเคราะห์</a>
    </div>
  </div>
</nav>

<div class="container mt-3">
  <!-- Quick search bar -->
  <form method="GET" action="/search" class="mb-3">
    <div class="input-group">
      <input type="text" name="q" class="form-control" value="{{ q }}" placeholder="ค้นหา...">
      <input type="hidden" name="search_type" value="{{ search_type }}">
      <input type="hidden" name="category" value="{{ category }}">
      <input type="hidden" name="year_from" value="{{ year_from }}">
      <input type="hidden" name="year_to" value="{{ year_to }}">
      <input type="hidden" name="is_guilty" value="{{ is_guilty }}">
      <button class="btn btn-primary" type="submit" style="background:var(--primary);border-color:var(--primary)">ค้นหา</button>
    </div>
  </form>

  <div class="search-summary">
    <strong>ผลการค้นหา "{{ q }}"</strong>
    — พบ <strong>{{ total_cases }} คำพิพากษา</strong> และ <strong>{{ total_laws }} มาตรา</strong>
    {% if category %} | หมวด: {{ category }}{% endif %}
    {% if year_from or year_to %} | ปี: {{ year_from or '?' }}–{{ year_to or 'ปัจจุบัน' }}{% endif %}
    <a href="/agent?q={{ q|urlencode }}" class="btn btn-analyze btn-sm ms-2 float-end">
      <i class="bi bi-robot me-1"></i>ให้ AI วิเคราะห์คดีนี้</a>
  </div>

  <div class="row">
    <!-- Cases -->
    <div class="col-lg-8">
      {% if cases %}
      <h5 class="mb-3"><i class="bi bi-gavel me-2"></i>คำพิพากษาฎีกา ({{ total_cases }} คดี)</h5>
      {% for c in cases %}
      <a href="/case/{{ c.case_id|replace('/', '-') }}" class="case-card d-block text-decoration-none">
        <div class="d-flex justify-content-between align-items-start mb-1">
          <span class="case-id"><i class="bi bi-bookmark-fill me-1"></i>ฎีกาที่ {{ c.case_id }}</span>
          <div>
            {% if c.is_guilty == 1 %}<span class="badge-guilty me-1">ผิด</span>
            {% elif c.is_guilty == 0 %}<span class="badge-acquit me-1">ยกฟ้อง</span>{% endif %}
            {% if c.year %}<span class="badge bg-secondary">พ.ศ. {{ c.year }}</span>{% endif %}
          </div>
        </div>
        {% if c.law_ids %}<small class="text-muted"><i class="bi bi-book me-1"></i>{{ c.law_ids }}</small><br>{% endif %}
        <p class="verdict-text mt-1 mb-0">{{ (c.verdict or c.decision or '')[:280] }}{% if (c.verdict or c.decision or '')|length > 280 %}…{% endif %}</p>
      </a>
      {% endfor %}

      <!-- Pagination -->
      {% if total_cases > per_page %}
      <nav class="mt-3">
        <ul class="pagination">
          {% if page > 1 %}
          <li class="page-item"><a class="page-link" href="?q={{ q|urlencode }}&search_type={{ search_type }}&category={{ category|urlencode }}&year_from={{ year_from }}&year_to={{ year_to }}&is_guilty={{ is_guilty }}&page={{ page-1 }}">‹ ก่อน</a></li>
          {% endif %}
          <li class="page-item disabled"><a class="page-link">หน้า {{ page }} / {{ (total_cases // per_page) + 1 }}</a></li>
          {% if page * per_page < total_cases %}
          <li class="page-item"><a class="page-link" href="?q={{ q|urlencode }}&search_type={{ search_type }}&category={{ category|urlencode }}&year_from={{ year_from }}&year_to={{ year_to }}&is_guilty={{ is_guilty }}&page={{ page+1 }}">ถัดไป ›</a></li>
          {% endif %}
        </ul>
      </nav>
      {% endif %}
      {% else %}
      <div class="alert alert-info"><i class="bi bi-info-circle me-2"></i>ไม่พบคำพิพากษาที่ตรงกัน</div>
      {% endif %}
    </div>

    <!-- Laws sidebar -->
    <div class="col-lg-4">
      {% if laws %}
      <h5 class="mb-3"><i class="bi bi-book me-2"></i>ตัวบทกฎหมาย ({{ total_laws }} มาตรา)</h5>
      {% for l in laws %}
      <div class="law-card">
        <div class="d-flex justify-content-between mb-1">
          <strong>{{ l.law_name }} ม.{{ l.section_number }}</strong>
          <span class="badge {% if l.is_current %}bg-success{% else %}bg-secondary{% endif %} small">
            {% if l.is_current %}ปัจจุบัน{% else %}สิ้นสุดแล้ว{% endif %}</span>
        </div>
        <p class="text-muted small mb-0">{{ l.content[:200] }}…</p>
      </div>
      {% endfor %}
      {% endif %}

      <!-- Export -->
      {% if cases %}
      <div class="mt-3 p-3 bg-white rounded border">
        <h6><i class="bi bi-download me-1"></i>Export ผลการค้นหา</h6>
        <a href="/export/search?q={{ q|urlencode }}&format=docx" class="btn btn-outline-primary btn-sm w-100 mb-1">
          <i class="bi bi-file-earmark-word me-1"></i>Word (.docx)</a>
        <a href="/export/search?q={{ q|urlencode }}&format=pdf" class="btn btn-outline-danger btn-sm w-100">
          <i class="bi bi-file-earmark-pdf me-1"></i>PDF</a>
      </div>
      {% endif %}
    </div>
  </div>
</div>
<script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/js/bootstrap.bundle.min.js"></script>
</body></html>"""


# ─── Agent Chat Template ──────────────────────────────────────────────────────

AGENT_HTML = """<!DOCTYPE html>
<html lang="th">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>LAWYER AGENT — วิเคราะห์คดี</title>
<link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
<link href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.0/font/bootstrap-icons.css" rel="stylesheet">
<link href="https://fonts.googleapis.com/css2?family=Sarabun:wght@400;600;700&display=swap" rel="stylesheet">
<style>
:root{--primary:#1a3a5c;--accent:#c8a96e}
body{background:#f0f2f5;font-family:'Sarabun',sans-serif;height:100vh;display:flex;flex-direction:column}
.navbar{background:var(--primary)!important;flex-shrink:0}
.navbar-brand{color:var(--accent)!important;font-weight:700}
.chat-wrapper{flex:1;display:flex;flex-direction:column;overflow:hidden;padding:1rem}
.chat-messages{flex:1;overflow-y:auto;padding:.5rem;display:flex;flex-direction:column;gap:.8rem}
.msg-user{background:var(--primary);color:#fff;border-radius:18px 18px 4px 18px;padding:.8rem 1.2rem;max-width:75%;align-self:flex-end}
.msg-agent{background:#fff;border:1px solid #e2e8f0;border-radius:4px 18px 18px 18px;padding:1rem 1.2rem;max-width:90%;align-self:flex-start;line-height:1.8}
.msg-agent h3{font-size:1rem;color:var(--primary);margin-top:.8rem}
.msg-agent h4{font-size:.95rem;margin-top:.6rem}
.msg-thinking{background:#e8f4fd;border:1px dashed #a8d4f5;border-radius:8px;padding:.6rem 1rem;max-width:70%;align-self:flex-start;font-style:italic;color:#5a6a7e;font-size:.9rem;animation:pulse 1.5s infinite}
@keyframes pulse{0%,100%{opacity:.7}50%{opacity:1}}
.chat-input-area{background:#fff;border-radius:12px;padding:1rem;box-shadow:0 2px 8px rgba(0,0,0,.08);flex-shrink:0}
.btn-send{background:var(--primary);color:#fff;border:none;border-radius:8px;padding:.5rem 1.5rem;font-weight:600}
.btn-send:hover{background:#2d6a9f;color:#fff}
.ref-chips{display:flex;flex-wrap:wrap;gap:.4rem;margin-top:.6rem}
.chip-deka{background:#e8f4fd;color:var(--primary);border-radius:20px;padding:2px 10px;font-size:.8rem;text-decoration:none}
.chip-deka:hover{background:var(--primary);color:#fff}
.chip-law{background:#fff8e8;color:#856404;border-radius:20px;padding:2px 10px;font-size:.8rem}
.example-btns{display:flex;flex-wrap:wrap;gap:.4rem;margin-bottom:.8rem}
.example-btns .btn{font-size:.8rem;border-radius:20px}
.export-bar{display:flex;gap:.5rem;margin-top:.6rem}
</style>
</head>
<body>
<nav class="navbar">
  <div class="container-fluid px-3">
    <a class="navbar-brand" href="/"><i class="bi bi-balance-scale me-2"></i>LAWYER AGENT</a>
    <div class="ms-auto d-flex gap-2">
      <a href="/" class="btn btn-sm btn-outline-light"><i class="bi bi-search me-1"></i>ค้นหาฎีกา</a>
    </div>
  </div>
</nav>

<div class="chat-wrapper">
  <div id="chatMessages" class="chat-messages">
    <div class="msg-agent">
      <strong><i class="bi bi-robot me-1"></i>LAWYER AGENT พร้อมให้คำปรึกษา</strong><br>
      เล่าข้อเท็จจริงของคดีให้ฟัง แล้วผมจะวิเคราะห์:<br>
      • แนวทางดำเนินคดี / ต่อสู้คดี<br>
      • อ้างอิงคำพิพากษาฎีกาจริง<br>
      • ตัวบทกฎหมายที่เกี่ยวข้อง<br>
      • ประเมินโอกาสและความเสี่ยง
      <div class="example-btns mt-2">
        <button class="btn btn-outline-primary btn-sm" onclick="setInput('จำเลยถูกฟ้องหมิ่นประมาทโดยการโฆษณา โพสต์ Facebook กล่าวหาว่าโจทก์โกงลูกค้า มีหลักฐานภาพถ่ายและใบเสร็จ')">ตัวอย่าง: หมิ่นประมาท</button>
        <button class="btn btn-outline-primary btn-sm" onclick="setInput('ถูกเลิกจ้างโดยไม่มีเหตุ ทำงาน 6 ปี เงินเดือน 30,000 ไม่ได้ค่าชดเชย ควรทำอย่างไร')">ตัวอย่าง: แรงงาน</button>
        <button class="btn btn-outline-primary btn-sm" onclick="setInput('ถูกฟ้องยักยอกทรัพย์ 3 ล้าน อ้างว่าได้รับอนุมัติวาจาจากเจ้าของบริษัท ต่อสู้อย่างไร')">ตัวอย่าง: ยักยอก</button>
      </div>
    </div>
  </div>

  <div class="chat-input-area">
    <div class="input-group">
      <textarea id="userInput" class="form-control" rows="2"
        placeholder="เล่าข้อเท็จจริงของคดี... เช่น ถูกฟ้องฐาน... หรือต้องการฟ้อง..." style="resize:none"></textarea>
      <button class="btn btn-send" id="sendBtn" onclick="sendMessage()">
        <i class="bi bi-send-fill"></i></button>
    </div>
    <div class="d-flex justify-content-between mt-1">
      <small class="text-muted">กด Enter ส่ง / Shift+Enter ขึ้นบรรทัดใหม่</small>
      <button class="btn btn-sm btn-outline-secondary" onclick="clearChat()"><i class="bi bi-trash me-1"></i>ล้าง</button>
    </div>
  </div>
</div>

<script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/js/bootstrap.bundle.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/marked/marked.min.js"></script>
<script>
let lastResult = null;

function setInput(text){ document.getElementById('userInput').value=text; document.getElementById('userInput').focus(); }

document.getElementById('userInput').addEventListener('keydown', function(e){
  if(e.key==='Enter' && !e.shiftKey){ e.preventDefault(); sendMessage(); }
});

function appendMsg(cls, html){
  const div=document.createElement('div');
  div.className=cls; div.innerHTML=html;
  document.getElementById('chatMessages').appendChild(div);
  div.scrollIntoView({behavior:'smooth'});
  return div;
}

async function sendMessage(){
  const input=document.getElementById('userInput');
  const q=input.value.trim(); if(!q) return;
  input.value='';
  document.getElementById('sendBtn').disabled=true;

  appendMsg('msg-user', escHtml(q));
  const thinking=appendMsg('msg-thinking','<i class="bi bi-hourglass-split me-1"></i>กำลังค้นหาและวิเคราะห์คดี...');

  try{
    const resp=await fetch('/api/agent',{
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({question:q})
    });
    const data=await resp.json();
    thinking.remove();

    let html=`<div>${marked.parse(data.answer||'ไม่ได้รับคำตอบ')}</div>`;

    if(data.cited_cases && data.cited_cases.length>0){
      html+=`<div class="ref-chips mt-2"><small class="text-muted me-1"><i class="bi bi-bookmark me-1"></i>ฎีกาที่อ้างอิง:</small>`;
      data.cited_cases.forEach(c=>{
        html+=`<a href="/case/${c.case_id.replace('/','%2F')}" target="_blank" class="chip-deka">
          ฎีกา ${c.case_id} ${c.result?'['+c.result+']':''}</a>`;
      });
      html+=`</div>`;
    }
    if(data.cited_laws && data.cited_laws.length>0){
      html+=`<div class="ref-chips">`;
      data.cited_laws.forEach(l=>{ html+=`<span class="chip-law"><i class="bi bi-book me-1"></i>${l.key}</span>`; });
      html+=`</div>`;
    }

    html+=`<div class="export-bar">
      <button class="btn btn-sm btn-outline-success" onclick="exportAnalysis('docx')"><i class="bi bi-file-earmark-word me-1"></i>Word</button>
      <button class="btn btn-sm btn-outline-danger" onclick="exportAnalysis('pdf')"><i class="bi bi-file-earmark-pdf me-1"></i>PDF</button>
    </div>`;

    lastResult=data;
    appendMsg('msg-agent', html);
  }catch(e){
    thinking.remove();
    appendMsg('msg-agent','<span class="text-danger"><i class="bi bi-exclamation-triangle me-1"></i>เกิดข้อผิดพลาด: '+escHtml(e.message)+'</span>');
  }
  document.getElementById('sendBtn').disabled=false;
  document.getElementById('userInput').focus();
}

async function exportAnalysis(fmt){
  if(!lastResult) return;
  const resp=await fetch('/export/analysis',{
    method:'POST',
    headers:{'Content-Type':'application/json'},
    body:JSON.stringify({result:lastResult, format:fmt})
  });
  if(resp.ok){
    const blob=await resp.blob();
    const url=URL.createObjectURL(blob);
    const a=document.createElement('a');
    a.href=url; a.download='lawyer_analysis.'+fmt; a.click();
  }
}

function clearChat(){
  document.getElementById('chatMessages').innerHTML='';
  lastResult=null;
}

function escHtml(t){ return t.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }

// ถ้ามี q parameter ในURL ให้ส่งอัตโนมัติ
const urlQ=new URLSearchParams(window.location.search).get('q');
if(urlQ){ document.getElementById('userInput').value=urlQ; sendMessage(); }
</script>
</body></html>"""


# ─── Flask Routes ─────────────────────────────────────────────────────────────

@app.route("/")
def home():
    return render_template_string(HOME_HTML,
        q="", search_type="all", category="", year_from="", year_to="", is_guilty="",
        categories=CATEGORIES, page="home")


@app.route("/search")
def search():
    q           = request.args.get("q", "").strip()
    search_type = request.args.get("search_type", "all")
    category    = request.args.get("category", "")
    year_from   = request.args.get("year_from", "")
    year_to     = request.args.get("year_to", "")
    is_guilty   = request.args.get("is_guilty", "")
    page        = int(request.args.get("page", 1))
    per_page    = 15

    if not q:
        return redirect(url_for("home"))

    filters = {}
    if year_from: filters["year_from"] = int(year_from)
    if year_to:   filters["year_to"]   = int(year_to)
    if is_guilty: filters["is_guilty"] = int(is_guilty)

    do_cases = search_type in ("all", "cases")
    do_laws  = search_type in ("all", "laws")

    cases, total_cases, laws, total_laws = [], 0, [], 0

    if do_cases:
        cf = {k: v for k, v in filters.items() if k in {"year_from","year_to","is_guilty"}}
        cases, total_cases = _engine.search_cases(q, limit=per_page + (page-1)*per_page, **cf)
        cases = cases[(page-1)*per_page : page*per_page]
        # category filter (post-filter since DB may not have category yet)
        if category:
            cases = [c for c in cases if category in (c.law_ids or "")]

    if do_laws:
        laws, total_laws = _engine.search_laws(q, limit=5,
            law_code=None, current_only=False)

    return render_template_string(RESULTS_HTML,
        q=q, search_type=search_type, category=category,
        year_from=year_from, year_to=year_to, is_guilty=is_guilty,
        cases=cases, total_cases=total_cases,
        laws=laws, total_laws=total_laws,
        page=page, per_page=per_page)


@app.route("/case/<case_ref>")
def case_detail(case_ref):
    # case_ref = "4998-2558" หรือ "4998%2F2558"
    case_id = case_ref.replace("-", "/", 1) if "/" not in case_ref else case_ref
    c = _engine.get_case(case_id)
    if not c:
        return f"<h3>ไม่พบฎีกาที่ {case_id}</h3><a href='/'>กลับหน้าหลัก</a>", 404

    CASE_HTML = """<!DOCTYPE html>
<html lang="th"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ฎีกาที่ {{ c.case_id }} — LAWYER AGENT</title>
<link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
<link href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.0/font/bootstrap-icons.css" rel="stylesheet">
<link href="https://fonts.googleapis.com/css2?family=Sarabun:wght@400;600;700&display=swap" rel="stylesheet">
<style>
body{background:#f8f6f2;font-family:'Sarabun',sans-serif}
.navbar{background:#1a3a5c!important}.navbar-brand{color:#c8a96e!important;font-weight:700}
.case-header{background:#1a3a5c;color:#fff;padding:1.5rem 0}
.content-box{background:#fff;border-radius:10px;padding:1.5rem;margin-bottom:1rem;border:1px solid #e2e8f0}
.verdict{background:#f0f7ff;border-left:4px solid #1a3a5c;padding:1rem;border-radius:0 8px 8px 0;line-height:1.9}
.decision{line-height:2;color:#333}
</style></head>
<body>
<nav class="navbar"><div class="container">
  <a class="navbar-brand" href="/"><i class="bi bi-balance-scale me-2"></i>LAWYER AGENT</a>
  <div class="ms-auto d-flex gap-2">
    <a href="/agent?q=วิเคราะห์คดีฎีกาที่+{{ c.case_id }}" class="btn btn-sm btn-warning">
      <i class="bi bi-robot me-1"></i>ให้ AI วิเคราะห์</a>
    <a href="/export/case/{{ c.case_id|replace('/','-') }}" class="btn btn-sm btn-outline-light">
      <i class="bi bi-download me-1"></i>Export</a>
  </div>
</div></nav>

<div class="case-header"><div class="container">
  <h2><i class="bi bi-bookmark-fill me-2"></i>คำพิพากษาศาลฎีกาที่ {{ c.case_id }}</h2>
  <div class="d-flex gap-3 mt-1">
    {% if c.year %}<span><i class="bi bi-calendar3 me-1"></i>พ.ศ. {{ c.year }}</span>{% endif %}
    {% if c.law_ids %}<span><i class="bi bi-book me-1"></i>{{ c.law_ids }}</span>{% endif %}
    {% if c.is_guilty == 1 %}<span class="badge bg-danger fs-6">ตัดสินว่าผิด</span>
    {% elif c.is_guilty == 0 %}<span class="badge bg-success fs-6">ยกฟ้อง</span>{% endif %}
  </div>
</div></div>

<div class="container mt-3">
  {% if c.verdict %}
  <div class="content-box">
    <h5><i class="bi bi-card-text me-2"></i>ย่อคำพิพากษา</h5>
    <div class="verdict">{{ c.verdict }}</div>
  </div>{% endif %}

  {% if c.decision %}
  <div class="content-box">
    <h5><i class="bi bi-file-text me-2"></i>เนื้อหาคำพิพากษา</h5>
    <div class="decision">{{ c.decision }}</div>
  </div>{% endif %}

  {% if c.fact %}
  <div class="content-box">
    <h5><i class="bi bi-info-circle me-2"></i>ข้อเท็จจริง</h5>
    <div style="line-height:2">{{ c.fact }}</div>
  </div>{% endif %}
</div>
<script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/js/bootstrap.bundle.min.js"></script>
</body></html>"""
    return render_template_string(CASE_HTML, c=c)


@app.route("/agent")
def agent_page():
    return render_template_string(AGENT_HTML)


@app.route("/stats")
def stats_page():
    s = _engine.get_stats()
    STATS_HTML = """<!DOCTYPE html>
<html lang="th"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>สถิติฐานข้อมูล — LAWYER AGENT</title>
<link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
<link href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.0/font/bootstrap-icons.css" rel="stylesheet">
<link href="https://fonts.googleapis.com/css2?family=Sarabun:wght@400;600;700&display=swap" rel="stylesheet">
<style>body{background:#f8f6f2;font-family:'Sarabun',sans-serif}
.navbar{background:#1a3a5c!important}.navbar-brand{color:#c8a96e!important;font-weight:700}
.stat-card{background:#fff;border-radius:12px;padding:1.5rem;text-align:center;border:1px solid #e2e8f0}
.num{font-size:2.5rem;font-weight:700;color:#1a3a5c}</style></head>
<body>
<nav class="navbar"><div class="container">
  <a class="navbar-brand" href="/"><i class="bi bi-balance-scale me-2"></i>LAWYER AGENT</a>
</div></nav>
<div class="container mt-4">
  <h4 class="mb-4"><i class="bi bi-bar-chart me-2"></i>สถิติฐานข้อมูล</h4>
  <div class="row g-3">
    <div class="col-6 col-md-3"><div class="stat-card"><div class="num">{{ s.cases }}</div><div>คำพิพากษาทั้งหมด</div></div></div>
    <div class="col-6 col-md-3"><div class="stat-card"><div class="num">{{ s.laws }}</div><div>มาตรากฎหมาย</div></div></div>
    <div class="col-6 col-md-3"><div class="stat-card"><div class="num text-danger">{{ s.guilty_cases }}</div><div>คดีที่ตัดสินว่าผิด</div></div></div>
    <div class="col-6 col-md-3"><div class="stat-card"><div class="num text-success">{{ s.acquitted_cases }}</div><div>คดีที่ยกฟ้อง</div></div></div>
  </div>
  <div class="mt-4 p-3 bg-white rounded border">
    <strong>รหัสกฎหมายในฐานข้อมูล:</strong> {{ s.law_codes|join(', ') }}<br>
    <strong>สร้างเมื่อ:</strong> {{ s.built_at }}<br>
    <strong>Tokenized:</strong> {{ 'ใช้ PyThaiNLP' if s.tokenized else 'ไม่ได้ tokenize' }}<br>
    <strong>Database:</strong> {{ s.db_path }}
  </div>
</div></body></html>"""
    return render_template_string(STATS_HTML, s=s)


# ─── API Endpoints ─────────────────────────────────────────────────────────────

@app.route("/api/agent", methods=["POST"])
def api_agent():
    data     = request.get_json()
    question = data.get("question", "").strip()
    if not question:
        return jsonify({"error": "question ต้องไม่ว่าง"}), 400
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return jsonify({"error": "ไม่พบ ANTHROPIC_API_KEY — ตั้งค่าก่อนรันแอป"}), 500
    try:
        result = run_agent(question, verbose=False)
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ─── Export ───────────────────────────────────────────────────────────────────

@app.route("/export/search")
def export_search():
    q   = request.args.get("q", "")
    fmt = request.args.get("format", "docx")
    cases, _ = _engine.search_cases(q, limit=20)
    laws,  _ = _engine.search_laws(q, limit=10)

    content = f"ผลการค้นหา: {q}\nสร้างเมื่อ: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n"
    content += f"พบ {len(cases)} คำพิพากษา\n{'='*60}\n\n"
    for c in cases:
        content += f"ฎีกาที่ {c.case_id} พ.ศ.{c.year} [{c.guilty_label}]\n"
        content += (c.verdict or c.decision or "")[:500] + "\n\n"
    if laws:
        content += f"\nตัวบทกฎหมาย\n{'='*60}\n\n"
        for l in laws:
            content += f"{l.law_name} มาตรา {l.section_number}\n{l.content[:400]}\n\n"

    return _send_export(content, f"search_{q[:20]}", fmt)


@app.route("/export/case/<case_ref>")
def export_case(case_ref):
    case_id = case_ref.replace("-", "/", 1)
    c = _engine.get_case(case_id)
    if not c:
        return "ไม่พบฎีกา", 404
    content = (f"คำพิพากษาศาลฎีกาที่ {c.case_id}\n"
               f"ปี พ.ศ. {c.year}\nกฎหมาย: {c.law_ids}\n\n"
               f"ย่อคำพิพากษา:\n{c.verdict or ''}\n\n"
               f"เนื้อหา:\n{c.decision or ''}\n\n"
               f"ข้อเท็จจริง:\n{c.fact or ''}")
    return _send_export(content, f"deka_{case_id.replace('/','_')}", "docx")


@app.route("/export/analysis", methods=["POST"])
def export_analysis():
    data   = request.get_json()
    result = data.get("result", {})
    fmt    = data.get("format", "docx")
    answer = result.get("answer", "")
    # strip markdown for plain text export
    clean  = re.sub(r'[#*`_~>\[\]()!]', '', answer)
    header = (f"รายงานการวิเคราะห์คดี\n"
              f"สร้างโดย LAWYER AGENT\nวันที่: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
              f"{'='*60}\n\n")
    refs = ""
    for c in result.get("cited_cases", []):
        refs += f"  - ฎีกาที่ {c['case_id']} [{c.get('result','')}]: {c.get('verdict','')[:100]}\n"
    for l in result.get("cited_laws", []):
        refs += f"  - {l['key']}\n"
    content = header + clean + ("\n\nอ้างอิง:\n" + refs if refs else "")
    return _send_export(content, "lawyer_analysis", fmt)


def _send_export(content: str, filename: str, fmt: str):
    """สร้างไฟล์ export และส่งกลับ"""
    if fmt == "pdf":
        try:
            from reportlab.lib.pagesizes import A4
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
            from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
            from reportlab.pdfbase import pdfmetrics
            from reportlab.pdfbase.ttfonts import TTFont
            buf = io.BytesIO()
            doc = SimpleDocTemplate(buf, pagesize=A4,
                leftMargin=72, rightMargin=72, topMargin=72, bottomMargin=72)
            styles = getSampleStyleSheet()
            story = []
            for line in content.split("\n"):
                if line.startswith("==="):
                    story.append(Spacer(1, 12))
                elif line.strip():
                    story.append(Paragraph(line.replace("&","&amp;").replace("<","&lt;").replace(">","&gt;"),
                                           styles["Normal"]))
                    story.append(Spacer(1, 4))
            doc.build(story)
            buf.seek(0)
            return send_file(buf, mimetype="application/pdf",
                             as_attachment=True, download_name=f"{filename}.pdf")
        except ImportError:
            # fallback ถ้าไม่มี reportlab
            buf = io.BytesIO(content.encode("utf-8"))
            return send_file(buf, mimetype="text/plain",
                             as_attachment=True, download_name=f"{filename}.txt")
    else:  # docx
        try:
            from docx import Document
            from docx.shared import Pt, RGBColor
            doc = Document()
            doc.core_properties.author = "LAWYER AGENT"
            for line in content.split("\n"):
                if not line.strip():
                    doc.add_paragraph()
                elif line.startswith("="):
                    doc.add_paragraph("─" * 40)
                else:
                    p = doc.add_paragraph(line)
                    if line.startswith("ฎีกาที่") or line.startswith("คำพิพากษา"):
                        p.runs[0].bold = True
            buf = io.BytesIO()
            doc.save(buf); buf.seek(0)
            return send_file(buf,
                mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                as_attachment=True, download_name=f"{filename}.docx")
        except ImportError:
            buf = io.BytesIO(content.encode("utf-8"))
            return send_file(buf, mimetype="text/plain",
                             as_attachment=True, download_name=f"{filename}.txt")


# ─── Main ─────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("=" * 55)
    print("  ⚖️  LAWYER AGENT Web App")
    print("=" * 55)
    s = _engine.get_stats()
    print(f"  ฐานข้อมูล: {s['cases']:,} คดี, {s['laws']} มาตรา")
    print(f"  Tokenized: {'ใช่ (PyThaiNLP)' if s['tokenized'] else 'ไม่ได้ tokenize'}")
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("\n  ⚠️  ไม่พบ ANTHROPIC_API_KEY — AI chat จะไม่ทำงาน")
        print("  ตั้งค่าด้วย: set ANTHROPIC_API_KEY=sk-ant-...")
    print("\n  เปิด browser ที่: http://localhost:5000")
    print("  กด Ctrl+C เพื่อหยุด")
    print("=" * 55)
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
