"""Short-drama community kit. Reads only specified source files; no model or network."""
from argparse import ArgumentParser
from pathlib import Path
import json
import re
import sys

ROOT = Path(__file__).resolve().parent
BEAT = ("ep", "title", "want", "turn", "kind", "hook", "next")
BRIEF = ("title", "format", "logline", "roles", "locations", "throughline", "constraints")


def require(test, why):
    if not test:
        raise ValueError(why)


def prose(v):
    return isinstance(v, str) and v.strip() and v.strip() not in ("待填", "TODO", "…", "...")


def unique_pairs(kv):
    row = {}
    for k, v in kv:
        require(k not in row, f"JSON 字段重复：{k}")
        row[k] = v
    return row


def read(path):
    require(not path.is_symlink() and path.is_file(), f"需要普通文件：{path.name}")
    require(path.stat().st_size <= 2_000_000, f"超过 2 MB：{path.name}")
    return path.read_text(encoding="utf-8-sig")


def data(path):
    try:
        return json.loads(read(path), object_pairs_hook=unique_pairs)
    except ValueError as e:
        raise ValueError(f"{path.name}: {e}") from e


def config(path):
    r = data(path)
    require(isinstance(r, dict), "rules.json 需要对象")
    for k in ("outline_episodes", "script_episodes", "max_line_characters"):
        require(type(r.get(k)) is int and 1 <= r[k] <= 1000, f"规则 {k} 需要正整数（1–1000）")
    require(r["script_episodes"] <= r["outline_episodes"], "正文集数不能多于集纲")
    require(isinstance(r.get("review_phrases"), list) and all(prose(x) for x in r["review_phrases"]),
            "review_phrases 需要短语列表")
    return r


def validate_brief(b):
    require(isinstance(b, dict) and all(k in b for k in BRIEF), "brief.json 缺字段，参照示例")
    for k in ("title", "format", "logline", "throughline"):
        require(prose(b[k]), f"brief.json 待填：{k}")
    require(isinstance(b["roles"], dict) and b["roles"] and
            all(prose(k) and prose(v) for k, v in b["roles"].items()), "brief.json 需要角色和说明")
    for k in ("locations", "constraints"):
        require(isinstance(b[k], list) and b[k] and all(prose(x) for x in b[k]), f"brief.json 待填：{k}")


def validate_beats(episodes, rules):
    require(isinstance(episodes, list) and len(episodes) == rules["outline_episodes"], "beats.json 集纲数量不符")
    problems, notes = [], []
    for n, e in enumerate(episodes, 1):
        require(isinstance(e, dict) and type(e.get("ep")) is int and e["ep"] == n,
                f"beats.json 第 {n} 行记录集号不连续")
        for k in BEAT[1:]:
            require(prose(e.get(k)), f"第{n}集 集纲缺 {k}")
        if n > 1 and episodes[n-2]["kind"].strip() == e["kind"].strip():
            notes.append(f"第{n}集 与上一集卡点同类：{e['kind']}，换动作或说明递进")
        if any(e["hook"].strip() == old["hook"].strip() for old in episodes[:n-1]):
            problems.append(f"第{n}集 与前文尾钩完全重复")

    return problems, notes


def audit(folder, rules):
    b = data(folder / "brief.json")
    episodes = data(folder / "beats.json")
    script = read(folder / "script.md")
    validate_brief(b)
    problems, notes = validate_beats(episodes, rules)
    return audit_script(b, episodes, script, rules, problems, notes)


def audit_script(b, episodes, script, rules, problems=None, notes=None):
    problems = [] if problems is None else problems
    notes = [] if notes is None else notes
    current = part = count = total = 0
    has_action = has_dialogue = False
    seen = set()
    label = "正文开头"
    def end_scene():
        if part and not has_action:
            problems.append(f"{label} 缺可拍动作（△）")
        if part and not has_dialogue:
            notes.append(f"{label} 无对白，请确认是有意设计的默场")
    for i, raw in enumerate(script.splitlines(), 1):
        t = raw.strip()
        if not t:
            continue
        if t.startswith("# "):
            require(not current and t[2:].strip() == b["title"] and not seen, f"script.md L{i} 剧名不符或重复")
            seen.add("title")
            continue
        ep = re.fullmatch(r"## (\d{1,4})\s+(.+)", t)
        sc = re.fullmatch(r"### (\d{1,4})-(\d{1,4})\s+(.+)", t)
        if ep:
            end_scene()
            require(not current or part, f"第{current}集 没有场次")
            current += 1
            part = 0
            require(current == int(ep[1]) and current <= rules["script_episodes"], f"script.md L{i} 集号不连续或超出范围")
            require(episodes[current-1]["title"] == ep[2].strip(), f"script.md L{i} 题目与集纲不符")
            continue
        if sc:
            end_scene()
            require(current and current == int(sc[1]) and part + 1 == int(sc[2]), f"script.md L{i} 场号不连续或跨集")
            part += 1
            count += 1
            label = f"第{current}集第{part}场"
            has_action = has_dialogue = False
            if sc[3].split("｜")[0].strip() not in b["locations"]:
                notes.append(f"{label} L{i} 新地点需核对成本")
            continue
        require(current and part, f"script.md L{i} 正文必须写在场次下")
        where = f"{label} L{i}"
        if t.startswith("△") and prose(t[1:]):
            has_action = True
            continue
        d = re.fullmatch(r"([^：（）]+)（([^（）]+)）：(.+)", t)
        if not d or not prose(d[2]) or not prose(d[3]):
            problems.append(f"{where} 需要 △ 动作 或 角色（表演）：台词")
            continue
        has_dialogue = True
        total += 1
        if d[1] not in b["roles"]:
            problems.append(f"{where} 未登记说话人：{d[1]}")
        size = len(re.sub(r"[\s，。！？、…；：,.!?“”]", "", d[3]))
        if size > rules["max_line_characters"]:
            notes.append(f"{where} 台词约 {size} 字，试着拆给对手一个反应")
        for phrase in rules["review_phrases"]:
            if phrase in d[3]:
                notes.append(f"{where} 出现「{phrase}」，能否换成动作？")
    end_scene()
    require(seen and current == rules["script_episodes"] and part, "script.md 缺剧名、正文集数不足或末集无场次")
    return b, episodes, script, count, total, problems, notes


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"


def new_dir(path, files):
    path.mkdir(parents=True, exist_ok=False)
    for name, contents in files.items():
        with (path / name).open("x", encoding="utf-8", newline="\n") as f:
            f.write(contents.rstrip() + "\n")


def template(out, rules):
    b = dict.fromkeys(BRIEF, "")
    b.update(roles={"主角": ""}, locations=[""], constraints=[""])
    beats = [dict.fromkeys(BEAT, "") for _ in range(rules["outline_episodes"])]
    body = "# 剧名\n"
    for n, row in enumerate(beats, 1):
        row["ep"] = n
        if n <= rules["script_episodes"]:
            body += f"\n## {n:02} 分集名\n\n### {n:02}-1 地点｜日 内\n\n△ 待填\n\n主角（待填）：待填\n"
    new_dir(out, {"brief.json": dump(b), "beats.json": dump(beats), "script.md": body})


def make_handout(b, beats, script, report):
    lines = [f"# {b['title']} · 策划与分集手册", b["format"], b["logline"], b["throughline"],
             "## 人物", "\n".join(f"- {k}：{v}" for k, v in b["roles"].items()),
             "## 场景", " / ".join(b["locations"]), "## 制作边界", "\n".join("- "+c for c in b["constraints"])]
    for e in beats:
        lines.extend([f"## {e['ep']:02} {e['title']} · {e['kind']}", f"想要：{e['want']}",
                      f"变化：{e['turn']}", f"卡点：{e['hook']}", f"接续：{e['next']}"])
    return {"outline.md": "\n\n".join(lines), "script.md": script, "review.md": report}


def main(argv=None):
    p = ArgumentParser(description="离线短剧结构审读；不联网，不代替编辑。")
    p.add_argument("mode", choices=["init", "check", "demo"])
    p.add_argument("folder", type=Path, nargs="?")
    p.add_argument("--out", type=Path, help="不存在的审稿包目录（check/demo）")
    p.add_argument("--rules", type=Path, default=ROOT / "rules.json")
    p.add_argument("--strict", action="store_true", help="编辑提醒也阻止输出")
    a = p.parse_args(argv)
    if (a.mode == "demo") != (a.folder is None) or (a.mode == "init" and (a.out or a.strict)):
        p.error("init 和 check 需要目录；demo 不带源目录；init 不接受 --out 或 --strict")
    try:
        r = config(a.rules)
        if a.mode == "init":
            template(a.folder, r)
            print("已生成空白模板，请先填写简报。")
            return 0
        b, beats, script, scenes, lines, errors, notes = audit(a.folder or ROOT / "example", r)
        summary = f"{b['title']}｜集纲 {len(beats)} · 正文 {r['script_episodes']} · {scenes} 场 · {lines} 句对白"
        report = "\n".join([f"# {summary}", "", f"结构错误 {len(errors)} · 编辑提醒 {len(notes)}",
                            *["- 错误：" + x for x in errors], *["- 提醒：" + x for x in notes],
                            "", "结构检查不代表过稿。请再核对开场、动作因果、人物口气和下一集兑现。"])
        print(report)
        if errors or (notes and a.strict):
            return 1
        if a.out:
            new_dir(a.out, make_handout(b, beats, script, report))
            print("审稿包已生成：outline.md / script.md / review.md")
        return 0
    except (ValueError, OSError, RecursionError) as e:
        print(f"无法完成：{e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    for target in (sys.stdout, sys.stderr):
        if hasattr(target, "reconfigure"):
            target.reconfigure(errors="replace")
    raise SystemExit(main())
