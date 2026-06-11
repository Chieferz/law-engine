"""
Spider: krisdika_law_downloader
ดึงเนื้อหากฎหมายจาก krisdika.go.th (สำนักงานคณะกรรมการกฤษฎีกา)

ข้อมูลเป็น Public Domain ตาม พ.ร.บ.ลิขสิทธิ์ มาตรา 7
Spider นี้ใช้ law_index.json ที่สร้างจาก law_data_processor.py

วิธีรัน:
  cd /home/claude/thai_law_project/scrapers
  scrapy runspider spiders/krisdika_spider.py \
    -s OUTPUT_DIR=/home/claude/thai_law_project/output/laws \
    -s LAW_INDEX=/home/claude/thai_law_project/output/law_index.json \
    -o /home/claude/thai_law_project/output/laws_scraped.jsonl
"""

import scrapy
import json
import os
import time
from pathlib import Path


class KrisdikaLawSpider(scrapy.Spider):
    name = "krisdika_law"
    allowed_domains = ["krisdika.go.th", "www.krisdika.go.th"]

    # ชะลอความเร็ว — เป็นมิตรกับ server ของรัฐ
    custom_settings = {
        'DOWNLOAD_DELAY': 2.0,          # รอ 2 วินาทีระหว่าง request
        'RANDOMIZE_DOWNLOAD_DELAY': True, # สุ่ม 1-3 วินาที
        'CONCURRENT_REQUESTS': 1,        # ส่งทีละ 1 request เท่านั้น
        'ROBOTSTXT_OBEY': True,
        'USER_AGENT': (
            'Mozilla/5.0 (compatible; ThaiLawResearchBot/1.0; '
            'Legal Research; +contact@example.com)'
        ),
        'FEEDS': {},  # ปิด default feed เพราะเราจัดการเองใน pipeline
        'LOG_LEVEL': 'INFO',
        # Retry settings
        'RETRY_TIMES': 3,
        'RETRY_HTTP_CODES': [500, 502, 503, 504, 408],
    }

    def __init__(self, law_index=None, output_dir=None, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # รับ path จาก argument หรือใช้ default
        self.law_index_path = law_index or os.environ.get(
            'LAW_INDEX',
            '/home/claude/thai_law_project/output/law_index.json'
        )
        self.output_dir = output_dir or os.environ.get(
            'OUTPUT_DIR',
            '/home/claude/thai_law_project/output/laws'
        )

        Path(self.output_dir).mkdir(parents=True, exist_ok=True)

        # โหลด law index
        with open(self.law_index_path, encoding='utf-8') as f:
            self.law_list = json.load(f)

        self.logger.info(
            f"🔄 โหลด law_index สำเร็จ: {len(self.law_list)} กฎหมาย"
        )

    def start_requests(self):
        """สร้าง requests จาก law_index"""
        # กรองเฉพาะที่ยังไม่ได้ดาวน์โหลด (resume ได้)
        pending = [
            law for law in self.law_list
            if not self._already_downloaded(law['sysid'])
        ]

        self.logger.info(
            f"📋 รอดาวน์โหลด: {len(pending)} / {len(self.law_list)} กฎหมาย"
        )

        for law in pending:
            yield scrapy.Request(
                url=law['download_url'],
                callback=self.parse_law,
                meta={
                    'sysid': law['sysid'],
                    'title': law['title'],
                    'law_group': law['law_group'],
                    'law_type': law['law_type'],
                    # เปลี่ยน encoding เพราะเว็บกฤษฎีกาใช้ TIS-620
                    'encoding': 'tis-620',
                },
                encoding='tis-620',
            )

    def parse_law(self, response):
        """แยกเนื้อหากฎหมายจาก HTML"""
        sysid = response.meta['sysid']
        title = response.meta['title']
        law_group = response.meta['law_group']
        law_type = response.meta['law_type']

        # แก้ encoding จาก TIS-620 → UTF-8
        try:
            text = response.body.decode('tis-620', errors='replace')
        except Exception:
            text = response.text

        # ดึงเฉพาะ text (ตัด HTML tags ออก)
        from scrapy import Selector
        sel = Selector(text=text)

        # เนื้อหากฎหมายส่วนใหญ่อยู่ใน body
        law_text = ' '.join(sel.css('body *::text').getall()).strip()
        law_text = ' '.join(law_text.split())  # normalize whitespace

        if not law_text:
            self.logger.warning(f"⚠️ ไม่พบเนื้อหา: sysid={sysid}")
            return

        # บันทึก item
        item = {
            'sysid': sysid,
            'title': title,
            'law_group': law_group,
            'law_type': law_type,
            'url': response.url,
            'text': law_text,
            'char_count': len(law_text),
            'scraped_at': time.strftime('%Y-%m-%d %H:%M:%S'),
        }

        # บันทึกเป็นไฟล์ txt แยกรายกฎหมาย
        self._save_law_file(sysid, title, law_group, law_text)

        self.logger.info(
            f"✅ [{law_group}] {title[:50]}... ({len(law_text):,} chars)"
        )

        yield item

    def _save_law_file(self, sysid: int, title: str, law_group: str, text: str):
        """บันทึกกฎหมายเป็นไฟล์ txt"""
        # สร้างโฟลเดอร์ตามหมวดหมู่
        safe_group = law_group.replace('/', '_').replace(' ', '_')
        group_dir = os.path.join(self.output_dir, safe_group)
        Path(group_dir).mkdir(parents=True, exist_ok=True)

        filepath = os.path.join(group_dir, f"{sysid}.txt")
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(f"# {title}\n")
            f.write(f"# sysid: {sysid}\n")
            f.write(f"# หมวด: {law_group}\n")
            f.write(f"# ดาวน์โหลด: {time.strftime('%Y-%m-%d')}\n\n")
            f.write(text)

    def _already_downloaded(self, sysid: int) -> bool:
        """ตรวจว่าดาวน์โหลดแล้วหรือยัง (resume support)"""
        for root, dirs, files in os.walk(self.output_dir):
            if f"{sysid}.txt" in files:
                return True
        return False
