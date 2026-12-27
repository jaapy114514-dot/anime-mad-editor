"""Read-only MAD editing diagnostics and offline lookup for Motion Prompt."""
import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

REF = Path(__file__).resolve().parents[1] / "references"
INDEX = REF / "kb_deep" / "motion_prompt.json"
GUARD = ("先用相同音轨、相同入出点对照原剪。强鼓和打击接触硬切禁叠，保护眼神、触点与字。"
         "连续高光闪叠在任一秒内最多三次，刺眼即撤。未改善观感就回原剪。")


def read(path=INDEX):
    return json.loads(path.read_text("utf-8-sig"))


def norm(s):
    return re.sub(r"[\s\-_]+", "", unicodedata.normalize("NFKC", s).casefold())


def problem_matches(routes, q):
    if not q:
        return routes
    words = norm(q)
    # Broad adjectives can describe typography as easily as physical impact.
    broad = {"没劲", "没力", "冲击力", "不够爆", "平淡", "情绪", "爆发", "没情绪", "无感", "生硬", "不顺", "发力"}
    ranked, general = [], []
    for row in routes:
        keys = {norm(k) for k in [row["name"], *row["match"]]}
        hits = {k for k in keys if k in words}
        if hits:
            group = ranked if hits - broad else general
            group.append(((words == norm(row["name"]), max(map(len,hits)), sum(map(len,hits))), row))
    results = [r for _, r in sorted(ranked or general, key=lambda item: item[0], reverse=True)]
    # Diagnose cadence before suggesting any extra motion. A song-only request
    # rules out new scene sounds even if a spoken-word cue also matched.
    if re.search(r"(?<!不)(?<!不要)(?:只|仅)(?:能|准|限|允许|要|可以)?(?:使用|用|放|留|保留|有)?"
                 r"(?:原曲|原歌(?!词)|歌曲|歌(?!词|声|手|曲|名)|音乐|配乐|bgm)", words):
        sound = next(r for r in routes if r["name"] == "声音衔接")
        results = [r for r in results if r is not sound]
        results.insert(0,dict(sound, ids=["189"], question="这次只允许歌曲，画面在哪里交接？",
                              action="保持原曲连续。只调整画面入出点，不加对白、广播或音效，不做 J/L 声桥。",
                              example="乐句尾音还在唱时切给听者的反应，保留歌曲原来的音量和时序。",
                              revert="画面抢了歌词或反应过早就推迟切点。"))
    results.sort(key=lambda r: 0 if r["name"]=="声音衔接" else 1 if r["name"]=="变速卡顿" else 2)
    return results


def search(rows, q):
    q = unicodedata.normalize("NFKC", q).strip().casefold()
    m = re.fullmatch(r"(?:(?:https://showheyohtaki\.github\.io/motion-prompt/?)?#|mp[- ]?)?([0-9]{1,3})", q)
    if m:
        return [r for r in rows if r["id"] == m[1].zfill(3)]
    m = re.fullmatch(r"([a-z0-9]+):([0-9]{1,2})", q)
    if m:
        return [r for r in rows if r["pack"] == m[1] and r["no"] == m[2].zfill(2)]
    key = norm(q)
    if not key:
        return []
    hits = []
    for r in rows:
        names = [norm(r[k]) for k in ("zh","en","ja","slug")]
        terms = names + [norm(k) for k in r.get("aliases", [])]
        if any(key in t for t in terms) or key in norm(r["hint"]):
            hits.append((0 if key in names else 1 if key in terms else 2, r))
    return [r for _, r in sorted(hits, key=lambda v:v[0])]


def linked(data, row):
    start, end = row["lines"]
    src = f"{data['source']}/blob/{data['snapshot']}/packs/{row['pack']}/pack.js#L{start}-L{end}"
    return dict(row, demo=data["gallery"]+"#"+row["id"], source=src)


def check(data, core_path=REF / "craft_knowledge_base.json"):
    def require(ok, name):
        if not ok:
            raise ValueError("索引校验失败 " + name)
    rows, problems = data["entries"], data["problems"]
    kb = read(core_path)
    core = {c["id"] for c in kb["techniques"]}
    require(len(core)==45 and data["version"]==kb["version"], "核心手法或版本")
    require(data["schema"]=="anime-mad-motion-index.v1" and re.fullmatch("[0-9a-f]{40}",data["snapshot"]), "快照")
    require([r["id"] for r in rows] == [f"{i:03}" for i in range(1,265)], "全局编号")
    require(len({r["slug"] for r in rows})==264, "slug")
    packs = {r["pack"] for r in rows}
    require(len(packs)==11, "分组")
    for pack in packs:
        require([r["no"] for r in rows if r["pack"]==pack] == [f"{i:02}" for i in range(1,25)], pack)
    trials = set()
    for r in rows:
        k=r["id"]
        require(all(r[f].strip() for f in ("en","ja","zh","hint","slug")), k)
        require(0 < r["lines"][0] <= r["lines"][1], k)
        require(search(rows, linked(data,r)["demo"])==[r] and search(rows,r["pack"]+":"+r["no"])==[r], k)
        if "trial" in r:
            require(all(r["trial"][f].strip() for f in ("when","how","example","exit")), k)
            require(bool(r["craft"]) and set(r["craft"])<=core and r["aliases"], k)
            trials.add(k)
    require(len(trials)==30 and len(problems)==10, "试剪条目或返修入口")
    for p in problems:
        require(p["match"] and p["ids"] and all(p[f].strip() for f in ("question","action","example","revert")), p["name"])
        require(problem_matches(problems,p["name"])[0]==p, p["name"])
    require({k for p in problems for k in p["ids"]}==trials, "问题覆盖")
    return dict(version=data["version"],entries=len(rows),packs=len(packs),trials=len(trials),
                problems=len(problems),core=len(core),status="OK",offline=True)


def print_entry(row, short):
    print(f"#{row['id']} {row['zh']} · {row['en']} · {row['ja']} ({row['pack']}:{row['no']})  {row['hint']}")
    if short:
        return
    if "trial" in row:
        for k, label in (("when","何时用"),("how","意图与做法"),("example","试剪举例"),("exit","失效与退路")):
            print("  "+label+"  "+row["trial"][k])
        print("  原库手法  "+" ".join(row["craft"]))
    else:
        print("  仅供辨认和检索，没有编入 MAD 试剪建议。")
    print("  示范  "+row["demo"]+"\n  源码  "+row["source"])


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("query",nargs="*",help="编号、组名:序号、官方链接或中日英文关键词")
    group=p.add_mutually_exclusive_group()
    group.add_argument("--problem",nargs="?",const="",metavar="问题",help="返修问题，省略问题列出全部入口")
    group.add_argument("--craft",help="按现有 MAD 手法 ID 反查")
    group.add_argument("--focus",action="store_true",help="列出 30 条试剪建议")
    group.add_argument("--check",action="store_true",help="只检查本地数据和关联")
    p.add_argument("--json",action="store_true")
    p.add_argument("--full",action="store_true",help="展开所有命中条目")
    args=p.parse_args(argv)
    data=read()
    if args.check:
        if args.query:
            p.error("--check 不带检索词")
        print(json.dumps(check(data),ensure_ascii=False))
        return 0
    rows=data["entries"]
    problems=[]
    if args.problem is not None:
        if args.query:
            p.error("问题请放在 --problem 后并用引号括起")
        problems=problem_matches(data["problems"],args.problem)
        if args.problem:
            by_id={r["id"]:r for r in rows}
            ordered=dict.fromkeys(k for problem in problems for k in problem["ids"])
            rows=[by_id[k] for k in ordered]
        else:
            rows=[]
    elif args.craft is not None:
        rows=[r for r in rows if args.craft in r.get("craft",())]
    elif args.focus:
        rows=[r for r in rows if "trial" in r]
    if args.query:
        rows=search(rows," ".join(args.query))
    rows=[linked(data,r) for r in rows]
    if args.json:
        print(json.dumps(dict(version=data["version"],guard=GUARD,problems=problems,entries=rows),
                         indent=2,ensure_ascii=False))
    if not (rows or problems):
        print("无匹配。用 --problem 查看问题名，或用全局编号、组名:序号和短关键词查询。",file=sys.stderr)
        return 1
    if not args.json:
        if args.query and re.fullmatch(r"#?[0-9]{1,3}", norm(" ".join(args.query))):
            print("按 Motion Prompt 全局号查询。本库手法序号请查 director_craft.py read-craft --index。")
        print(GUARD)
        for route in problems:
            print("\n"+route["name"]+"  "+" ".join("#"+k for k in route["ids"]))
            if args.problem or args.full:
                for key,label in (("question","先确认"),("action","试剪"),("example","例子"),("revert","撤回")):
                    print("  "+label+"  "+route[key])
        for row in rows:
            print_entry(row,short=len(rows)>1 and not args.full)
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,"reconfigure"):
            stream.reconfigure(encoding="utf-8")
    sys.exit(main())
