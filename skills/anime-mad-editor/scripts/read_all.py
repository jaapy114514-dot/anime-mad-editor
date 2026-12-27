"""Page through core guides and learning records (or optionally deep KB) without generating acknowledgements."""
import argparse
import json
import re
import sys
from director_craft import (default_skill_root, reading_inventory, INTERVIEW_PAGES,
                            ENGINE_VERSION, MANDATORY_CORE_DOCS, load_knowledge_base)


def check_structure(root):
    """Validate packaged resources offline. Never produce reading acknowledgements."""
    import motion_prompt

    root = root.resolve()

    def require(ok, label):
        if not ok:
            raise ValueError(label)

    def local(path):
        path = path.resolve()
        require(path.is_relative_to(root) and path.exists(), "Invalid path: " + str(path))
        return path

    def read(path):
        text = local(path).read_text("utf-8-sig")
        require(text.strip(), "Empty file: " + str(path))
        return text

    core = reading_inventory(root)
    names = reading_inventory(root, include_deep=True)
    require(core == list(MANDATORY_CORE_DOCS), "Unclassified files in the mandatory reading scope")
    deep = root / "references/kb_deep"
    docs = {name: read(root / name) for name in names}
    markdown = {root / k: v for k, v in docs.items() if k.endswith(".md")}
    seen_links = set()
    for page, body in markdown.items():
        for link in re.findall(r"\[[^]]+\]\(([^)]+)\)", body):
            if "://" in link or link.startswith("mailto:"):
                continue
            name, _, anchor = link.partition("#")
            target = local(page.parent / name if name else page)
            require(target.is_file(), "Not a file: " + link)
            if anchor:
                require(f'id="{anchor}"' in markdown.get(target, ""), f"{page.name}: {link}")
            seen_links.add((page, target))
    for rel in set(names) - set(core):
        path = root / rel
        if path != deep / "README.md":
            require((deep / "README.md", path) in seen_links, "Unlisted deep reference: " + rel)

    def database(name):
        data = json.loads(docs["references/kb_deep/" + name])
        require(data["version"] == ENGINE_VERSION, "Version mismatch: " + name)
        return data

    kb = load_knowledge_base(root / "references/craft_knowledge_base.json")
    require(kb["version"] == ENGINE_VERSION, "Inconsistent craft version")
    for pointer in kb["extended_kb"].values():
        local(root / pointer)
    ids = [row["id"] for row in kb["techniques"]]
    guides = set()
    for row in kb["techniques"]:
        key = row["id"]
        path, _, anchor = row["guide_ref"].partition("#")
        require(anchor == key and docs[path].count(f'id="{key}"') == 1, "Guide mismatch: " + key)
        require(row["extended_kb_ref"] == "references/kb_deep/techniques_30d.json#" + key,
                "Deep link mismatch: " + key)
        guides.add(path)
    detail = database("techniques_30d.json")
    graph = database("technique_relations.json")
    archive = database("cases_extended.json")
    for data, key in ((detail, "techniques"), (graph, "nodes"), (archive, "by_technique")):
        require([(r["index"], r["id"]) for r in data[key]] == list(enumerate(ids, 1)), "ID mismatch: " + key)
    for item in detail["techniques"]:
        fields = sorted(int(k[1:3]) for k in item if re.match(r"^d\d{2}_", k))
        require(fields == list(range(1, 31)), "Dimensions: " + item["id"])
    for kind, count in graph["edge_counts"].items():
        require(len(graph[kind]) == count, "Relation count: " + kind)
        for edge in graph[kind]:
            require(edge["from"] in ids and edge["to"] in ids, "Unknown relation: " + kind)
    motion = motion_prompt.check(database("motion_prompt.json"), core_path=root / "references/craft_knowledge_base.json")
    return dict(status="OK", version=ENGINE_VERSION, core=len(core), deep=len(names)-len(core),
                guides=len(guides), techniques=len(ids), dimensions=30, links=len(seen_links),
                motion=motion, offline=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--list", action="store_true")
    group.add_argument("--page", type=int)
    group.add_argument("--check-structure", action="store_true",
                       help="Validate both layers, guides, links, IDs and Motion Prompt data offline.")
    parser.add_argument("--chars", type=int, default=3600)
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--include-deep", action="store_true", help="Include on-demand references/kb_deep/ files after core docs.")
    scope.add_argument("--deep-only", action="store_true", help="Page only through references/kb_deep/ files.")
    args = parser.parse_args()
    if not 200 <= args.chars <= 12000:
        parser.error("Use 200..12000 characters per page.")
    root = default_skill_root()
    if args.check_structure:
        if args.include_deep or args.deep_only:
            parser.error("--check-structure always checks both layers.")
        try:
            print(json.dumps(check_structure(root), ensure_ascii=False))
        except (KeyError, TypeError, ValueError, OSError, IndexError) as error:
            parser.error(f"Structure check failed: {error}")
        return
    if args.deep_only:
        docs = [rel for rel in reading_inventory(root, include_deep=True) if rel.startswith("references/kb_deep/")]
    else:
        docs = reading_inventory(root, include_deep=args.include_deep)
    total = 0
    selected = None
    for rel in docs:
        path = (root / rel).resolve()
        if not path.is_file() or not path.is_relative_to(root):
            parser.error("Missing or invalid document " + rel)
        body = path.read_text("utf-8-sig")
        if not body.strip():
            parser.error("Empty document " + rel)
        first = total + 1
        total += (len(body) + args.chars - 1) // args.chars
        if args.page is not None and first <= args.page <= total:
            start = (args.page - first) * args.chars
            selected = (rel, body[start:start + args.chars])
        if args.list:
            print(f"{first:>3}-{total:<3} {rel}")
    if args.list:
        print(f"Local pages: {total}. Open all original pages separately.")
        if not args.include_deep and not args.deep_only:
            print("Deep KB (on-demand by ID/decision tree): references/kb_deep/README.md (use --deep-only to page).")
        for key, url in INTERVIEW_PAGES.items():
            print(key, url)
        return
    if selected is None:
        parser.error(f"Use --page 1..{total}")
    rel, body = selected
    print(f"[{args.page}/{total}] {rel}")
    print(body)
    print(f"[END {args.page}/{total}]")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
