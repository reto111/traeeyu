"""AI 批量解析脚本。

遍历所有年份，找出 empty 或 draft 状态的题目，逐道调 server 的 /api/ai/analyze。
结果输出到 _ai_batch_out/bundle_{timestamp}.json，格式与 apply-admin-export.ps1 兼容。

用法:
    python batch_ai.py              # 跑所有 empty 题（默认）
    python batch_ai.py --all        # 跑所有题（包括已 verified）
    python batch_ai.py --dry-run    # 只扫描，不调用 API
    python batch_ai.py --limit 3    # 最多跑 3 道（测试）
    python batch_ai.py --resume     # 从上次中断处继续
"""
import argparse, json, os, sys, time, urllib.request, urllib.error
from datetime import datetime
from pathlib import Path

ROOT = Path(r'e:\AIEYU')
QDIR = ROOT / 'data' / 'questions'
ADIR = ROOT / 'data' / 'analyses'
PDIR = ROOT / 'data' / 'passages'
OUTDIR = ROOT / '_ai_batch_out'
OUTDIR.mkdir(exist_ok=True)
CANDIR = ROOT / '_ai_candidates'
CANDIR.mkdir(exist_ok=True)

SERVER = 'http://localhost:8787'

def load_questions():
    """返回 [(qdict, year), ...] 全库题目"""
    out = []
    for qf in sorted(QDIR.glob('*.json')):
        data = json.loads(qf.read_text(encoding='utf-8-sig'))
        year = data.get('year', qf.stem)
        for q in data['questions']:
            out.append((q, year))
    return out

def load_passage_for(q, year):
    """优先用题目自带的 passageId，其次按题号推算"""
    pid = q.get('passageId')
    pf = PDIR / f'{year}.json'
    if not pf.exists():
        return None
    passages = json.loads(pf.read_text(encoding='utf-8-sig'))

    # 1. 优先：题目自带的 passageId
    if pid and pid in passages:
        p = passages[pid]
        if isinstance(p, dict):
            return p.get('text', str(p))
        return str(p)

    # 2. 回退：按题号推算
    qid = q['id']
    if qid.endswith('-reading'):
        num = int(qid.split('-')[-1])
        text_idx = (num - 71) // 5 + 1
        key = f'{year}-reading-text-{text_idx}'
        if key in passages:
            p = passages[key]
            if isinstance(p, dict):
                return p.get('text', str(p))
            return str(p)

    return None

def has_analysis(qid):
    af = ADIR / f'{qid}.json'
    if not af.exists():
        return False
    a = json.loads(af.read_text(encoding='utf-8-sig'))
    return a.get('state') == 'verified'

def call_ai(q):
    """调 server /api/ai/analyze，返回 analysis dict 或 raise"""
    payload = json.dumps({'question': q}, ensure_ascii=False).encode('utf-8')
    req = urllib.request.Request(
        f'{SERVER}/api/ai/analyze',
        data=payload,
        headers={'Content-Type': 'application/json'},
        method='POST',
    )
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=180) as resp:
        result = json.loads(resp.read().decode('utf-8'))
    elapsed = round(time.time() - t0, 2)
    return result['analysis'], elapsed

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--all', action='store_true', help='跑所有题（包括 verified）')
    ap.add_argument('--dry-run', action='store_true', help='只扫描不调用 API')
    ap.add_argument('--limit', type=int, default=0, help='最多跑 N 道')
    ap.add_argument('--resume', action='store_true', help='跳过已在输出 bundle 里的题')
    ap.add_argument('--sleep', type=float, default=2.0, help='两题之间等待秒数')
    ap.add_argument('--candidates', action='store_true', help='同时写入候选层 _ai_candidates/{qid}.json，保留原文件不动')
    args = ap.parse_args()

    # 1. 收集目标
    all_qs = load_questions()
    targets = []
    for q, year in all_qs:
        aid = q['id']
        if args.all:
            targets.append((q, year))
        else:
            # 只跑 empty 和 draft
            af = ADIR / f'{aid}.json'
            if not af.exists():
                targets.append((q, year))
            else:
                a = json.loads(af.read_text(encoding='utf-8-sig'))
                if a.get('state') != 'verified':
                    targets.append((q, year))

    print(f'全库题目: {len(all_qs)}')
    print(f'目标题数: {len(targets)} (all={args.all})')

    if args.limit and args.limit < len(targets):
        targets = targets[:args.limit]
        print(f'limit 限制后: {len(targets)}')

    if args.dry_run:
        for q, year in targets[:10]:
            print(f'  {q["id"]}  {q["section"]}  ans={q["answer"]}')
        if len(targets) > 10:
            print(f'  ... 还有 {len(targets)-10} 道')
        return

    # 2. resume 模式：读已有输出
    done_ids = set()
    out_path = OUTDIR / f'bundle_{datetime.now():%Y%m%d_%H%M%S}.json'
    if args.resume:
        existing = sorted(OUTDIR.glob('bundle_*.json'), key=lambda p: p.stat().st_mtime)
        if existing:
            out_path = existing[-1]
            old_bundle = json.loads(out_path.read_text(encoding='utf-8'))
            # bundle 格式是扁平 key 结构（{id: analysis, _meta: ...}），过滤 _ 开头的元数据键
            done_ids = {k for k in old_bundle.keys() if not k.startswith('_')}
            print(f'resume: 已完成 {len(done_ids)} 道，继续跑剩余')

    # 用 id 做 key，与 apply-admin-export.ps1 兼容
    bundle = {'_generated_at': datetime.now().isoformat(), '_model': 'kimi-k3.1-pro'}
    if args.resume and done_ids:
        old_bundle = json.loads(out_path.read_text(encoding='utf-8'))
        bundle = dict(old_bundle)
        # 清理旧 items 数组（如果有）
        if 'items' in bundle:
            del bundle['items']

    ok = fail = skip = 0
    t0 = time.time()

    for i, (q, year) in enumerate(targets):
        aid = q['id']
        if aid in done_ids:
            skip += 1
            continue

        # 构造传给 AI 的 question dict（附加 passage）
        q_for_ai = dict(q)
        passage = load_passage_for(q, year)
        if passage:
            q_for_ai['passage'] = passage

        print(f'[{ok+fail+skip+1}/{len(targets)}] {aid} ({q["section"]}) ... ', end='', flush=True)

        try:
            analysis, elapsed = call_ai(q_for_ai)
            bundle[aid] = analysis
            # 候选层：保留原文件，AI 输出单独存
            if args.candidates:
                cand_path = CANDIR / f'{aid}.json'
                cand_path.write_text(
                    json.dumps(analysis, ensure_ascii=False, indent=4), encoding='utf-8'
                )
            ok += 1
            print(f'OK ({elapsed}s, draft)')
        except urllib.error.HTTPError as e:
            body = e.read().decode('utf-8', errors='replace')[:200]
            print(f'FAIL HTTP {e.code}: {body}')
            fail += 1
        except Exception as e:
            print(f'FAIL: {e}')
            fail += 1

        # 每道都写一次，中断也不丢
        out_path.write_text(json.dumps(bundle, ensure_ascii=False, indent=2), encoding='utf-8')

        if args.sleep and i < len(targets) - 1:
            time.sleep(args.sleep)

    total = round(time.time() - t0, 1)
    print(f'\n=== 完成 ===')
    print(f'OK: {ok}  FAIL: {fail}  SKIP(resume): {skip}')
    print(f'总耗时: {total}s  输出: {out_path}')

if __name__ == '__main__':
    main()
