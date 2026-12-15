#!/usr/bin/env python
"""
批量合并 GPT 6.3 AI 候选解析 → data/analyses/

用法:
  python tools/merge_ai_candidates.py --dry-run   # 预览，不动文件
  python tools/merge_ai_candidates.py --apply     # 真写入（自动备份原文件）
  python tools/merge_ai_candidates.py --apply --state draft  # 写入但保留 draft 状态

合并策略:
  - 用 AI candidate 的内容覆盖 analysis
  - 保留 questionId 字段（兼容现有前端）
  - 默认 state 改 verified（抽样验证已通过）
  - 每份原文件写入前自动备份到 _backups_YYYYMMDD/
"""

import argparse, json, os, sys, shutil
from datetime import datetime

CAND_DIR = '_ai_candidates'
ANA_DIR = 'data/analyses'

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry-run', action='store_true', help='预览不写入')
    ap.add_argument('--apply', action='store_true', help='真写入')
    ap.add_argument('--state', default='verified', choices=['verified', 'draft'],
                    help='合并后的 state (默认 verified)')
    ap.add_argument('--only', nargs='*', help='只处理指定 qid (空格分隔)')
    args = ap.parse_args()

    if not (args.dry_run or args.apply):
        ap.error('必须指定 --dry-run 或 --apply')

    # 收集候选文件
    candidates = {}
    for fname in os.listdir(CAND_DIR):
        if not fname.endswith('.json') or not fname[0].isdigit():
            continue
        qid = fname[:-5]
        candidates[qid] = os.path.join(CAND_DIR, fname)

    # 收集目标文件
    analyses = {}
    for fname in os.listdir(ANA_DIR):
        if not fname.endswith('.json') or not fname[0].isdigit():
            continue
        qid = fname[:-5]
        analyses[qid] = os.path.join(ANA_DIR, fname)

    # 对齐
    common = sorted(set(candidates) & set(analyses))
    only_cand = sorted(set(candidates) - set(analyses))
    only_ana = sorted(set(analyses) - set(candidates))

    if args.only:
        common = [qid for qid in common if qid in args.only]

    print(f'=== 批量合并 AI 候选解析 ===')
    print(f'candidates: {len(candidates)} 题')
    print(f'analyses:   {len(analyses)} 题')
    print(f'待合并:     {len(common)} 题')
    if only_cand: print(f'仅候选有:   {len(only_cand)} 题 (跳过)')
    if only_ana:  print(f'仅核过有:   {len(only_ana)} 题 (跳过)')
    print(f'目标 state: {args.state}')
    print(f'模式:       {"DRY-RUN" if args.dry_run else "APPLY"}')
    print()

    # 备份目录
    backup_dir = None
    if args.apply:
        ts = datetime.now().strftime('%Y%m%d_%H%M%S')
        backup_dir = os.path.join('_backups', ts)
        os.makedirs(backup_dir, exist_ok=True)
        print(f'备份目录:   {backup_dir}')

    # 逐题合并
    ok = 0
    skip_nochange = 0
    errors = []

    for qid in common:
        try:
            cand = json.load(open(candidates[qid], encoding='utf-8-sig'))
            ana = json.load(open(analyses[qid], encoding='utf-8-sig'))

            # 构造新 analysis：以 candidate 内容为基础
            merged = {}
            for k in ['originalMeaning', 'correctReason', 'distractorReasons',
                      'grammarPoints', 'notes', 'id']:
                if k in cand:
                    merged[k] = cand[k]
            # questionId 优先保留 analysis 里的（兼容前端）
            merged['questionId'] = ana.get('questionId', cand.get('id', qid))
            merged['state'] = args.state

            # 检查是否有变化
            old_sig = json.dumps({k: v for k, v in ana.items() if k != 'state'}, ensure_ascii=False, sort_keys=True)
            new_sig = json.dumps({k: v for k, v in merged.items() if k != 'state'}, ensure_ascii=False, sort_keys=True)
            if old_sig == new_sig and ana.get('state') == args.state:
                skip_nochange += 1
                continue

            if args.dry_run:
                # 只显示差异摘要
                old_len = len(ana.get('correctReason', ''))
                new_len = len(merged.get('correctReason', ''))
                print(f'  [DRY] {qid}  state: {ana.get("state")}→{args.state}  reason: {old_len}→{new_len}字')
            else:
                # 先备份原文件
                bak = os.path.join(backup_dir, qid + '.json')
                shutil.copy2(analyses[qid], bak)
                # 写入
                with open(analyses[qid], 'w', encoding='utf-8') as f:
                    json.dump(merged, f, ensure_ascii=False, indent=2)
                print(f'  [OK] {qid}')
                ok += 1

        except Exception as e:
            errors.append((qid, str(e)))
            print(f'  [ERR] {qid}: {e}')

    print()
    print(f'=== 结果 ===')
    if args.dry_run:
        print(f'DRY-RUN: 将写入 {ok + skip_nochange} 题 (跳过无变化 {skip_nochange})')
        print(f'执行 --apply 即生效')
    else:
        print(f'成功写入: {ok} 题')
        print(f'无变化跳过: {skip_nochange} 题')
        print(f'错误: {len(errors)} 题')
        print(f'备份在: {backup_dir}')
    if errors:
        print()
        print('错误列表:')
        for qid, e in errors[:10]:
            print(f'  {qid}: {e}')

if __name__ == '__main__':
    main()
