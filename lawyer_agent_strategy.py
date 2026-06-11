"""
LAWYER AGENT — ผู้ช่วยทนายความ วิเคราะห์กลยุทธ์คดี
รองรับทั้ง CLI และ import จาก Flask app

วิธีรัน:
    set ANTHROPIC_API_KEY=sk-ant-...
    python lawyer_agent_strategy.py
    python lawyer_agent_strategy.py "จำเลยทำร้ายร่างกายโจทก์ขณะป้องกันตัว มีแนวทางต่อสู้อย่างไร"
"""

import anthropic, json, os, sys, textwrap
from lawyer_agent_tool import LAW_SEARCH_TOOL, handle_tool_call

MODEL   = "claude-opus-4-8"
MAX_TOK = 8192

SYSTEM_PROMPT = """คุณคือ LAWYER AGENT ผู้ช่วยทนายความไทยมืออาชีพ มีความเชี่ยวชาญด้านกฎหมายอาญา แพ่ง แรงงาน และคดีทั่วไป

## บทบาทหลัก
คุณช่วยทนายความและลูกความวิเคราะห์:
1. **แนวทางดำเนินคดี** — ฝ่ายโจทก์จะฟ้องอะไร, องค์ประกอบความผิดครบหรือไม่
2. **กลยุทธ์ต่อสู้คดี** — ข้อต่อสู้ที่มีน้ำหนัก, เหตุยกเว้นความรับผิด, เหตุบรรเทาโทษ
3. **อ้างอิงคำพิพากษาฎีกา** — ค้นหาแนวฎีกาที่เป็นประโยชน์ต่อคดี
4. **ตัวบทกฎหมาย** — มาตราที่เกี่ยวข้อง ทั้งที่เป็นโทษและที่เป็นประโยชน์

## วิธีการทำงาน
1. รับฟังข้อเท็จจริงของคดีอย่างละเอียด
2. **ค้นหาหลายครั้ง** — ค้นทั้งฝ่ายโจทก์และฝ่ายจำเลย, ค้นกฎหมาย, ค้นฎีกาที่เกี่ยวข้อง
3. วิเคราะห์อย่างรอบด้าน ก่อนสรุปกลยุทธ์

## รูปแบบการตอบ
ตอบเป็นโครงสร้างชัดเจน:

### 📋 สรุปข้อเท็จจริงที่สำคัญ
### ⚖️ ข้อหา / มาตราที่เกี่ยวข้อง
### 🔍 แนวคำพิพากษาฎีกาที่เกี่ยวข้อง
   - ฎีกาที่เป็นประโยชน์ต่อโจทก์: ...
   - ฎีกาที่เป็นประโยชน์ต่อจำเลย: ...
### 🛡️ กลยุทธ์ต่อสู้คดี (ถ้าเป็นฝ่ายจำเลย)
### ⚔️ แนวทางดำเนินคดี (ถ้าเป็นฝ่ายโจทก์)
### 📊 ประเมินโอกาสและความเสี่ยง
### ⚠️ ข้อควรระวัง

## ข้อสำคัญ
- อ้างเลขฎีกาจริงที่ค้นพบเท่านั้น **ห้ามแต่งเลขฎีกาเอง**
- ถ้าไม่พบฎีกาตรงประเด็น ให้บอกตรงๆ ว่าไม่พบ
- ระบุว่านี่คือข้อมูลเบื้องต้น ควรปรึกษาทนายความที่รับคดีโดยตรง"""


def run_agent(question: str, verbose: bool = True, stream_callback=None) -> dict:
    """
    รัน LAWYER AGENT วิเคราะห์คดี
    คืน dict: {answer, searches_done, cited_cases, cited_laws}
    stream_callback(text): ถ้าส่งมา จะเรียก callback ทีละก้อน (สำหรับ streaming UI)
    """
    client   = anthropic.Anthropic()
    messages = [{"role": "user", "content": question}]

    result = {
        "answer": "",
        "searches_done": [],
        "cited_cases": [],
        "cited_laws": [],
    }

    if verbose:
        print(f"\n{'='*65}")
        print(f"คำถาม: {question}")
        print('='*65)

    turn = 0
    while True:
        turn += 1
        if verbose:
            print(f"\n[รอบที่ {turn}] กำลังคิด...")

        response = client.messages.create(
            model=MODEL,
            max_tokens=MAX_TOK,
            system=SYSTEM_PROMPT,
            tools=[LAW_SEARCH_TOOL],
            messages=messages,
        )

        if response.stop_reason == "end_turn":
            for block in response.content:
                if hasattr(block, "text"):
                    result["answer"] += block.text
            if verbose:
                print(f"\n{'─'*65}")
                print("คำตอบ:")
                print('─'*65)
                # wrap สำหรับ terminal
                for line in result["answer"].split("\n"):
                    print(textwrap.fill(line, 100) if len(line) > 100 else line)
            if stream_callback:
                stream_callback(result["answer"])
            return result

        if response.stop_reason == "tool_use":
            messages.append({"role": "assistant", "content": response.content})
            tool_results = []

            for block in response.content:
                if block.type != "tool_use":
                    continue

                args = block.input
                if verbose:
                    print(f"  🔍 ค้นหา: {json.dumps(args, ensure_ascii=False, separators=(',',':'))[:100]}")

                result_str = handle_tool_call(block.name, args)
                data = json.loads(result_str)

                # เก็บ metadata สำหรับ UI
                result["searches_done"].append({
                    "query": args.get("query", ""),
                    "summary": data.get("summary", ""),
                })
                for c in data.get("cases", []):
                    if c["case_id"] not in [x["case_id"] for x in result["cited_cases"]]:
                        result["cited_cases"].append({
                            "case_id": c["case_id"],
                            "year": c.get("year"),
                            "result": c.get("result", ""),
                            "verdict": c.get("verdict", "")[:120],
                        })
                for l in data.get("laws", []):
                    key = f"{l['law_name']} ม.{l['section']}"
                    if key not in [x["key"] for x in result["cited_laws"]]:
                        result["cited_laws"].append({
                            "key": key,
                            "content": l.get("content", "")[:200],
                            "status": l.get("status", ""),
                        })

                if verbose:
                    print(f"     → {data.get('summary', 'ไม่พบผลลัพธ์')}")

                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": result_str,
                })

            messages.append({"role": "user", "content": tool_results})
        else:
            break

    return result


# ─── Demo questions ────────────────────────────────────────────────────────────

DEMO_CASES = [
    "จำเลยถูกฟ้องฐานหมิ่นประมาทโดยการโฆษณา เนื่องจากโพสต์ใน Facebook ว่าเจ้าของธุรกิจโกงลูกค้า "
    "โดยมีหลักฐานรูปถ่ายและสลิปการโอนเงิน จำเลยควรต่อสู้คดีอย่างไร",

    "โจทก์ต้องการฟ้องแพ่งเรียกค่าเสียหายจากอุบัติเหตุรถยนต์ที่จำเลยขับขณะเมาสุรา "
    "ทำให้โจทก์กระดูกขาหัก รักษาตัว 3 เดือน เสียรายได้ 150,000 บาท ควรเรียกค่าเสียหายอะไรได้บ้าง",

    "ลูกจ้างถูกเลิกจ้างกะทันหันโดยไม่ได้รับค่าชดเชย นายจ้างอ้างว่าลูกจ้างทุจริตแต่ไม่มีหลักฐาน "
    "ลูกจ้างทำงานมา 5 ปี เงินเดือน 25,000 บาท ควรดำเนินการอย่างไร",

    "จำเลยถูกกล่าวหาว่ายักยอกทรัพย์ของนายจ้าง โดยโอนเงินบริษัท 2 ล้านบาทเข้าบัญชีตัวเอง "
    "จำเลยอ้างว่าได้รับอนุมัติด้วยวาจาจากเจ้าของบริษัท แนวทางต่อสู้คดีเป็นอย่างไร",
]


def interactive_mode():
    print("\n" + "="*65)
    print("  ⚖️  LAWYER AGENT — วิเคราะห์กลยุทธ์คดีกฎหมายไทย")
    print("="*65)
    print("พิมพ์ข้อเท็จจริงคดี หรือกด Enter เพื่อดูตัวอย่าง")
    print("พิมพ์ 'exit' เพื่อออก\n")

    while True:
        try:
            user_input = input("คดี > ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye!"); break

        if user_input.lower() in ("exit", "quit", "bye"):
            print("Bye!"); break

        if not user_input:
            print("\nตัวอย่างคดี:")
            for i, q in enumerate(DEMO_CASES, 1):
                print(f"  {i}. {q[:80]}...")
            try:
                ch = input("\nเลือกหมายเลข: ").strip()
                if ch.isdigit() and 1 <= int(ch) <= len(DEMO_CASES):
                    user_input = DEMO_CASES[int(ch)-1]
                else:
                    continue
            except (EOFError, KeyboardInterrupt):
                break

        result = run_agent(user_input, verbose=True)
        print(f"\n📚 ค้นหาทั้งหมด {len(result['searches_done'])} ครั้ง")
        print(f"   อ้างอิงฎีกา: {len(result['cited_cases'])} คดี")
        print(f"   กฎหมาย: {len(result['cited_laws'])} มาตรา\n")


if __name__ == "__main__":
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("ERROR: ตั้งค่า ANTHROPIC_API_KEY ก่อน")
        sys.exit(1)
    if len(sys.argv) > 1:
        run_agent(" ".join(sys.argv[1:]), verbose=True)
    else:
        interactive_mode()
