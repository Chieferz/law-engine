"""
Thai Law Search Tool — Claude Tool Definition
เชื่อมต่อ LawSearchEngine กับ Claude LAWYER AGENT ผ่าน tool use / function calling

Usage (ใน LAWYER AGENT):
    from lawyer_agent_tool import LAW_SEARCH_TOOL, handle_tool_call

    # เพิ่ม tool ใน Claude API call:
    response = client.messages.create(
        model="claude-opus-4-8",
        tools=[LAW_SEARCH_TOOL],
        messages=[...],
        ...
    )

    # จัดการ tool call จาก response:
    if response.stop_reason == "tool_use":
        for block in response.content:
            if block.type == "tool_use":
                result = handle_tool_call(block.name, block.input)
                # ส่ง result กลับใน tool_result block
"""

import json
import os
from typing import Any
from search_engine import LawSearchEngine

# ─── Singleton engine ────────────────────────────────────────────────────────
_engine: LawSearchEngine | None = None


def get_engine(db_path: str | None = None) -> LawSearchEngine:
    """คืน singleton LawSearchEngine — สร้างครั้งแรกครั้งเดียว"""
    global _engine
    if _engine is None:
        _engine = LawSearchEngine(db_path)
    return _engine


# ─── Claude Tool Definition ──────────────────────────────────────────────────

LAW_SEARCH_TOOL = {
    "name": "search_thai_law",
    "description": (
        "ค้นหาคำพิพากษาศาลฎีกาและบทกฎหมายไทย "
        "ใช้เมื่อต้องการอ้างอิงตัวบทกฎหมาย, มาตราที่เกี่ยวข้อง, "
        "หรือแนวคำพิพากษาฎีกา เพื่อสนับสนุนการวิเคราะห์คดี"
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": (
                    "คำค้นหา เช่น 'หมิ่นประมาท', 'ดูหมิ่น', 'ยกเว้นความผิด', "
                    "'ละเมิด', 'สัญญา' ฯลฯ รองรับภาษาไทย"
                ),
            },
            "search_type": {
                "type": "string",
                "enum": ["all", "cases", "laws"],
                "description": (
                    "ประเภทการค้นหา: "
                    "'all'=ทั้งคดีและกฎหมาย, "
                    "'cases'=เฉพาะคำพิพากษาฎีกา, "
                    "'laws'=เฉพาะตัวบทกฎหมาย"
                ),
                "default": "all",
            },
            "limit": {
                "type": "integer",
                "description": "จำนวนผลลัพธ์สูงสุดต่อประเภท (ค่าเริ่มต้น: 5, สูงสุด: 20)",
                "default": 5,
                "minimum": 1,
                "maximum": 20,
            },
            "is_guilty": {
                "type": "integer",
                "enum": [0, 1],
                "description": (
                    "กรองคำพิพากษา: 1=เฉพาะคดีที่ตัดสินว่าผิด, "
                    "0=เฉพาะคดีที่ยกฟ้อง (ไม่ระบุ=ทั้งหมด)"
                ),
            },
            "year_from": {
                "type": "integer",
                "description": "ปี พ.ศ. เริ่มต้น เช่น 2540",
            },
            "year_to": {
                "type": "integer",
                "description": "ปี พ.ศ. สิ้นสุด เช่น 2566",
            },
            "law_code": {
                "type": "string",
                "description": (
                    "รหัสกฎหมาย: 'CC'=ป.อาญา, 'CCA'=ป.แพ่งและพาณิชย์, "
                    "'CCCP'=ป.วิ.อาญา, 'CCP'=ป.วิ.แพ่ง"
                ),
            },
            "section": {
                "type": "string",
                "description": "เลขมาตราที่ต้องการ เช่น '326', '329'",
            },
        },
        "required": ["query"],
    },
}

# ─── Tool handler ────────────────────────────────────────────────────────────

def handle_tool_call(tool_name: str, tool_input: dict[str, Any]) -> str:
    """
    จัดการ tool call จาก Claude และ return JSON string
    เรียกใน tool_result block ของ messages API
    """
    if tool_name != "search_thai_law":
        return json.dumps({"error": f"Unknown tool: {tool_name}"}, ensure_ascii=False)

    try:
        return _execute_search(tool_input)
    except Exception as e:
        return json.dumps(
            {"error": str(e), "query": tool_input.get("query", "")},
            ensure_ascii=False
        )


def _execute_search(params: dict) -> str:
    engine = get_engine()
    query = params.get("query", "").strip()
    if not query:
        return json.dumps({"error": "query ต้องไม่ว่าง"}, ensure_ascii=False)

    search_type = params.get("search_type", "all")
    limit = min(int(params.get("limit", 5)), 20)
    filters = {}

    if "is_guilty" in params and params["is_guilty"] is not None:
        filters["is_guilty"] = int(params["is_guilty"])
    if "year_from" in params:
        filters["year_from"] = int(params["year_from"])
    if "year_to" in params:
        filters["year_to"] = int(params["year_to"])
    if "law_code" in params:
        filters["law_code"] = params["law_code"]
    if "section" in params:
        filters["section"] = str(params["section"])

    do_cases = search_type in ("all", "cases")
    do_laws = search_type in ("all", "laws")

    result = engine.search(
        query,
        limit=limit,
        search_cases=do_cases,
        search_laws=do_laws,
        **filters,
    )

    # Format output สำหรับ Claude
    output = {
        "query": query,
        "summary": _make_summary(result),
        "cases": [],
        "laws": [],
    }

    for c in result.cases:
        output["cases"].append({
            "case_id": c.case_id,
            "year": c.year,
            "result": c.guilty_label,
            "law_refs": c.law_ids,
            "fact_summary": _truncate(c.fact, 300),
            "decision_summary": _truncate(c.decision, 300),
            "verdict": _truncate(c.verdict, 200),
        })

    for l in result.laws:
        end_date = (l.end_date or "").strip()
        is_current = not end_date or end_date == "0000-00-00"
        output["laws"].append({
            "law_id": l.law_id,
            "law_name": l.law_name,
            "section": l.section_number,
            "content": _truncate(l.content, 500),
            "status": "ปัจจุบัน" if is_current else f"สิ้นสุด {end_date}",
            "effective_date": l.effective_date,
        })

    return json.dumps(output, ensure_ascii=False, indent=2)


def _make_summary(result) -> str:
    parts = []
    if result.total_cases > 0:
        parts.append(f"พบคำพิพากษา {result.total_cases} คดี")
    if result.total_laws > 0:
        parts.append(f"บทกฎหมาย {result.total_laws} มาตรา")
    if not parts:
        return "ไม่พบผลลัพธ์"
    return ", ".join(parts)


def _truncate(text: str, length: int) -> str:
    if not text:
        return ""
    text = text.strip()
    if len(text) <= length:
        return text
    return text[:length] + "…"


# ─── ตัวอย่างการใช้งานกับ Claude SDK ─────────────────────────────────────────

EXAMPLE_USAGE = '''
"""ตัวอย่าง LAWYER AGENT ที่ใช้ search_thai_law tool"""

import anthropic
import json
from lawyer_agent_tool import LAW_SEARCH_TOOL, handle_tool_call

client = anthropic.Anthropic()

SYSTEM_PROMPT = """คุณคือ LAWYER AGENT ผู้ช่วยทนายความไทยผู้เชี่ยวชาญ
คุณมีเครื่องมือค้นหากฎหมายและคำพิพากษาศาลฎีกาไทย
เมื่อวิเคราะห์คดี ให้อ้างอิงมาตราและฎีกาที่เกี่ยวข้องเสมอ"""

def run_lawyer_agent(user_question: str) -> str:
    messages = [{"role": "user", "content": user_question}]

    while True:
        response = client.messages.create(
            model="claude-opus-4-8",
            max_tokens=4096,
            system=SYSTEM_PROMPT,
            tools=[LAW_SEARCH_TOOL],
            messages=messages,
        )

        if response.stop_reason == "end_turn":
            # ดึง text response
            for block in response.content:
                if hasattr(block, "text"):
                    return block.text
            return ""

        if response.stop_reason == "tool_use":
            # เพิ่ม assistant message พร้อม tool_use blocks
            messages.append({"role": "assistant", "content": response.content})

            # จัดการ tool calls ทั้งหมด
            tool_results = []
            for block in response.content:
                if block.type == "tool_use":
                    result_str = handle_tool_call(block.name, block.input)
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": result_str,
                    })

            # ส่ง tool results กลับ
            messages.append({"role": "user", "content": tool_results})
        else:
            break

    return "เกิดข้อผิดพลาด"


# ทดสอบ
if __name__ == "__main__":
    answer = run_lawyer_agent(
        "อยากทราบว่าการโพสต์ข้อความในโซเชียลมีเดียที่กล่าวถึงบุคคลอื่นในแง่ลบ "
        "จะเข้าข่ายหมิ่นประมาทตามกฎหมายอาญาหรือไม่ และมีแนวฎีกาอย่างไรบ้าง"
    )
    print(answer)
'''


# ─── Quick test ──────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("=" * 60)
    print("🔧 Lawyer Agent Tool — Quick Test")
    print("=" * 60)

    # Test 1: ค้นหาทั่วไป
    print("\n📋 Test 1: search_thai_law({'query': 'หมิ่นประมาท', 'limit': 3})")
    result = handle_tool_call("search_thai_law", {"query": "หมิ่นประมาท", "limit": 3})
    data = json.loads(result)
    print(f"   Summary: {data['summary']}")
    for c in data['cases'][:2]:
        print(f"   Case {c['case_id']} [{c['result']}]: {c['verdict'][:60]}")
    for l in data['laws'][:2]:
        print(f"   Law {l['law_name']} ม.{l['section']}: {l['content'][:60]}")

    # Test 2: ค้นหาคำพิพากษายกฟ้อง
    print("\n📋 Test 2: เฉพาะคดียกฟ้อง")
    result2 = handle_tool_call("search_thai_law", {
        "query": "วิจารณ์ติชม",
        "search_type": "cases",
        "is_guilty": 0,
        "limit": 3,
    })
    data2 = json.loads(result2)
    print(f"   Summary: {data2['summary']}")
    for c in data2['cases']:
        print(f"   {c['case_id']} ({c['year']}) [{c['result']}]")

    # Test 3: ค้นหามาตรา
    print("\n📋 Test 3: ตัวบทกฎหมาย ม.329")
    result3 = handle_tool_call("search_thai_law", {
        "query": "ข้อยกเว้น fair comment",
        "search_type": "laws",
        "section": "329",
    })
    data3 = json.loads(result3)
    print(f"   Summary: {data3['summary']}")
    for l in data3['laws']:
        print(f"   {l['law_name']} ม.{l['section']} ({l['status']}): {l['content'][:80]}")

    print("\n✅ Tool ทำงานปกติ — พร้อมใช้กับ LAWYER AGENT")
    print("\n" + "=" * 60)
    print("📖 ตัวอย่างการใช้งาน:")
    print(EXAMPLE_USAGE[:500] + "...")
