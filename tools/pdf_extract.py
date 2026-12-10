# -*- coding: utf-8 -*-
"""
PDF → OCR → 题目结构化 Pipeline

用法:
  python pdf_extract.py --pdf tem4/tem4_russian_2024_full.pdf --pages "8-14" --section grammar --year 2024
  python pdf_extract.py --pdf tem4/tem4_russian_2024_full.pdf --compare data/questions/2024.json

输出:
  _ocr_out/{year}_{section}_raw.txt       # OCR 原始文本（按行）
  _ocr_out/{year}_{section}_parsed.json   # 结构化题目（待人工校对）
  _ocr_out/{year}_{section}_diff.txt      # 对比差异（--compare 时）
"""
import sys, os, re, json, argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / '_deps'))

import pymupdf
from rapidocr_onnxruntime import RapidOCR
import numpy as np


class PDFQuestionExtractor:
    def __init__(self, ocr_lang='ru'):
        self.ocr = RapidOCR(lang_type=ocr_lang)

    def ocr_pages(self, pdf_path, page_numbers, dpi_scale=2):
        """OCR 指定页码（1-based），返回每页 [[bbox, text, conf], ...]"""
        doc = pymupdf.open(pdf_path)
        all_lines = []
        for pn in page_numbers:
            if pn < 1 or pn > len(doc):
                continue
            page = doc[pn - 1]
            mat = pymupdf.Matrix(dpi_scale, dpi_scale)
            pix = page.get_pixmap(matrix=mat)
            arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
            result, _ = self.ocr(arr)
            if result:
                for line in result:
                    bbox, text, conf = line
                    cy = (bbox[0][1] + bbox[2][1]) / 2  # 中心 y
                    cx = (bbox[0][0] + bbox[1][0]) / 2  # 中心 x
                    all_lines.append({
                        'page': pn, 'y': cy, 'x': cx,
                        'text': text.strip(), 'conf': float(conf)
                    })
        doc.close()
        # 按 page + y 排序
        all_lines.sort(key=lambda l: (l['page'], l['y']))
        return all_lines

    def group_paragraphs(self, lines, y_tolerance=25):
        """按 y 坐标聚类成段落"""
        if not lines:
            return []
        lines = sorted(lines, key=lambda l: (l['page'], l['y']))
        groups = []
        cur = [lines[0]]
        for line in lines[1:]:
            if (line['page'] == cur[-1]['page'] and
                abs(line['y'] - cur[-1]['y']) < y_tolerance):
                cur.append(line)
            else:
                groups.append(cur)
                cur = [line]
        groups.append(cur)
        # 每段按 x 排序（一行里多个元素）然后拼接
        paragraphs = []
        for g in groups:
            g_sorted = sorted(g, key=lambda l: l['x'])
            text = ' '.join(l['text'] for l in g_sorted)
            paragraphs.append({
                'page': g[0]['page'], 'y': g[0]['y'],
                'text': text,
                'lines': g_sorted
            })
        return paragraphs

    def parse_questions(self, paragraphs, year, section):
        """从段落识别题目结构"""
        # 题号模式: "16." "17)" "18 " 等开头是数字 + 分隔符
        q_num_re = re.compile(r'^\s*(\d{1,2})[\.\)、\s]+(.+)')
        # 选项模式: 一行里可能有多个 A)xxx B)xxx C)xxx D)xxx
        opt_multi_re = re.compile(r'([A-DА-Г])[)\）]\s*(.*?)(?=\s*[A-DА-Г][)\）]|$)')
        text_re = re.compile(r'^\s*(Текст\s*\d+|ЧТЕНИЕ|ГРАММАТИКА|ЛЕКСИКА|СТРАНОВЕДЕНИЕ|АУДИРОВАНИЕ|ЗАПОЛНЕНИЕ|ПЕРЕВОД|СОЧИНЕНИЕ)')

        questions = []
        cur_q = None
        cur_opts = []
        passage_lines = []
        in_passage = False

        for p in paragraphs:
            t = p['text']

            # section / passage 标记
            if text_re.match(t):
                # 如果之前有 passage 积累，先存
                if passage_lines:
                    passage_text = '\n'.join(l['text'] for l in passage_lines)
                    if cur_q is None:
                        # 这是 passage 前置（阅读 section）
                        cur_q = {'_passage': passage_text, '_passagePage': p['page']}
                in_passage = True
                passage_lines = []
                # 检查是不是 Текст N
                tm = re.match(r'Текст\s*(\d+)', t, re.IGNORECASE)
                if tm:
                    if cur_q is None:
                        cur_q = {'_passageNum': int(tm.group(1)), '_passageLines': []}
                    else:
                        cur_q.setdefault('_passageNum', int(tm.group(1)))
                continue

            # 选项（一行内可能多个）
            if cur_q is not None:
                found_opts = opt_multi_re.findall(t)
                if found_opts:
                    for letter, text in found_opts:
                        cur_opts.append({'letter': letter.upper(), 'text': text.strip()})
                    continue

            # 新题号
            qm = q_num_re.match(t)
            if qm:
                # 存上一题
                if cur_q is not None and 'index' in cur_q:
                    cur_q['options'] = cur_opts
                    questions.append(cur_q)
                # 新题
                idx = int(qm.group(1))
                stem = qm.group(2)
                cur_q = {'year': year, 'section': section, 'index': idx,
                         'stem': stem, '_page': p['page']}
                cur_opts = []
                in_passage = False
                passage_lines = []
                continue

            # 如果在 passage 区域且没有题，累积 passage
            if in_passage and cur_q is None:
                passage_lines.append(p)
                continue

            # 题号后继续的 stem 行
            if cur_q is not None and not cur_opts and t and len(t) > 3:
                cur_q['stem'] += ' ' + t

        # 最后一题
        if cur_q is not None and 'index' in cur_q:
            cur_q['options'] = cur_opts
            questions.append(cur_q)

        return questions

    def extract_and_parse(self, pdf_path, pages, year, section, out_dir='_ocr_out'):
        """完整流程：OCR → 分组 → 结构化 → 写文件"""
        out_path = Path(out_dir)
        out_path.mkdir(exist_ok=True)

        print(f"[1/3] OCR {pdf_path} 页 {pages} ...")
        page_list = self._parse_page_range(pages)
        lines = self.ocr_pages(pdf_path, page_list)
        print(f"  OCR 共 {len(lines)} 行")

        print(f"[2/3] 分组 → 结构化 ...")
        paragraphs = self.group_paragraphs(lines)
        raw_txt = '\n'.join(f"[P{p['page']:02d} y{p['y']:6.0f}] {p['text']}" for p in paragraphs)
        questions = self.parse_questions(paragraphs, year, section)
        print(f"  识别到 {len(questions)} 道题")

        print(f"[3/3] 写输出 ...")
        raw_file = out_path / f"{year}_{section}_raw.txt"
        json_file = out_path / f"{year}_{section}_parsed.json"
        raw_file.write_text(raw_txt, encoding='utf-8')
        with open(json_file, 'w', encoding='utf-8') as f:
            json.dump(questions, f, ensure_ascii=False, indent=2)

        print(f"  ✅ {raw_file}")
        print(f"  ✅ {json_file}")

        # 预览前 3 题
        print(f"\n=== 预览（前 3 题）===")
        for q in questions[:3]:
            print(f"\n{year}-{section}-{q['index']}")
            print(f"  stem: {q.get('stem', '')[:100]}")
            for opt in q.get('options', []):
                print(f"  {opt['letter']}) {opt['text'][:80]}")

        return questions

    def _parse_page_range(self, spec):
        """解析 '8-14' 或 '8,10,12' 或 '8'"""
        pages = []
        for part in spec.split(','):
            if '-' in part:
                a, b = part.split('-')
                pages.extend(range(int(a), int(b) + 1))
            else:
                pages.append(int(part))
        return sorted(set(pages))

    def compare_with_existing(self, ocr_questions, existing_json_path):
        """对比 OCR 结果和已有题目 JSON，输出差异"""
        with open(existing_json_path, 'r', encoding='utf-8-sig') as f:
            data = json.load(f)

        # 支持两种格式: [{...}] 或 {year, questions: [...]} 或 {grammar: [...], lexicon: [...]}
        if isinstance(data, dict):
            if 'questions' in data:
                existing = data['questions']
            else:
                existing = []
                for sec_qs in data.values():
                    if isinstance(sec_qs, list):
                        existing.extend(sec_qs)
        else:
            existing = data

        existing_map = {q['index']: q for q in existing
                       if isinstance(q, dict) and q.get('section') == self._sec}
        diffs = []
        matched = 0

        for oq in ocr_questions:
            idx = oq.get('index')
            if idx in existing_map:
                matched += 1
                eq = existing_map[idx]
                # 简化：只比 stem 的重叠度
                ocr_stem = oq.get('stem', '').lower()
                eq_stem = eq.get('stem', '').lower()
                # 计算字符重叠率
                common = sum(1 for c in ocr_stem if c in eq_stem)
                overlap = common / max(len(ocr_stem), len(eq_stem), 1)
                if overlap < 0.5:
                    diffs.append({
                        'index': idx,
                        'overlap': round(overlap, 2),
                        'ocr_stem': oq.get('stem', '')[:120],
                        'existing_stem': eq_stem[:120]
                    })
            else:
                diffs.append({'index': idx, 'overlap': 0, 'ocr_stem': oq.get('stem', '')[:120], 'existing_stem': '(不存在)'})

        print(f"\n=== 对比结果 ===")
        print(f"OCR 识别: {len(ocr_questions)} 题, 已有: {len(existing_map)} 题, 匹配: {matched}")
        print(f"差异: {len(diffs)} 题")
        for d in diffs[:10]:
            print(f"  Q{d['index']} (重叠 {d['overlap']}): OCR='{d['ocr_stem'][:60]}...' vs JSON='{d['existing_stem'][:60]}...'")

        return diffs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pdf', required=True)
    ap.add_argument('--pages', required=True, help="'8-14' or '8,10,12'")
    ap.add_argument('--section', required=True, help='grammar|lexicon|culture|reading')
    ap.add_argument('--year', type=int, required=True)
    ap.add_argument('--compare', help='对比已有 JSON 路径')
    ap.add_argument('--lang', default='ru')
    args = ap.parse_args()

    ex = PDFQuestionExtractor(ocr_lang=args.lang)
    qs = ex.extract_and_parse(args.pdf, args.pages, args.year, args.section)

    if args.compare:
        ex._sec = args.section
        ex.compare_with_existing(qs, args.compare)


if __name__ == '__main__':
    main()
