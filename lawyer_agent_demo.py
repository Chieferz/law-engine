"""
LAWYER AGENT — Demo ครบวงจร
ตัวอย่างการใช้ Claude API + search_thai_law tool

วิธีรัน:
    pip install anthropic
    set ANTHROPIC_API_KEY=sk-ant-...   (Windows)
    python3 lawyer_agent_demo.py

หรือถามคำถามเดียว:
    python3 lawyer_agent_demo.py "การโพสต์ข้อความด่าทอใน Facebook ผิดกฎหมายอะไร"
"""

import anthropic
import json
import os
import sys
import textwrap
from lawyer_agent_tool import LAW_SEARCH_TOOL, handle_tool_call

# ─── Config ───────────────────────────────────────────────────────────────────

MODEL   = "claude-opus-4-8"
MAX_TOK = 4096

SYSTEM_PROMPT = """คุณคือ LAWYER AGENT ผู้ช่วยทนายความไทยผู้เชี่ยวชาญ
มีความรู้เรื่องกฎหมายไทยทุกด้าน โดยเฉพาะคดีอาญาและคดีแพ่ง

คุณมีเครื่องมือ search_thai_law สำหรับค้นหา:
• คำพิพากษาศาลฎีกา (แนวคำพิพากษา)
• ตัวบทกฎหมาย (ประมวลกฎหมายอาญา, แพ่งฯ และอื่นๆ)

แนวทางการตอบ:
1. ค้นหากฎหมายและฎีกาที่เกี่ยวข้องก่อนเสมอ
2. อ้างอิงมาตราและเลขฎีกาในคำตอบ
3. แยกแยะองค์ประกอบความผิด, โทษ, และข้อต่อสู้ได้
4. ใช้ภาษาเข้าใจง่าย ไม่ใช้ศัพท์กฎหมายโดยไม่อธิบาย
5. ระบุเสมอว่านี่คือข้อมูลเบื้องต้น ควรปรึกษาทนายจริงสำหรับคดีสำคัญ"""

# ─── Agent loop ───────────────────────────────────────────────────────────────

def run_agent(question: str, verbose: bool = True) -> str:
    """
    รัน LAWYER AGENT — agentic loop จนได้คำตอบ
    Returns: คำตอบสุดท้าย (string)
    """
    client   = anthropic.Anthropic()
    messages = [{"role": "user", "content": question}]

    if verbose:
        print(f"\n{'='*60}")
        print(f"คำถาม: {question}")
        print('='*60)

    turn = 0
    while True:
        turn += 1
        if verbose:
            print(f"\n[Claude กำลังคิด... รอบที่ {turn}]")

        response = client.messages.create(
            model=MODEL,
            max_tokens=MAX_TOK,
            system=SYSTEM_PROMPT,
            tools=[LAW_SEARCH_TOOL],
            messages=messages,
        )

        # ── จบแล้ว: ดึง text ──────────────────────────────────────────────
        if response.stop_reason == "end_turn":
            answer = ""
            for block in response.content:
                if hasattr(block, "text"):
                    answer += block.text
            if verbose:
                print(f"\n{'─'*60}")
                print("คำตอบ:")
                print('─'*60)
                print(answer)
            return answer

        # ── Tool use ──────────────────────────────────────────────────────
        if response.stop_reason == "tool_use":
            messages.append({"role": "assistant", "content": response.content})

            tool_results = []
            for block in response.content:
                if block.type == "tool_use":
                    if verbose:
                        args = block.input
                        print(f"\n  >> search_thai_law({json.dumps(args, ensure_ascii=False)})")

                    result_str = handle_tool_call(block.name, block.input)
                    data       = json.loads(result_str)

                    if verbose:
                        print(f"     {data.get('summary', '')}")
                        for c in data.get("cases", [])[:2]:
                            label = c.get("result", "")
                            print(f"     คดี {c['case_id']} [{label}]")
                        for l in data.get("laws", [])[:2]:
                            print(f"     กฎหมาย {l['law_name']} ม.{l['section']}")

                    tool_results.append({
                        "type":        "tool_result",
                        "tool_use_id": block.id,
                        "content":     result_str,
                    })

            messages.append({"role": "user", "content": tool_results})

        else:
            # stop_reason อื่น
            break

    return "เกิดข้อผิดพลาดใน agent loop"


# ─── Interactive mode ─────────────────────────────────────────────────────────

DEMO_QUESTIONS = [
    "การโพสต์ข้อความด่าทอบุคคลอื่นใน Facebook มีความผิดตามกฎหมายอะไรบ้าง โทษเท่าไหร่",
    "จำเลยพูดว่า 'นายแดงเป็นคนโกง' ต่อหน้าคนอื่น จะเข้าข่ายหมิ่นประมาทหรือไม่",
    "มาตรา 329 ป.อาญา คืออะไร และใช้เป็นข้อต่อสู้คดีหมิ่นประมาทได้อย่างไร",
    "แนวคำพิพากษาฎีกาเรื่องหมิ่นประมาทที่ยกฟ้องมีเหตุผลอะไรบ้าง",
]


def interactive_mode():
    print("\n" + "="*60)
    print("  LAWYER AGENT — ระบบช่วยวิเคราะห์คดีกฎหมายไทย")
    print("="*60)
    print("พิมพ์คำถาม หรือกด Enter เพื่อดูคำถามตัวอย่าง")
    print("พิมพ์ 'exit' เพื่อออก\n")

    while True:
        try:
            user_input = input("คำถาม > ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye!")
            break

        if user_input.lower() in ("exit", "quit", "bye"):
            print("Bye!")
            break

        if not user_input:
            # แสดงคำถามตัวอย่าง
            print("\nคำถามตัวอย่าง:")
            for i, q in enumerate(DEMO_QUESTIONS, 1):
                print(f"  {i}. {q}")
            try:
                choice = input("\nเลือกหมายเลข (หรือ Enter เพื่อข้าม): ").strip()
                if choice.isdigit() and 1 <= int(choice) <= len(DEMO_QUESTIONS):
                    user_input = DEMO_QUESTIONS[int(choice)-1]
                    print(f"\nคำถาม: {user_input}")
                else:
                    continue
            except (EOFError, KeyboardInterrupt):
                break

        run_agent(user_input, verbose=True)
        print()


# ─── Main ─────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    # ตรวจสอบ API key
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("ERROR: ต้องตั้งค่า ANTHROPIC_API_KEY ก่อน")
        print("  Windows: set ANTHROPIC_API_KEY=sk-ant-...")
        print("  Mac/Linux: export ANTHROPIC_API_KEY=sk-ant-...")
        sys.exit(1)

    if len(sys.argv) > 1:
        # รันด้วย argument โดยตรง
        question = " ".join(sys.argv[1:])
        run_agent(question, verbose=True)
    else:
        interactive_mode()
