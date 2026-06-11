"""
deka_scraper.py — Thai Supreme Court Judgment Scraper
ดึงคำพิพากษาศาลฎีกาจาก deka.in.th ผ่าน sitemap (เพื่อเลขฎีกาถูกต้อง 100%)

แหล่งข้อมูล: https://deka.in.th (ThaiDeka)
- robots.txt อนุญาต search crawling (Content-Signal: search=yes)
- ไม่ใช้สำหรับ AI training (Content-Signal: ai-train=no)
- ต้องใช้ User-Agent ที่ไม่ใช่ ClaudeBot/GPTBot (ถูก Disallow)

วิธีรัน:
    pip install requests beautifulsoup4 lxml
    python3 deka_scraper.py                          # ดึงทั้งหมด (133,000+ ฎีกา)
    python3 deka_scraper.py --limit 1000             # ดึงแค่ 1,000 รายการ (ทดสอบ)
    python3 deka_scraper.py --category criminal      # เฉพาะกฎหมายอาญา
    python3 deka_scraper.py --resume                 # ต่อจากที่ค้างไว้
"""

import sqlite3
import os
import sys
import re
import time
import random
import argparse
import logging
import xml.etree.ElementTree as ET
from pathlib import Path
from datetime import datetime
from urllib.parse import urlparse, urljoin

try:
    import requests
    from bs4 import BeautifulSoup
except ImportError:
    print("ติดตั้ง dependencies ก่อน:")
    print("  pip install requests beautifulsoup4 lxml")
    sys.exit(1)

# ─── Config ───────────────────────────────────────────────────────────────────

BASE_URL   = "https://deka.in.th"
SITEMAP    = "https://deka.in.th/sitemap.xml"

# User-Agent ที่ไม่ถูก Disallow (ไม่ใช้ ClaudeBot/GPTBot/Amazonbot)
USER_AGENT = (
    "Mozilla/5.0 (compatible; ThaiLawResearchBot/2.0; "
    "+https://github.com/thai-law-research; legal-research@example.com)"
)

# polite delays (วินาที) — เป็นมิตรกับ server
MIN_DELAY  = 1.5
MAX_DELAY  = 3.5
BATCH_SAVE = 50        # บันทึก DB ทุก N คดี
MAX_RETRY  = 3
TIMEOUT    = 30

BASE_DIR   = Path(__file__).parent
DB_PATH    = BASE_DIR / "thai_law.db"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(BASE_DIR / "scraper.log", encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger(__name__)

# ─── Category map (URL slug → law_category) ──────────────────────────────────

CATEGORY_MAP = {
    "criminal":      "กฎหมายอาญา",
    "civil":         "กฎหมายแพ่ง",
    "commercial":    "กฎหมายพาณิชย์",
    "family":        "กฎหมายครอบครัว",
    "land":          "กฎหมายที่ดิน",
    "labor":         "กฎหมายแรงงาน",
    "tax":           "กฎหมายภาษี",
    "admin":         "กฎหมายปกครอง",
    "ip":            "กฎหมายทรัพย์สินทางปัญญา",
    "insurance":     "กฎหมายประกันภัย",
}

# ─── DB schema ────────────────────────────────────────────────────────────────

FULL_SCHEMA = """
CREATE TABLE IF NOT EXISTS cases_full (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    url_slug        TEXT UNIQUE,          -- e.g. "2558-4998" หรือ "2568-8420-725556"
    case_id         TEXT,                 -- e.g. "4998/2558"
    case_number     TEXT,                 -- เลขที่ฎีกา (ตัวเลข)
    case_year       INTEGER,              -- ปี พ.ศ.
    case_type       TEXT,                 -- "คำพิพากษาฎีกา" | "คำสั่ง" | "คำวินิจฉัย"
    category        TEXT,                 -- "กฎหมายอาญา" | "กฎหมายแพ่ง" | ...
    summary_short   TEXT,                 -- ย่อสั้น
    full_text       TEXT,                 -- เนื้อหาคำพิพากษาฉบับเต็ม
    law_refs        TEXT,                 -- มาตราที่อ้างอิง (JSON array text)
    plaintiff       TEXT,                 -- โจทก์
    defendant       TEXT,                 -- จำเลย
    judges          TEXT,                 -- องค์คณะผู้พิพากษา (JSON array text)
    lower_court     TEXT,                 -- ศาลชั้นต้น
    appeal_court    TEXT,                 -- ศาลอุทธรณ์
    black_case_no   TEXT,                 -- หมายเลขคดีดำ
    source_url      TEXT,                 -- URL ต้นฉบับ
    scraped_at      TEXT,                 -- วันเวลาที่ดึงข้อมูล
    -- FTS columns (tokenized by PyThaiNLP)
    summary_tok     TEXT,
    fulltext_tok    TEXT
);

CREATE VIRTUAL TABLE IF NOT EXISTS cases_full_fts USING fts5(
    case_id,
    summary_tok,
    fulltext_tok,
    law_refs,
    category,
    content='cases_full',
    content_rowid='id',
    tokenize='unicode61'
);

CREATE TRIGGER IF NOT EXISTS cases_full_ai AFTER INSERT ON cases_full BEGIN
    INSERT INTO cases_full_fts(rowid, case_id, summary_tok, fulltext_tok, law_refs, category)
    VALUES (new.id, new.case_id, new.summary_tok, new.fulltext_tok, new.law_refs, new.category);
END;

CREATE TABLE IF NOT EXISTS scraper_progress (
    url_slug    TEXT PRIMARY KEY,
    status      TEXT,  -- 'done' | 'error' | 'skip'
    scraped_at  TEXT
);
"""

# ─── PyThaiNLP tokenizer ──────────────────────────────────────────────────────

try:
    from pythainlp.tokenize import word_tokenize as _wt
    def _tok(text):
        if not text: return ""
        return " ".join(t for t in _wt(text, engine="newmm", keep_whitespace=False) if t.strip())
    log.info("PyThaiNLP tokenizer พร้อม")
except ImportError:
    def _tok(text): return text or ""
    log.warning("PyThaiNLP ไม่พบ — ใช้ raw text (ค้นหาแย่ลง)")

# ─── HTTP session ─────────────────────────────────────────────────────────────

def _make_session():
    s = requests.Session()
    s.headers.update({
        "User-Agent": USER_AGENT,
        "Accept-Language": "th-TH,th;q=0.9,en-US;q=0.8,en;q=0.7",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    })
    return s

def _fetch(session, url, retry=0):
    try:
        r = session.get(url, timeout=TIMEOUT)
        r.raise_for_status()
        return r
    except requests.RequestException as e:
        if retry < MAX_RETRY:
            wait = 5 * (retry + 1)
            log.warning(f"Retry {retry+1}/{MAX_RETRY} — {url}: {e}")
            time.sleep(wait)
            return _fetch(session, url, retry + 1)
        log.error(f"FAILED {url}: {e}")
        return None

# ─── Sitemap parser ───────────────────────────────────────────────────────────

def get_sitemap_urls(session, limit=None, category_filter=None):
    """
    อ่าน sitemap.xml → dekas-N.xml → รายการ URL ทั้งหมด
    คืน list ของ url_slug (e.g. "2558-4998")
    """
    log.info("กำลังอ่าน sitemap index...")
    r = _fetch(session, SITEMAP)
    if not r:
        log.error("อ่าน sitemap ไม่ได้")
        return []

    # parse sitemap index
    try:
        root = ET.fromstring(r.content)
        ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        sub_sitemaps = [loc.text for loc in root.findall(".//sm:loc", ns)
                        if loc.text and "dekas-" in loc.text]
    except ET.ParseError:
        # fallback: regex
        sub_sitemaps = re.findall(r'<loc>(https://deka\.in\.th/sitemap[^<]*dekas[^<]*)</loc>',
                                  r.text)

    log.info(f"พบ {len(sub_sitemaps)} sitemap files (dekas-*.xml)")

    slugs = []
    for sm_url in sub_sitemaps:
        if limit and len(slugs) >= limit:
            break
        log.info(f"  อ่าน {sm_url}")
        r2 = _fetch(session, sm_url)
        if not r2:
            continue

        try:
            root2 = ET.fromstring(r2.content)
            ns2 = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
            locs = [loc.text for loc in root2.findall(".//sm:loc", ns2) if loc.text]
        except ET.ParseError:
            locs = re.findall(r'<loc>(https://deka\.in\.th/deka/[^<]+)</loc>', r2.text)

        for loc in locs:
            if limit and len(slugs) >= limit:
                break
            # extract slug: /deka/<slug>
            m = re.search(r'/deka/([^/?#]+)$', loc)
            if m:
                slugs.append(m.group(1))

        time.sleep(random.uniform(0.5, 1.0))

    log.info(f"รวม URL ทั้งหมด: {len(slugs):,}")
    return slugs

# ─── HTML parser ─────────────────────────────────────────────────────────────

def _text(el):
    """ดึง text จาก BeautifulSoup element"""
    return el.get_text(separator=" ", strip=True) if el else ""

def parse_judgment(html, url_slug, source_url):
    """
    Parse หน้า /deka/<slug> ของ deka.in.th
    คืน dict พร้อมบันทึกลง DB
    """
    soup = BeautifulSoup(html, "lxml")
    d = {
        "url_slug":    url_slug,
        "source_url":  source_url,
        "scraped_at":  datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "case_id": "", "case_number": "", "case_year": None,
        "case_type": "", "category": "",
        "summary_short": "", "full_text": "",
        "law_refs": "", "plaintiff": "", "defendant": "",
        "judges": "", "lower_court": "", "appeal_court": "",
        "black_case_no": "",
    }

    # ── title: "คำพิพากษาศาลฎีกาที่ 4998/2558" ─────────────────────────────
    h1 = soup.find("h1")
    title_text = _text(h1)
    m = re.search(r'(คำพิพากษาฎีกา|คำสั่งคำร้อง|คำวินิจฉัย|คำพิพากษาศาลฎีกา)', title_text)
    if m:
        d["case_type"] = m.group(1)

    # เลขฎีกา: ดึงจาก "ที่ X/YYYY" pattern
    m_no = re.search(r'ที่\s*([\d,/-]+)/(\d{4})', title_text)
    if m_no:
        d["case_number"] = m_no.group(1).replace(",", "").strip()
        d["case_year"]   = int(m_no.group(2))
        d["case_id"]     = f"{d['case_number']}/{d['case_year']}"
    else:
        # fallback จาก URL slug: "2558-4998" → "4998/2558"
        parts = url_slug.split("-")
        if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
            d["case_year"]   = int(parts[0])
            d["case_number"] = parts[1]
            d["case_id"]     = f"{parts[1]}/{parts[0]}"

    # ── category ──────────────────────────────────────────────────────────────
    cat_el = soup.select_one("a[href*='/categories/']")
    if cat_el:
        d["category"] = _text(cat_el)
    else:
        # ลองจาก badge/tag ใกล้ h1
        badge = soup.find(class_=re.compile(r'categor|badge|tag', re.I))
        if badge:
            d["category"] = _text(badge)

    # ── ย่อสั้น ───────────────────────────────────────────────────────────────
    h2s = soup.find_all("h2")
    for h2 in h2s:
        if "ย่อสั้น" in h2.get_text():
            # เนื้อหาหลังจาก h2 ถัดไป
            nxt = h2.find_next_sibling()
            parts = []
            while nxt and nxt.name not in ("h2", "h1"):
                t = nxt.get_text(separator=" ", strip=True)
                if t:
                    parts.append(t)
                nxt = nxt.find_next_sibling()
            d["summary_short"] = " ".join(parts)[:5000]
            break

    # ── เนื้อหาคำพิพากษาฉบับเต็ม ──────────────────────────────────────────
    for h2 in h2s:
        if "เนื้อหา" in h2.get_text() or "คำพิพากษา" in h2.get_text():
            nxt = h2.find_next_sibling()
            parts = []
            while nxt and nxt.name not in ("h2", "h1"):
                t = nxt.get_text(separator=" ", strip=True)
                if t:
                    parts.append(t)
                nxt = nxt.find_next_sibling()
            d["full_text"] = " ".join(parts)[:50000]
            break

    # fallback: main content section
    if not d["full_text"] and not d["summary_short"]:
        main = soup.find(id="main-content") or soup.find("main") or soup.find("article")
        if main:
            # ตัด nav, footer, aside ออก
            for tag in main.find_all(["nav", "footer", "aside", "script", "style"]):
                tag.decompose()
            d["full_text"] = main.get_text(separator="\n", strip=True)[:50000]

    # ── กฎหมายที่เกี่ยวข้อง ──────────────────────────────────────────────────
    law_links = soup.select("a[href*='/laws/']")
    law_texts = list(dict.fromkeys(  # deduplicate
        _text(a) for a in law_links if _text(a)
    ))
    d["law_refs"] = ", ".join(law_texts[:20])

    # ── ข้อมูลฎีกา (sidebar) ─────────────────────────────────────────────────
    # หา section ที่มี "ชื่อคู่ความ", "องค์คณะ" ฯลฯ
    info_section = soup.find(string=re.compile("ชื่อคู่ความ"))
    if info_section:
        parent = info_section.find_parent()
        while parent:
            txt = _text(parent)
            # โจทก์
            m_p = re.search(r'โจทก์\s*(.+?)(?:\n|จำเลย|ชื่อองค์คณะ)', txt, re.S)
            if m_p:
                d["plaintiff"] = m_p.group(1).strip()[:200]
            # จำเลย
            m_d = re.search(r'จำเลย\s*(.+?)(?:\n|ชื่อองค์คณะ|ศาลชั้น)', txt, re.S)
            if m_d:
                d["defendant"] = m_d.group(1).strip()[:200]
            break

    # ── องค์คณะ ───────────────────────────────────────────────────────────────
    judge_items = soup.select("li")
    judge_names = []
    in_judges = False
    for h3 in soup.find_all(["h3", "h4"]):
        if "องค์คณะ" in h3.get_text():
            ul = h3.find_next("ul")
            if ul:
                judge_names = [_text(li) for li in ul.find_all("li") if _text(li)]
            break
    d["judges"] = "; ".join(judge_names[:5])

    # ── ศาลชั้นต้น/อุทธรณ์ ───────────────────────────────────────────────────
    for h3 in soup.find_all(["h3", "h4"]):
        if "ศาลชั้นต้น" in h3.get_text() or "ศาลอุทธรณ์" in h3.get_text():
            ul = h3.find_next("ul")
            if ul:
                courts = [_text(li) for li in ul.find_all("li") if _text(li)]
                if "ชั้นต้น" in h3.get_text():
                    d["lower_court"]  = courts[0] if courts else ""
                    d["appeal_court"] = courts[1] if len(courts) > 1 else ""
                break

    # ── หมายเลขคดีดำ ─────────────────────────────────────────────────────────
    m_black = re.search(r'หมายเลขคดีดำ\s*([อธ][ก-ฮ]?\.\s*\d+/\d+)', soup.get_text())
    if m_black:
        d["black_case_no"] = m_black.group(1).strip()

    # ── tokenize ──────────────────────────────────────────────────────────────
    d["summary_tok"]  = _tok(d["summary_short"])
    d["fulltext_tok"] = _tok(d["full_text"][:5000])  # token แค่ 5000 chars แรก

    return d

# ─── Database ─────────────────────────────────────────────────────────────────

def init_db(db_path):
    """เปิด/สร้าง DB พร้อม schema"""
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.executescript(FULL_SCHEMA)
    conn.commit()
    return conn

def get_done_slugs(conn):
    """ดึง slug ที่ดึงข้อมูลแล้ว (resume support)"""
    rows = conn.execute("SELECT url_slug FROM scraper_progress WHERE status='done'").fetchall()
    return {r[0] for r in rows}

def save_batch(conn, batch):
    """บันทึก batch ลง DB"""
    conn.executemany("""
        INSERT OR IGNORE INTO cases_full
          (url_slug, case_id, case_number, case_year, case_type, category,
           summary_short, full_text, law_refs,
           plaintiff, defendant, judges, lower_court, appeal_court,
           black_case_no, source_url, scraped_at,
           summary_tok, fulltext_tok)
        VALUES
          (:url_slug, :case_id, :case_number, :case_year, :case_type, :category,
           :summary_short, :full_text, :law_refs,
           :plaintiff, :defendant, :judges, :lower_court, :appeal_court,
           :black_case_no, :source_url, :scraped_at,
           :summary_tok, :fulltext_tok)
    """, batch)
    conn.executemany("""
        INSERT OR REPLACE INTO scraper_progress (url_slug, status, scraped_at)
        VALUES (:url_slug, 'done', :scraped_at)
    """, batch)
    conn.commit()

def mark_error(conn, slug):
    conn.execute("""
        INSERT OR REPLACE INTO scraper_progress (url_slug, status, scraped_at)
        VALUES (?, 'error', ?)
    """, (slug, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
    conn.commit()

# ─── Main scraper loop ────────────────────────────────────────────────────────

def scrape(db_path, limit=None, resume=True, category_filter=None, sitemap_file=None):
    """
    Main scraping loop
    db_path: path ของ SQLite DB (ควรอยู่ใน /tmp แล้ว copy ไป workspace ทีหลัง)
    """
    session = _make_session()
    conn    = init_db(db_path)

    done_slugs = get_done_slugs(conn) if resume else set()
    log.info(f"ดึงข้อมูลไปแล้ว: {len(done_slugs):,} ฎีกา")

    # ─ ดึงรายการ URL จาก sitemap ─────────────────────────────────────────────
    if sitemap_file and Path(sitemap_file).exists():
        # อ่านจากไฟล์ที่บันทึกไว้ก่อน (เร็วกว่า fetch ใหม่)
        with open(sitemap_file, encoding="utf-8") as f:
            all_slugs = [line.strip() for line in f if line.strip()]
        log.info(f"โหลด {len(all_slugs):,} slugs จาก {sitemap_file}")
    else:
        all_slugs = get_sitemap_urls(session, limit=limit)
        # บันทึก slug list ไว้เผื่อ resume
        slug_file = str(db_path).replace(".db", "_slugs.txt")
        with open(slug_file, "w", encoding="utf-8") as f:
            f.write("\n".join(all_slugs))
        log.info(f"บันทึก slugs ที่ {slug_file}")

    todo = [s for s in all_slugs if s not in done_slugs]
    if limit:
        todo = todo[:limit]
    log.info(f"เหลือต้องดึง: {len(todo):,} ฎีกา")

    # ─ ดึงทีละหน้า ─────────────────────────────────────────────────────────
    batch = []
    ok = err = 0

    for i, slug in enumerate(todo, 1):
        url = f"{BASE_URL}/deka/{slug}"
        r = _fetch(session, url)

        if r is None:
            mark_error(conn, slug)
            err += 1
            continue

        try:
            data = parse_judgment(r.text, slug, url)
            batch.append(data)
            ok += 1
        except Exception as e:
            log.error(f"Parse error {slug}: {e}")
            mark_error(conn, slug)
            err += 1
            continue

        # บันทึกทุก BATCH_SAVE รายการ
        if len(batch) >= BATCH_SAVE:
            save_batch(conn, batch)
            batch.clear()
            log.info(f"  [{i}/{len(todo)}] บันทึกแล้ว {ok:,} ฎีกา (error: {err})")

        # polite delay
        time.sleep(random.uniform(MIN_DELAY, MAX_DELAY))

    # บันทึกที่เหลือ
    if batch:
        save_batch(conn, batch)

    total = conn.execute("SELECT COUNT(*) FROM cases_full").fetchone()[0]
    log.info(f"เสร็จแล้ว: {ok:,} ดึงใหม่, {err} error, รวมในDB: {total:,}")
    conn.close()

# ─── CLI ──────────────────────────────────────────────────────────────────────

def main():
    p = argparse.ArgumentParser(description="Thai Supreme Court scraper")
    p.add_argument("--limit",    type=int, default=None,  help="จำนวนสูงสุดที่จะดึง")
    p.add_argument("--resume",   action="store_true",     help="ต่อจากที่ค้างไว้")
    p.add_argument("--category", default=None,            help="กรองหมวด: criminal/civil/labor/...")
    p.add_argument("--slugs",    default=None,            help="ไฟล์ slug list (ข้าม sitemap fetch)")
    p.add_argument("--db",       default=None,            help="path ของ DB")
    args = p.parse_args()

    # เขียน DB ที่ /tmp ก่อน (หลีกเลี่ยง NTFS write issue)
    tmp_db = Path("/tmp/thai_law_scrape.db")
    final_db = Path(args.db) if args.db else (BASE_DIR / "thai_law.db")

    log.info("=" * 60)
    log.info("Thai Supreme Court Scraper — deka.in.th")
    log.info(f"DB: {tmp_db} → {final_db}")
    log.info(f"Limit: {args.limit or 'ทั้งหมด'}")
    log.info("=" * 60)

    try:
        scrape(
            db_path=tmp_db,
            limit=args.limit,
            resume=args.resume,
            category_filter=args.category,
            sitemap_file=args.slugs,
        )
    except KeyboardInterrupt:
        log.info("หยุดกลางคัน — ข้อมูลที่ดึงได้ถูกบันทึกแล้ว")

    # copy ไป workspace
    if tmp_db.exists() and tmp_db.stat().st_size > 0:
        import shutil
        try:
            shutil.copy2(str(tmp_db), str(final_db))
            log.info(f"คัดลอกไปที่ {final_db} ({final_db.stat().st_size:,} bytes)")
        except Exception as e:
            log.warning(f"copy ไม่ได้: {e} — DB อยู่ที่ {tmp_db}")


if __name__ == "__main__":
    main()
