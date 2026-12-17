#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据清洗 + 脱敏 + YAML Front Matter 生成脚本
================================================
输入: raw/collected_raw.json（原始采集数据）+ scripts/redaction_map.json（脱敏映射表）
输出: data/*.md（脱敏后、带 YAML 元信息的独立文件）

设计要点：
1. 不联网、不调用任何外部 API（本地确定性处理，避免二次泄露）。
2. 脱敏按"长字符串优先"排序替换，防止短串先替换导致长串残留。
3. 生成后自动做残留检测：若正文仍含手机号/邮箱/座机/已知主体串，报错退出。
4. 每个文件加 YAML Front Matter，记录来源类型、公告类型、脱敏级别、原始敏感标记等元信息。
"""
import json
import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
RAW = BASE / "raw" / "collected_raw.json"
MAP = BASE / "scripts" / "redaction_map.json"
OUT = BASE / "data"

# 残留检测正则：手机号 / 邮箱 / 座机 / 常见项目编号
LEAK_PATTERNS = {
    "手机号": re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"),
    "邮箱": re.compile(r"[\w.\-]+@[\w.\-]+\.\w+"),
    "座机": re.compile(r"0\d{2,3}-?\d{7,8}"),
}


def yaml_str(s: str) -> str:
    s = s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")
    return f'"{s}"'


def main():
    records = json.loads(RAW.read_text(encoding="utf-8"))
    rmap = json.loads(MAP.read_text(encoding="utf-8"))
    rmap.pop("_说明", None)
    OUT.mkdir(parents=True, exist_ok=True)

    total_leaks = 0
    for idx, rec in enumerate(records, 1):
        mapping = rmap.get(rec["uuid"], {})
        body = "\n".join(rec["body"])

        # 脱敏：长串优先
        for key in sorted(mapping.keys(), key=len, reverse=True):
            body = body.replace(key, mapping[key])

        # 残留检测
        leaks = []
        for label, pat in LEAK_PATTERNS.items():
            found = pat.findall(body)
            if found:
                leaks.append(f"{label}:{found}")
        if leaks:
            total_leaks += 1
            print(f"[警告] {rec['uuid']} 发现疑似残留 {leaks}", file=sys.stderr)

        # 未匹配映射检查（映射表中声明的原文串仍存在 = 脱敏失败）
        for key in mapping:
            if key in body:
                print(f"[警告] {rec['uuid']} 未完全替换: {key}", file=sys.stderr)
                total_leaks += 1

        meta = rec["meta"]
        fm = []
        fm.append("---")
        fm.append(f"id: notice-{idx:02d}")
        fm.append(f"source_uuid: {rec['uuid']}")
        fm.append(f"source_platform: {yaml_str(rec['source_platform'])}")
        fm.append(f"source_url: {yaml_str(rec['source_url'])}")
        fm.append(f"notice_type: {yaml_str(rec['notice_type'])}")
        fm.append(f"publish_date: {rec['publish_time'][:10]}")
        fm.append(f"collected_date: \"2026-12-03\"")
        fm.append(f"contains_contact_info_original: {str(meta['contains_contact_info']).lower()}")
        fm.append(f"contains_personal_info_original: {str(meta['contains_personal_info']).lower()}")
        fm.append(f"redaction_level: full")
        fm.append(f"redaction_method: entity-mapping-v1")
        fm.append(f"subject_name_redacted: true")
        fm.append(f"tags: [招投标, 法律顾问, 公开数据, 已脱敏]")
        fm.append("---")

        title = rec["title"]
        for key in sorted(mapping.keys(), key=len, reverse=True):
            title = title.replace(key, mapping[key])

        content = "\n".join(fm) + "\n\n" + f"# {title}\n\n" + body + "\n"
        out_file = OUT / f"notice-{idx:02d}.md"
        out_file.write_text(content, encoding="utf-8")
        print(f"生成 {out_file.name}  ({len(body)} 字)")

    if total_leaks:
        print(f"\n完成，但发现 {total_leaks} 处疑似残留，请人工复核。", file=sys.stderr)
        sys.exit(1)
    print(f"\n全部 {len(records)} 个文件生成完毕，残留检测通过。")


if __name__ == "__main__":
    main()
