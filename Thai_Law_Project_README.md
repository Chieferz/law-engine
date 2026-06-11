# Thai Law Search Engine Project
## ระบบค้นหากฎหมายและคำพิพากษาไทย

---

## 📁 โครงสร้างโปรเจกต์

```
thai_law_project/
├── data/                          # ข้อมูลดิบจาก PyThaiNLP/thai-law
│   ├── law_groups.csv             # หมวดหมู่กฎหมาย 43 หมวด
│   ├── law_url_df.csv             # URL กฎหมาย 2,215 ฉบับ
│   └── law_item_urls.csv          # URL มาตราย่อย 26,777 มาตรา
│
├── output/                        # ข้อมูลที่ประมวลผลแล้ว
│   ├── law_index.json             # ดัชนีกฎหมาย 591 ฉบับที่เกี่ยวข้อง
│   ├── relevant_laws.csv          # กฎหมายที่กรองแล้ว (CSV)
│   ├── defamation_cases_tscc.csv  # ⭐ คดีหมิ่นประมาท 292 คดี
│   ├── defamation_laws.csv        # มาตรา 326/328/329/330
│   └── tscc/                      # TSCC Dataset (คดีฎีกา 1,207 คดี)
│       ├── tscc_v0.1-judgement.csv
│       └── tscc_v0.1-law.csv
│
├── processors/
│   └── law_data_processor.py      # ประมวลผลข้อมูลกฎหมาย
│
└── scrapers/
    └── spiders/
        ├── krisdika_spider.py     # ดาวน์โหลดกฎหมายจาก krisdika.go.th
        └── deka_spider.py         # (โครงสร้าง) สำหรับ deka.supremecourt.or.th
```

---

## 🗃️ แหล่งข้อมูล

| แหล่ง | เนื้อหา | สถานะ | License |
|---|---|---|---|
| PyThaiNLP/thai-law | กฎหมาย 2,215 ฉบับ จากกฤษฎีกา | ✅ พร้อมใช้ | Public Domain |
| KevinMercury/tscc-dataset | ฎีกาอาญา 1,207 คดี | ✅ พร้อมใช้ | Academic |
| krisdika.go.th | เนื้อหากฎหมาย (HTML) | 🔄 Scrapy Spider | Public Domain |
| deka.supremecourt.or.th | คำพิพากษาศาลฎีกา | ⚠️ robots.txt | ต้องขออนุญาต |

---

## ⭐ ข้อมูลสำคัญสำหรับคดีหมิ่นประมาท

### สถิติ TSCC — คดีหมิ่นประมาท (292 คดี)
- **ยกฟ้อง 199 คดี (68.2%)** ← ข่าวดีสำหรับฝ่ายจำเลย
- **ผิด 93 คดี (31.8%)**

### มาตราที่ใช้บ่อยที่สุดในคดีหมิ่นประมาท
1. **มาตรา 329** (108 คดี) — ข้อยกเว้น fair comment ✓
2. **มาตรา 326** (144 คดี) — ฐานความผิดหลัก
3. **มาตรา 328** (108 คดี) — หมิ่นประมาทด้วยการโฆษณา
4. **มาตรา 330** (14 คดี) — พิสูจน์ความจริง

---

## 🚀 วิธีรัน

### 1. ประมวลผลข้อมูลกฎหมาย
```bash
cd /home/claude/thai_law_project
python3 processors/law_data_processor.py
```

### 2. รัน Scrapy spider ดาวน์โหลดกฎหมายจากกฤษฎีกา
```bash
cd /home/claude/thai_law_project/scrapers
scrapy runspider spiders/krisdika_spider.py \
  -o ../output/laws_scraped.jsonl \
  --loglevel=INFO
```
> ⚠️ ใช้เวลาประมาณ 30-60 นาทีสำหรับ 591 กฎหมาย (delay 2 วินาที/request)

### 3. โหลด TSCC Dataset วิเคราะห์คดีหมิ่นประมาท
```python
import pandas as pd
df = pd.read_csv('output/defamation_cases_tscc.csv')
# กรองเฉพาะคดีที่ยกฟ้อง
acquitted = df[df['isguilty'] == 0]
```

---

## ⚠️ หมายเหตุ deka.supremecourt.or.th

เว็บไซต์ศาลฎีกา **มี robots.txt ไม่อนุญาต** ให้ scrape

ทางเลือก:
1. ใช้ TSCC dataset ที่ดาวน์โหลดแล้ว (292 คดีหมิ่นประมาท)
2. ค้นหาด้วยตนเองที่ https://deka.supremecourt.or.th แล้ว copy ข้อมูล
3. ขอ API access จากศาลฎีกาเป็นทางการ

---

## 🔮 ขั้นตอนต่อไป

- [ ] รัน krisdika_spider.py ดาวน์โหลดเนื้อหากฎหมาย
- [ ] ติดตั้ง PyThaiNLP tokenizer สำหรับ Thai NLP
- [ ] สร้าง Vector Database (Qdrant/ChromaDB)
- [ ] Hybrid Search: BM25 keyword + Semantic embedding
- [ ] สร้าง Web UI สำหรับค้นหา
