"""
Thai Law Search Engine — Database Builder
สร้างและ populate SQLite database พร้อม FTS5 + PyThaiNLP tokenization

วิธีรัน:
    python3 build_database.py              # ดาวน์โหลดกฎหมายหลักด้วย
    python3 build_database.py --no-download  # ใช้เฉพาะข้อมูล CSV ที่มีอยู่
"""

import sqlite3
import csv
import os
import re
import sys
import time
import shutil
import tempfile
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).parent
FINAL_DB  = BASE_DIR / "thai_law.db"
TEMP_DB   = Path(tempfile.gettempdir()) / "thai_law_build.db"

# ─── PyThaiNLP tokenizer ──────────────────────────────────────────────────────

try:
    from pythainlp.tokenize import word_tokenize as _wt
    _THAI_NLP = True
    def tokenize(text: str) -> str:
        """แปลงข้อความไทยให้มีช่องว่างระหว่างคำ เพื่อให้ FTS5 index ได้"""
        if not text:
            return ""
        tokens = _wt(text, engine='newmm', keep_whitespace=False)
        return ' '.join(t for t in tokens if t.strip())
    print("✅ PyThaiNLP tokenizer พร้อมใช้งาน")
except ImportError:
    _THAI_NLP = False
    def tokenize(text: str) -> str:
        return text
    print("⚠️  PyThaiNLP ไม่พบ — ใช้ raw text แทน")
    print("   ติดตั้ง: pip install pythainlp")


# ─── Schema ───────────────────────────────────────────────────────────────────

SCHEMA = """
-- คำพิพากษาศาลฎีกา
CREATE TABLE IF NOT EXISTS cases (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id     TEXT UNIQUE,
    year        INTEGER,
    law_ids     TEXT,
    fact        TEXT,         -- ข้อเท็จจริง (ต้นฉบับ)
    fact_tok    TEXT,         -- tokenized (ใช้สำหรับ FTS)
    decision    TEXT,         -- คำพิพากษา (ต้นฉบับ)
    decision_tok TEXT,
    is_guilty   INTEGER,
    verdict     TEXT,
    verdict_tok TEXT,
    is_justify  INTEGER,
    is_excuse   INTEGER,
    source      TEXT DEFAULT 'tscc'
);

CREATE VIRTUAL TABLE IF NOT EXISTS cases_fts USING fts5(
    case_id,
    fact_tok,
    decision_tok,
    verdict_tok,
    law_ids,
    content='cases',
    content_rowid='id',
    tokenize='unicode61'
);

CREATE TRIGGER IF NOT EXISTS cases_ai AFTER INSERT ON cases BEGIN
    INSERT INTO cases_fts(rowid, case_id, fact_tok, decision_tok, verdict_tok, law_ids)
    VALUES (new.id, new.case_id, new.fact_tok, new.decision_tok, new.verdict_tok, new.law_ids);
END;

-- บทกฎหมาย
CREATE TABLE IF NOT EXISTS laws (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    law_id          TEXT UNIQUE,
    law_code        TEXT,
    law_name        TEXT,
    section_number  TEXT,
    category        TEXT,
    effective_date  TEXT,
    end_date        TEXT,
    edit_reference  TEXT,
    content         TEXT,     -- เนื้อหา (ต้นฉบับ)
    content_tok     TEXT,     -- tokenized (ใช้สำหรับ FTS)
    source          TEXT DEFAULT 'krisdika',
    url             TEXT
);

CREATE VIRTUAL TABLE IF NOT EXISTS laws_fts USING fts5(
    law_id,
    law_name,
    section_number,
    content_tok,
    tokenize='unicode61'
);

CREATE TRIGGER IF NOT EXISTS laws_ai AFTER INSERT ON laws BEGIN
    INSERT INTO laws_fts(rowid, law_id, law_name, section_number, content_tok)
    VALUES (new.id, new.law_id, new.law_name, new.section_number, new.content_tok);
END;

CREATE TABLE IF NOT EXISTS db_meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""

LAW_CODE_MAP = {
    'CC':   'ประมวลกฎหมายอาญา',
    'CCA':  'ประมวลกฎหมายแพ่งและพาณิชย์',
    'CCP':  'ประมวลกฎหมายวิธีพิจารณาความแพ่ง',
    'CCCP': 'ประมวลกฎหมายวิธีพิจารณาความอาญา',
}


def _safe_int(val):
    try:
        return int(val)
    except (TypeError, ValueError):
        return None


# ─── DB setup ─────────────────────────────────────────────────────────────────

def create_db(path: Path) -> sqlite3.Connection:
    if path.exists():
        path.unlink()
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    conn.commit()
    print(f"✅ สร้าง database: {path}")
    return conn


# ─── Load CSV ─────────────────────────────────────────────────────────────────

def load_cases(conn: sqlite3.Connection, csv_path: Path) -> int:
    if not csv_path.exists():
        print(f"⚠️  ไม่พบ: {csv_path.name}")
        return 0

    rows = []
    with open(csv_path, encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            fact     = r.get('fact', '').strip()
            decision = r.get('decision', '').strip()
            verdict  = r.get('verdict', '').strip()
            rows.append((
                r.get('dekaid', '').strip(),
                _safe_int(r.get('year')),
                r.get('lawids', '').strip(),
                fact,
                tokenize(fact),
                decision,
                tokenize(decision),
                _safe_int(r.get('isguilty')),
                verdict,
                tokenize(verdict),
                _safe_int(r.get('isjustify')),
                _safe_int(r.get('isexcuse')),
                'tscc',
            ))

    conn.executemany("""
        INSERT OR IGNORE INTO cases
          (case_id, year, law_ids,
           fact, fact_tok,
           decision, decision_tok,
           is_guilty, verdict, verdict_tok,
           is_justify, is_excuse, source)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, rows)
    conn.commit()
    n = conn.execute("SELECT COUNT(*) FROM cases").fetchone()[0]
    print(f"✅ {csv_path.name}: {n} คดี {'(tokenized)' if _THAI_NLP else '(raw)'}")
    return n


def load_law_csv(conn: sqlite3.Connection, csv_path: Path) -> int:
    if not csv_path.exists():
        print(f"⚠️  ไม่พบ: {csv_path.name}")
        return 0

    rows = []
    with open(csv_path, encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            lc      = r.get('lawcode', '').strip()
            content = r.get('content', '').strip()
            rows.append((
                r.get('lawid', '').strip(),
                lc,
                LAW_CODE_MAP.get(lc, lc),
                str(r.get('lawsection', '')).strip(),
                r.get('category', '').strip(),
                r.get('effectivedate', '').strip(),
                r.get('enddate', '').strip(),
                r.get('editreference', '').strip(),
                content,
                tokenize(content),
                'krisdika', '',
            ))

    conn.executemany("""
        INSERT OR IGNORE INTO laws
          (law_id, law_code, law_name, section_number, category,
           effective_date, end_date, edit_reference,
           content, content_tok, source, url)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
    """, rows)
    conn.commit()
    n = conn.execute("SELECT COUNT(*) FROM laws").fetchone()[0]
    print(f"✅ {csv_path.name}: {n} มาตรา")
    return n


# ─── Download from krisdika.go.th ─────────────────────────────────────────────

CORE_LAWS = [
    {'sysid': 443287, 'law_code': 'CC',   'title': 'ประมวลกฎหมายอาญา'},
    {'sysid': 443288, 'law_code': 'CCA',  'title': 'ประมวลกฎหมายแพ่งและพาณิชย์'},
    {'sysid': 570066, 'law_code': 'CCCP', 'title': 'ประมวลกฎหมายวิธีพิจารณาความอาญา'},
    {'sysid': 443289, 'law_code': 'CCP',  'title': 'ประมวลกฎหมายวิธีพิจารณาความแพ่ง'},
]

SECTION_RE = re.compile(r'มาตรา\s*(\d+(?:\s*(?:ทวิ|ตรี|จัตวา|เบญจ))?)\s*')


def _fetch(sysid: int) -> str | None:
    url = f"https://www.krisdika.go.th/librarian/get?sysid={sysid}&ext=htm"
    req = urllib.request.Request(url, headers={
        'User-Agent': 'Mozilla/5.0 (compatible; ThaiLawResearchBot/1.0)'
    })
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read()
                return raw.decode('tis-620', errors='replace')
        except Exception as e:
            print(f"  ⚠️  attempt {attempt+1}/3: {e}")
            time.sleep(2)
    return None


def _strip_html(html: str) -> str:
    text = re.sub(r'<[^>]+>', ' ', html)
    for ent, rep in [('&nbsp;', ' '), ('&lt;', '<'), ('&gt;', '>'), ('&amp;', '&')]:
        text = text.replace(ent, rep)
    return re.sub(r'\s+', ' ', text).strip()


def _split_by_section(text: str, law_code: str, law_name: str) -> list[dict]:
    positions = [(m.start(), m.group(1).strip()) for m in SECTION_RE.finditer(text)]
    if not positions:
        return [{'law_id': f"{law_code}-FULL", 'law_code': law_code,
                 'law_name': law_name, 'section_number': 'ทั้งฉบับ',
                 'content': text[:50000]}]
    sections = []
    for i, (pos, sec_num) in enumerate(positions):
        end  = positions[i+1][0] if i+1 < len(positions) else len(text)
        chunk = text[pos:end].strip()
        if len(chunk) < 10:
            continue
        sections.append({
            'law_id':         f"{law_code}-{sec_num.replace(' ', '')}",
            'law_code':       law_code,
            'law_name':       law_name,
            'section_number': sec_num,
            'content':        chunk[:5000],
        })
    return sections


def download_law(conn: sqlite3.Connection, law: dict) -> int:
    print(f"\n  📥 {law['title']} (sysid={law['sysid']})")
    html = _fetch(law['sysid'])
    if not html:
        print("     ❌ ดาวน์โหลดไม่ได้")
        return 0

    text  = _strip_html(html)
    name  = LAW_CODE_MAP.get(law['law_code'], law['title'])
    sects = _split_by_section(text, law['law_code'], name)
    print(f"     📄 {len(text):,} chars → {len(sects)} มาตรา")

    url      = f"https://www.krisdika.go.th/librarian/get?sysid={law['sysid']}&ext=htm"
    inserted = 0
    for s in sects:
        try:
            conn.execute("""
                INSERT OR IGNORE INTO laws
                  (law_id, law_code, law_name, section_number, category,
                   effective_date, end_date, edit_reference,
                   content, content_tok, source, url)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
            """, (s['law_id'], s['law_code'], s['law_name'], s['section_number'],
                  '', '', '', '',
                  s['content'], tokenize(s['content']),
                  'krisdika', url))
            inserted += 1
        except Exception:
            pass
    conn.commit()
    print(f"     ✅ insert {inserted} มาตรา")
    time.sleep(2)
    return inserted


# ─── FTS rebuild ──────────────────────────────────────────────────────────────

def rebuild_fts(conn: sqlite3.Connection):
    print("\n  🔄 Rebuild FTS index...")
    conn.execute("INSERT INTO cases_fts(cases_fts) VALUES('rebuild')")
    conn.execute("INSERT INTO laws_fts(laws_fts) VALUES('rebuild')")
    conn.commit()
    print("  ✅ FTS index พร้อม")


# ─── Main ─────────────────────────────────────────────────────────────────────

def main():
    no_download = "--no-download" in sys.argv

    print("=" * 60)
    print("  Thai Law Search Engine — Database Builder")
    print("=" * 60)

    conn = create_db(TEMP_DB)

    print("\n[1] โหลดข้อมูล CSV")
    load_cases(conn, BASE_DIR / "defamation_cases_tscc.csv")
    load_law_csv(conn, BASE_DIR / "defamation_laws.csv")

    if not no_download:
        print("\n[2] ดาวน์โหลดกฎหมายหลักจาก krisdika.go.th")
        total = sum(download_law(conn, law) for law in CORE_LAWS)
        print(f"\n  รวม {total:,} มาตราจาก krisdika")
    else:
        print("\n[2] ข้ามการดาวน์โหลด (--no-download)")

    print("\n[3] Build FTS index")
    rebuild_fts(conn)

    # Metadata
    cases_n = conn.execute("SELECT COUNT(*) FROM cases").fetchone()[0]
    laws_n  = conn.execute("SELECT COUNT(*) FROM laws").fetchone()[0]
    conn.execute("INSERT OR REPLACE INTO db_meta VALUES ('built_at',    ?)", [time.strftime('%Y-%m-%d %H:%M:%S')])
    conn.execute("INSERT OR REPLACE INTO db_meta VALUES ('cases_count', ?)", [str(cases_n)])
    conn.execute("INSERT OR REPLACE INTO db_meta VALUES ('laws_count',  ?)", [str(laws_n)])
    conn.execute("INSERT OR REPLACE INTO db_meta VALUES ('tokenized',   ?)", ['1' if _THAI_NLP else '0'])
    conn.commit()
    conn.close()

    # Copy temp → workspace
    try:
        shutil.copy2(str(TEMP_DB), str(FINAL_DB))
        db_display = FINAL_DB
        TEMP_DB.unlink(missing_ok=True)
    except Exception as e:
        print(f"\n  ⚠️  copy ไม่ได้: {e}\n  Database อยู่ที่: {TEMP_DB}")
        db_display = TEMP_DB

    print("\n" + "=" * 60)
    print("  สรุป")
    print(f"  Database : {db_display}")
    print(f"  คำพิพากษา: {cases_n:,} คดี")
    print(f"  กฎหมาย   : {laws_n:,} มาตรา")
    print(f"  Tokenized: {'Yes (PyThaiNLP)' if _THAI_NLP else 'No'}")
    print("=" * 60)
    print("\n  พร้อมใช้งานกับ LAWYER AGENT!")


if __name__ == "__main__":
    main()
