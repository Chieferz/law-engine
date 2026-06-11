"""Thai Law Search Engine - สำหรับ LAWYER AGENT"""
import sqlite3, os, re
from typing import Optional
from dataclasses import dataclass, field

try:
    from pythainlp.tokenize import word_tokenize as _wt
    _THAI_NLP = True
    def _tokenize(text):
        if not text: return ""
        return " ".join(t for t in _wt(text, engine="newmm", keep_whitespace=False) if t.strip())
except ImportError:
    _THAI_NLP = False
    def _tokenize(text): return text

def _find_db():
    cands = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "thai_law.db"),
             os.path.expanduser("~/thai_law.db"), "/tmp/thai_law.db"]
    for p in cands:
        if os.path.exists(p): return p
    return cands[0]

DEFAULT_DB_PATH = _find_db()

@dataclass
class CaseResult:
    case_id: str; year: Optional[int]; law_ids: str
    fact: str; decision: str; is_guilty: Optional[int]; verdict: str
    score: float = 0.0; highlight: str = ""
    @property
    def guilty_label(self):
        if self.is_guilty == 1: return "ผิด"
        if self.is_guilty == 0: return "ยกฟ้อง"
        return "ไม่ระบุ"
    def to_dict(self):
        return {"case_id": self.case_id, "year": self.year, "law_ids": self.law_ids,
                "fact": self.fact, "decision": self.decision, "verdict": self.verdict,
                "is_guilty": self.is_guilty, "guilty_label": self.guilty_label,
                "score": self.score, "highlight": self.highlight}

@dataclass
class LawResult:
    law_id: str; law_code: str; law_name: str; section_number: str; content: str
    effective_date: str = ""; end_date: str = ""; url: str = ""
    score: float = 0.0; highlight: str = ""
    @property
    def is_current(self):
        ed = (self.end_date or "").strip()
        return not ed or ed == "0000-00-00"
    def to_dict(self):
        return {"law_id": self.law_id, "law_code": self.law_code, "law_name": self.law_name,
                "section_number": self.section_number, "content": self.content,
                "effective_date": self.effective_date, "end_date": self.end_date,
                "is_current": self.is_current, "url": self.url,
                "score": self.score, "highlight": self.highlight}

@dataclass
class SearchResult:
    query: str
    cases: list = field(default_factory=list)
    laws: list = field(default_factory=list)
    total_cases: int = 0; total_laws: int = 0; db_path: str = ""
    def to_dict(self):
        return {"query": self.query, "total_cases": self.total_cases, "total_laws": self.total_laws,
                "cases": [c.to_dict() for c in self.cases],
                "laws": [l.to_dict() for l in self.laws]}

class LawSearchEngine:
    """Thai Law Search Engine — SQLite FTS5 + PyThaiNLP tokenization"""

    def __init__(self, db_path=None):
        self.db_path = db_path or DEFAULT_DB_PATH
        self._conn = None
        self._tokenized_db = False
        if not os.path.exists(self.db_path):
            raise FileNotFoundError(f"ไม่พบ: {self.db_path}\nรัน: python3 build_database.py")

    def _connect(self):
        if self._conn is None:
            self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
            cols = [r[1] for r in self._conn.execute("PRAGMA table_info(cases)").fetchall()]
            self._tokenized_db = "fact_tok" in cols
        return self._conn

    def close(self):
        if self._conn: self._conn.close(); self._conn = None
    def __enter__(self): return self
    def __exit__(self, *_): self.close()

    def _fts_query(self, query):
        text = _tokenize(query) if (self._tokenized_db and _THAI_NLP) else query
        cleaned = re.sub(r'["*()+^-]', " ", text).strip()
        tokens = [t for t in cleaned.split() if t]
        if not tokens: return '""'
        if len(tokens) == 1: return '"' + tokens[0] + '"'
        phrase = '"' + " ".join(tokens) + '"'
        terms  = " OR ".join('"' + t + '"' for t in tokens)
        return phrase + " OR " + terms

    def _build_filter(self, fc, fp, prefix=""):
        if not fc: return ""
        clauses = [(prefix + x if prefix else x) for x in fc]
        return " AND " + " AND ".join(clauses)

    def search_cases(self, query, limit=10, year_from=None, year_to=None,
                     is_guilty=None, law_code=None):
        conn = self._connect()
        fts_q = self._fts_query(query)
        fc, fp = [], []
        if year_from  is not None: fc.append("year >= ?");    fp.append(year_from)
        if year_to    is not None: fc.append("year <= ?");    fp.append(year_to)
        if is_guilty  is not None: fc.append("is_guilty = ?"); fp.append(is_guilty)
        if law_code:               fc.append("law_ids LIKE ?"); fp.append("%" + law_code + "%")
        f = self._build_filter(fc, fp, "c.")
        try:
            rows  = conn.execute(
                "SELECT c.case_id,c.year,c.law_ids,c.fact,c.decision,c.is_guilty,c.verdict,"
                "rank AS score,snippet(cases_fts,1,'[',']','...',25) AS highlight "
                "FROM cases_fts JOIN cases c ON cases_fts.rowid=c.id "
                "WHERE cases_fts MATCH ?" + f + " ORDER BY score LIMIT ?",
                [fts_q] + fp + [limit]).fetchall()
            total = conn.execute(
                "SELECT COUNT(*) FROM cases_fts JOIN cases c ON cases_fts.rowid=c.id "
                "WHERE cases_fts MATCH ?" + f, [fts_q] + fp).fetchone()[0]
        except Exception:
            rows, total = [], 0
        if total == 0:
            lk = "%" + query + "%"
            lw = "(fact LIKE ? OR decision LIKE ? OR verdict LIKE ?)"
            lp = [lk, lk, lk]
            for c2, p2 in zip(fc, fp): lw += " AND " + c2; lp.append(p2)
            rows  = conn.execute(
                "SELECT case_id,year,law_ids,fact,decision,is_guilty,verdict,"
                "0.0 AS score,'' AS highlight FROM cases WHERE " + lw + " LIMIT ?",
                lp + [limit]).fetchall()
            total = conn.execute("SELECT COUNT(*) FROM cases WHERE " + lw, lp).fetchone()[0]
        return [CaseResult(case_id=r["case_id"], year=r["year"], law_ids=r["law_ids"] or "",
                           fact=r["fact"] or "", decision=r["decision"] or "",
                           is_guilty=r["is_guilty"], verdict=r["verdict"] or "",
                           score=float(r["score"] or 0), highlight=r["highlight"] or "")
                for r in rows], total

    def search_laws(self, query, limit=10, law_code=None, section=None, current_only=False):
        conn = self._connect()
        fts_q = self._fts_query(query)
        fc, fp = [], []
        if law_code:     fc.append("law_code = ?");       fp.append(law_code)
        if section:      fc.append("section_number = ?"); fp.append(section)
        if current_only: fc.append("(end_date IS NULL OR end_date='' OR end_date='0000-00-00')")
        ff = self._build_filter(fc, fp, "l.")
        fl = self._build_filter(fc, fp, "")
        try:
            rows  = conn.execute(
                "SELECT l.law_id,l.law_code,l.law_name,l.section_number,l.content,"
                "l.effective_date,l.end_date,l.url,rank AS score,"
                "snippet(laws_fts,3,'[',']','...',25) AS highlight "
                "FROM laws_fts JOIN laws l ON laws_fts.rowid=l.id "
                "WHERE laws_fts MATCH ?" + ff + " ORDER BY score LIMIT ?",
                [fts_q] + fp + [limit]).fetchall()
            total = conn.execute(
                "SELECT COUNT(*) FROM laws_fts JOIN laws l ON laws_fts.rowid=l.id "
                "WHERE laws_fts MATCH ?" + ff, [fts_q] + fp).fetchone()[0]
        except Exception:
            rows, total = [], 0
        if total == 0:
            lk = "%" + query + "%"
            lw = "content LIKE ?" + fl
            lp = [lk] + fp
            rows  = conn.execute(
                "SELECT law_id,law_code,law_name,section_number,content,"
                "effective_date,end_date,url,0.0 AS score,'' AS highlight "
                "FROM laws WHERE " + lw + " LIMIT ?", lp + [limit]).fetchall()
            total = conn.execute("SELECT COUNT(*) FROM laws WHERE " + lw, lp).fetchone()[0]
        return [LawResult(law_id=r["law_id"], law_code=r["law_code"] or "",
                          law_name=r["law_name"] or "", section_number=r["section_number"] or "",
                          content=r["content"] or "", effective_date=r["effective_date"] or "",
                          end_date=r["end_date"] or "", url=r["url"] or "",
                          score=float(r["score"] or 0), highlight=r["highlight"] or "")
                for r in rows], total

    def search(self, query, limit=5, search_cases=True, search_laws=True, **filters):
        result = SearchResult(query=query, db_path=self.db_path)
        cf = {k: v for k, v in filters.items() if k in {"year_from", "year_to", "is_guilty", "law_code"}}
        lf = {k: v for k, v in filters.items() if k in {"law_code", "section", "current_only"}}
        if search_cases: result.cases, result.total_cases = self.search_cases(query, limit=limit, **cf)
        if search_laws:  result.laws,  result.total_laws  = self.search_laws(query, limit=limit, **lf)
        return result

    def get_case(self, case_id):
        r = self._connect().execute("SELECT * FROM cases WHERE case_id=?", (case_id,)).fetchone()
        if not r: return None
        return CaseResult(case_id=r["case_id"], year=r["year"], law_ids=r["law_ids"] or "",
                          fact=r["fact"] or "", decision=r["decision"] or "",
                          is_guilty=r["is_guilty"], verdict=r["verdict"] or "")

    def get_law_section(self, law_code, section):
        rows = self._connect().execute(
            "SELECT * FROM laws WHERE law_code=? AND section_number=? ORDER BY effective_date",
            (law_code, section)).fetchall()
        return [LawResult(law_id=r["law_id"], law_code=r["law_code"] or "",
                          law_name=r["law_name"] or "", section_number=r["section_number"] or "",
                          content=r["content"] or "", effective_date=r["effective_date"] or "",
                          end_date=r["end_date"] or "", url=r["url"] or "")
                for r in rows]

    def get_stats(self):
        conn = self._connect()
        meta = dict(conn.execute("SELECT key,value FROM db_meta").fetchall())
        return {
            "cases":           conn.execute("SELECT COUNT(*) FROM cases").fetchone()[0],
            "laws":            conn.execute("SELECT COUNT(*) FROM laws").fetchone()[0],
            "guilty_cases":    conn.execute("SELECT COUNT(*) FROM cases WHERE is_guilty=1").fetchone()[0],
            "acquitted_cases": conn.execute("SELECT COUNT(*) FROM cases WHERE is_guilty=0").fetchone()[0],
            "law_codes":       [r[0] for r in conn.execute("SELECT DISTINCT law_code FROM laws ORDER BY law_code").fetchall()],
            "built_at":        meta.get("built_at", "unknown"),
            "tokenized":       meta.get("tokenized", "0") == "1",
            "db_path":         self.db_path,
        }


if __name__ == "__main__":
    e = LawSearchEngine()
    s = e.get_stats()
    print(f"cases:{s['cases']} laws:{s['laws']} tokenized:{s['tokenized']}")
    for q in ["หมิ่นประมาท", "ใส่ความ", "ดูหมิ่น"]:
        r = e.search(q, limit=2)
        print(f"  '{q}': cases={r.total_cases}, laws={r.total_laws}")
    e.close()
    print("OK")
