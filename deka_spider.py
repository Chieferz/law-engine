"""
Spider: deka_supremecourt — คำพิพากษาศาลฎีกา
============================================================
⚠️  หมายเหตุสำคัญเรื่อง robots.txt
============================================================

เว็บไซต์ deka.supremecourt.or.th มี robots.txt ที่ไม่อนุญาต
ให้ scrape โดยอัตโนมัติ (Disallow: /)

ดังนั้น spider นี้จึงเป็น "โครงสร้าง" ที่เตรียมไว้
ให้ใช้ต่อเมื่อได้รับอนุญาตจากศาลฎีกา หรือใช้วิธีอื่นด้านล่าง

============================================================
🔄 ทางเลือกที่ใช้ได้เลย (ไม่ติด robots.txt)
============================================================

1. TSCC Dataset (GitHub)
   github.com/KevinMercury/tscc-dataset
   → คำพิพากษา 1,000 คดีอาญา รวมคดีหมิ่นประมาท
   → ดาวน์โหลดได้เลย

2. เว็บไซต์ศาลฎีกา API (ถ้ามี)
   ตรวจสอบเพิ่มเติมที่:
   https://www.supremecourt.or.th

3. ขอข้อมูลโดยตรงจากศาลฎีกา
   ตามพ.ร.บ.ข้อมูลข่าวสารของราชการ พ.ศ. 2540

============================================================
โครงสร้าง Spider (ใช้เมื่อได้รับอนุญาต)
============================================================
"""

import scrapy
import json
import time
import re
from pathlib import Path


class DekaSupremeCourtSpider(scrapy.Spider):
    """
    Spider สำหรับ deka.supremecourt.or.th
    *** ใช้งานได้เมื่อได้รับอนุญาตจากศาลฎีกาเท่านั้น ***
    """
    name = "deka_supremecourt"
    allowed_domains = ["deka.supremecourt.or.th"]

    # ⚠️ ตั้งค่า conservative มากเพื่อไม่กระทบ server ของราชการ
    custom_settings = {
        'DOWNLOAD_DELAY': 5.0,
        'RANDOMIZE_DOWNLOAD_DELAY': True,
        'CONCURRENT_REQUESTS': 1,
        'ROBOTSTXT_OBEY': True,   # ← ปิดเมื่อได้รับอนุญาตเป็นลายลักษณ์อักษร
        'USER_AGENT': (
            'ThaiLegalResearchBot/1.0 '
            '(Academic Research; Thai Supreme Court Judgments)'
        ),
        'LOG_LEVEL': 'INFO',
    }

    # หมวดคดีที่ต้องการ (ปรับตามต้องการ)
    CASE_TYPES = {
        'อาญา': 'criminal',
        'แพ่ง': 'civil',
        'แรงงาน': 'labor',
    }

    # คีย์เวิร์ดที่เกี่ยวข้องกับคดีหมิ่นประมาท
    DEFAMATION_KEYWORDS = [
        'หมิ่นประมาท',
        'มาตรา 326',
        'มาตรา 328',
        'มาตรา 329',
        'มาตรา 330',
        'โฆษณา',
        'ดูหมิ่น',
    ]

    def __init__(self, output_dir=None, keywords=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.output_dir = output_dir or '/home/claude/thai_law_project/output/deka'
        Path(self.output_dir).mkdir(parents=True, exist_ok=True)

        self.search_keywords = keywords.split(',') if keywords else self.DEFAMATION_KEYWORDS
        self.results = []

    def start_requests(self):
        """จุดเริ่มต้น — search หา คำพิพากษาตาม keyword"""
        # URL pattern ของ deka.supremecourt.or.th
        # (ต้อง verify จาก browser ก่อนใช้งาน)
        base_search_url = "https://deka.supremecourt.or.th/search"

        for keyword in self.search_keywords:
            params = {
                'keyword': keyword,
                'type': 'criminal',
            }
            url = f"{base_search_url}?keyword={keyword}"
            yield scrapy.Request(
                url=url,
                callback=self.parse_search_results,
                meta={'keyword': keyword},
            )

    def parse_search_results(self, response):
        """แยก list คำพิพากษาจากหน้า search"""
        keyword = response.meta['keyword']

        # ⚠️ XPath/CSS selectors เหล่านี้ต้อง inspect จาก browser จริง
        # ตัวอย่าง structure ที่น่าจะเป็น:
        judgment_links = response.css('a.judgment-link::attr(href)').getall()
        if not judgment_links:
            # ลอง pattern อื่น
            judgment_links = response.css(
                'table tr td a::attr(href)'
            ).getall()

        self.logger.info(
            f"🔍 keyword='{keyword}' พบ {len(judgment_links)} links"
        )

        for link in judgment_links:
            yield response.follow(
                link,
                callback=self.parse_judgment,
                meta={'keyword': keyword},
            )

        # ไปหน้าถัดไป (pagination)
        next_page = response.css('a.next-page::attr(href)').get()
        if next_page:
            yield response.follow(next_page, callback=self.parse_search_results,
                                  meta={'keyword': keyword})

    def parse_judgment(self, response):
        """แยกข้อมูลคำพิพากษา"""

        # ดึงข้อมูลจาก HTML — selectors ต้อง inspect จริง
        deka_no = response.css('.deka-number::text').get(default='').strip()
        year = response.css('.year::text').get(default='').strip()
        facts = response.css('.facts::text').getall()
        holding = response.css('.holding::text').getall()
        full_text = ' '.join(response.css('body *::text').getall())

        # ตรวจว่าเกี่ยวกับคดีหมิ่นประมาทหรือเปล่า
        is_defamation = any(
            kw in full_text for kw in self.DEFAMATION_KEYWORDS
        )

        item = {
            'deka_no': deka_no,
            'year': year,
            'facts': ' '.join(facts),
            'holding': ' '.join(holding),
            'full_text': full_text[:5000],  # จำกัด 5000 chars
            'url': response.url,
            'is_defamation': is_defamation,
            'scraped_at': time.strftime('%Y-%m-%d %H:%M:%S'),
        }

        # บันทึกไฟล์
        if deka_no:
            safe_no = re.sub(r'[^\w\-]', '_', deka_no)
            filepath = f"{self.output_dir}/deka_{safe_no}.json"
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(item, f, ensure_ascii=False, indent=2)

        yield item


# ============================================================
# TSCC Dataset Loader (ใช้ได้เลย — ไม่ต้อง scrape)
# ============================================================

class TSCCDatasetLoader:
    """
    โหลด TSCC Dataset (Thai Supreme Court Criminal Cases)
    github.com/KevinMercury/tscc-dataset
    ใช้ได้เลยโดยไม่ต้อง scrape
    """

    @staticmethod
    def download_tscc(output_dir: str):
        """ดาวน์โหลด TSCC dataset จาก GitHub"""
        import subprocess
        cmd = [
            'git', 'clone', '--depth=1',
            'https://github.com/KevinMercury/tscc-dataset.git',
            output_dir
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode == 0:
            print(f"✅ ดาวน์โหลด TSCC dataset สำเร็จ → {output_dir}")
        else:
            print(f"❌ Error: {result.stderr}")
        return result.returncode == 0

    @staticmethod
    def load_tscc_csv(tscc_dir: str):
        """โหลด TSCC data และกรองคดีหมิ่นประมาท"""
        import pandas as pd
        import glob

        csv_files = glob.glob(f"{tscc_dir}/**/*.csv", recursive=True)
        print(f"พบ CSV files: {csv_files}")

        dfs = []
        for f in csv_files:
            try:
                df = pd.read_csv(f)
                df['source_file'] = os.path.basename(f)
                dfs.append(df)
                print(f"  ✅ {f}: {len(df)} rows, columns={list(df.columns)}")
            except Exception as e:
                print(f"  ❌ {f}: {e}")

        if dfs:
            combined = pd.concat(dfs, ignore_index=True)
            print(f"\n📊 TSCC รวม: {len(combined)} คดี")
            return combined
        return None


if __name__ == "__main__":
    import os
    tscc_dir = '/home/claude/thai_law_project/output/tscc'
    if not os.path.exists(tscc_dir):
        TSCCDatasetLoader.download_tscc(tscc_dir)

    df = TSCCDatasetLoader.load_tscc_csv(tscc_dir)
    if df is not None:
        print(df.head())
