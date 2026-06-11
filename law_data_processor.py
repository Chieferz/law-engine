"""
Thai Law Dataset Processor
ประมวลผลข้อมูลกฎหมายไทยจาก PyThaiNLP/thai-law
Source: https://github.com/PyThaiNLP/thai-law
License: Public Domain (พ.ร.บ.ลิขสิทธิ์ มาตรา 7)
"""

import pandas as pd
import json
import os

DATA_DIR = os.path.join(os.path.dirname(__file__), '..', 'data')
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), '..', 'output')
os.makedirs(OUTPUT_DIR, exist_ok=True)


def load_law_groups() -> pd.DataFrame:
    """โหลดหมวดหมู่กฎหมายทั้งหมด"""
    df = pd.read_csv(os.path.join(DATA_DIR, 'law_groups.csv'))
    print(f"✅ โหลดหมวดหมู่กฎหมาย {len(df)} หมวด")
    return df


def load_law_urls() -> pd.DataFrame:
    """โหลด URL ของกฎหมายทั้งหมดพร้อม metadata"""
    df = pd.read_csv(os.path.join(DATA_DIR, 'law_url_df.csv'))
    print(f"✅ โหลด URL กฎหมาย {len(df)} รายการ")
    return df


def load_law_items() -> pd.DataFrame:
    """โหลด URL ของแต่ละมาตราในกฎหมาย"""
    df = pd.read_csv(os.path.join(DATA_DIR, 'law_item_urls.csv'))
    print(f"✅ โหลดมาตราย่อย {len(df)} รายการ")
    return df


# =========================================================
# ฟิลเตอร์เฉพาะกฎหมายที่เกี่ยวข้องกับงานคดีของคุณ
# =========================================================

RELEVANT_GROUPS = [
    "ศาล และกระบวนการยุติธรรม",  # ป.วิ.อาญา ป.วิ.แพ่ง
    "แรงงาน",                      # คดีแรงงาน
    "ธุรกิจ และพาณิชยกรรม",        # คดีแพ่ง สัญญา
    "ครอบครัว และมรดก",            # คดีแพ่ง
    "ทุจริต และประพฤติมิชอบ",      # คดีอาญา
    "ความมั่นคง และการรักษาความสงบเรียบร้อย",
    "สาธารณสุข",                   # คดีที่เกี่ยวกับสถานพยาบาล
    "คุ้มครองผู้บริโภค",
]

IMPORTANT_LAW_KEYWORDS = [
    "ประมวลกฎหมายอาญา",
    "ประมวลกฎหมายวิธีพิจารณาความอาญา",
    "ประมวลกฎหมายแพ่งและพาณิชย์",
    "ประมวลกฎหมายวิธีพิจารณาความแพ่ง",
    "หมิ่นประมาท",
    "แรงงาน",
    "สถานพยาบาล",
    "คุ้มครองผู้บริโภค",
]


def filter_relevant_laws(df_urls: pd.DataFrame) -> pd.DataFrame:
    """กรองเฉพาะกฎหมายที่เกี่ยวข้องกับงานคดี"""
    mask_group = df_urls['law_group'].isin(RELEVANT_GROUPS)
    mask_keyword = df_urls['title'].apply(
        lambda t: any(kw in str(t) for kw in IMPORTANT_LAW_KEYWORDS)
    )
    filtered = df_urls[mask_group | mask_keyword].copy()
    print(f"✅ กรองแล้วได้กฎหมายที่เกี่ยวข้อง {len(filtered)} รายการ")
    return filtered


def get_law_download_urls(df_filtered: pd.DataFrame) -> list[dict]:
    """สร้าง list ของ URL ที่จะดาวน์โหลด"""
    urls = []
    for _, row in df_filtered.iterrows():
        urls.append({
            'title': row['title'],
            'law_group': row['law_group'],
            'law_type': row['law_type'],
            'sysid': row['sysid'],
            'download_url': f"https://www.krisdika.go.th/librarian/get?sysid={row['sysid']}&ext=htm",
        })
    return urls


def save_law_index(urls: list[dict], filename: str = 'law_index.json'):
    """บันทึก index ของกฎหมายที่ต้องดาวน์โหลด"""
    output_path = os.path.join(OUTPUT_DIR, filename)
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(urls, f, ensure_ascii=False, indent=2)
    print(f"✅ บันทึก law_index ไปที่ {output_path} ({len(urls)} รายการ)")
    return output_path


def generate_summary_report(df_groups: pd.DataFrame, df_filtered: pd.DataFrame):
    """สรุปรายงานสถิติ"""
    print("\n" + "="*60)
    print("📊 สรุปข้อมูลกฎหมายไทย (PyThaiNLP/thai-law)")
    print("="*60)
    print(f"\n📁 หมวดหมู่ทั้งหมด: {len(df_groups)} หมวด")
    print(f"📜 กฎหมายทั้งหมดในฐาน: {df_groups['nb_laws'].sum()} ฉบับ")
    print(f"⭐ กฎหมายที่เกี่ยวข้องกับงานคดี: {len(df_filtered)} ฉบับ")

    print("\n📂 กฎหมายตามหมวด (เฉพาะที่เกี่ยวข้อง):")
    for group, count in df_filtered['law_group'].value_counts().items():
        print(f"  • {group}: {count} ฉบับ")

    print("\n⚖️ กฎหมายสำคัญที่พบ:")
    important = df_filtered[
        df_filtered['title'].apply(
            lambda t: any(kw in str(t) for kw in [
                "ประมวลกฎหมายอาญา",
                "ประมวลกฎหมายวิธีพิจารณาความอาญา",
                "ประมวลกฎหมายแพ่งและพาณิชย์",
                "ประมวลกฎหมายวิธีพิจารณาความแพ่ง",
            ])
        )
    ]
    for _, row in important.iterrows():
        print(f"  ✓ {row['title']}")
    print("="*60)


if __name__ == "__main__":
    print("🔄 กำลังโหลดข้อมูลกฎหมายไทย...\n")

    df_groups = load_law_groups()
    df_urls = load_law_urls()
    df_items = load_law_items()

    df_filtered = filter_relevant_laws(df_urls)
    urls = get_law_download_urls(df_filtered)
    save_law_index(urls)
    generate_summary_report(df_groups, df_filtered)

    # บันทึก filtered CSV ด้วย
    df_filtered.to_csv(os.path.join(OUTPUT_DIR, 'relevant_laws.csv'),
                       index=False, encoding='utf-8-sig')
    print(f"\n✅ บันทึก relevant_laws.csv เรียบร้อย")
