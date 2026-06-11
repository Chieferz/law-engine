"""
Firebase Cloud Functions 2nd gen — LAWYER AGENT entry point
Deploy: firebase deploy --only functions,hosting
ไม่ต้อง gcloud CLI เลย
"""
import os
import sys
import shutil
import logging

# ── Cold start: copy thai_law.db ไปยัง /tmp ──────────────────────────────
# (Cloud Functions filesystem read-only ยกเว้น /tmp)
_here = os.path.dirname(os.path.abspath(__file__))
_db_src = os.path.join(_here, "thai_law.db")
_db_dst = "/tmp/thai_law.db"

if os.path.exists(_db_src) and not os.path.exists(_db_dst):
    try:
        shutil.copy2(_db_src, _db_dst)
        logging.info(f"Copied thai_law.db to {_db_dst} ({os.path.getsize(_db_dst):,} bytes)")
    except Exception as e:
        logging.warning(f"Could not copy DB: {e}")

# ── Add functions/ dir to Python path ────────────────────────────────────
sys.path.insert(0, _here)

# ── Import Flask app ───────────────────────────────────────────────────────
from app import app as flask_app  # noqa: E402

# ── Firebase Functions SDK ────────────────────────────────────────────────
from firebase_functions import https_fn, options  # noqa: E402


@https_fn.on_request(
    timeout_sec=300,
    memory=options.MemoryOption.GB_2,
    region="asia-southeast1",
    cors=options.CorsOptions(
        cors_origins="*",
        cors_methods=["get", "post", "options"],
    ),
)
def lawyeragent(req: https_fn.Request) -> https_fn.Response:
    """Route all HTTP traffic through Flask app."""
    with flask_app.request_context(req.environ):
        return flask_app.full_dispatch_request()
