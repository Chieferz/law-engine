"""
worker.py — Cloudflare Workers (Python beta)
API backend สำหรับ LAWYER AGENT บน Cloudflare
"""
import json
import re

async def on_fetch(request, env):
    url = request.url
    method = request.method

    # CORS headers
    headers = {
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type",
        "Content-Type": "application/json; charset=utf-8",
    }

    if method == "OPTIONS":
        return Response("", status=204, headers=headers)

    path = url.split("?")[0].rstrip("/").split(".workers.dev")[-1] or "/"

    # ── GET /api/search ────────────────────────────────────────────────
    if path == "/api/search" and method == "GET":
        params = dict(p.split("=") for p in url.split("?")[-1].split("&") if "=" in p)
        q          = params.get("q", "").replace("+", " ")
        year_from  = params.get("year_from")
        year_to    = params.get("year_to")
        is_guilty  = params.get("is_guilty")
        limit      = min(int(params.get("limit", 15)), 50)

        where = "WHERE (fact_tok LIKE ? OR decision_tok LIKE ? OR verdict_tok LIKE ?)"
        args  = [f"%{q}%", f"%{q}%", f"%{q}%"]

        if year_from: where += " AND year >= ?"; args.append(int(year_from))
        if year_to:   where += " AND year <= ?"; args.append(int(year_to))
        if is_guilty: where += " AND is_guilty = ?"; args.append(int(is_guilty))

        sql = f"SELECT case_id, year, law_ids, verdict, is_guilty FROM cases {where} LIMIT {limit}"
        rows = await env.DB.prepare(sql).bind(*args).all()

        cases = [dict(r) for r in (rows.results or [])]
        total_sql = f"SELECT COUNT(*) as cnt FROM cases {where}"
        total_row = await env.DB.prepare(total_sql).bind(*args).first()
        total = total_row["cnt"] if total_row else 0

        return Response(json.dumps({"cases": cases, "total": total}, ensure_ascii=False),
                        headers=headers)

    # ── GET /api/laws ──────────────────────────────────────────────────
    if path == "/api/laws" and method == "GET":
        params = dict(p.split("=") for p in url.split("?")[-1].split("&") if "=" in p)
        q      = params.get("q", "").replace("+", " ")
        limit  = min(int(params.get("limit", 10)), 30)

        sql  = "SELECT law_id, law_code, law_name, section_number, content, end_date FROM laws WHERE content LIKE ? LIMIT ?"
        rows = await env.DB.prepare(sql).bind(f"%{q}%", limit).all()
        laws = [dict(r) for r in (rows.results or [])]

        return Response(json.dumps({"laws": laws}, ensure_ascii=False), headers=headers)

    # ── GET /api/case/<id> ─────────────────────────────────────────────
    m = re.match(r"^/api/case/(.+)$", path)
    if m and method == "GET":
        case_id = m.group(1).replace("-", "/", 1)
        row = await env.DB.prepare(
            "SELECT * FROM cases WHERE case_id = ?"
        ).bind(case_id).first()
        if not row:
            return Response(json.dumps({"error": "ไม่พบฎีกา"}),
                            status=404, headers=headers)
        return Response(json.dumps(dict(row), ensure_ascii=False), headers=headers)

    # ── GET /api/stats ─────────────────────────────────────────────────
    if path == "/api/stats":
        cases = await env.DB.prepare("SELECT COUNT(*) as n FROM cases").first()
        laws  = await env.DB.prepare("SELECT COUNT(*) as n FROM laws").first()
        guilty= await env.DB.prepare("SELECT COUNT(*) as n FROM cases WHERE is_guilty=1").first()
        return Response(json.dumps({
            "cases": cases["n"], "laws": laws["n"], "guilty": guilty["n"]
        }), headers=headers)

    # 404
    return Response(json.dumps({"error": "Not found"}), status=404, headers=headers)
