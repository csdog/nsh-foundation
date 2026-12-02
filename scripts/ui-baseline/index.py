"""Generate the baseline catalog and component-by-component image comparisons."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import subprocess
import sys

PLATFORMS = {"web": "Web", "linux": "Linux", "windows": "Windows", "android": "Android", "ios": "iOS"}
UPSTREAM = "https://github.com/csdog/shadcn-baselines"


def write(path, lines):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join([*lines, ""]), encoding="utf-8")
    return path


def generate(root, platforms=PLATFORMS):
    revision = subprocess.check_output(
        ["git", "-C", root, "ls-tree", "HEAD", "shadcn-baselines"], text=True,
    ).split()[2]
    upstream = root / "shadcn-baselines"
    available = set(subprocess.check_output(
        ["git", "-C", upstream, "ls-tree", "-r", "--name-only", revision], text=True,
    ).splitlines())
    reference_index = f"[shadcn 上游组件索引]({UPSTREAM}/blob/{revision}/Index.md)"
    overview = [
        "# 组件截图索引", "",
        f"平台索引按组件展示本端截图与同状态的 shadcn 参考。{reference_index}", "",
        "| 序号 | 图集 | 索引 |", "| ---: | --- | --- |",
        *[f"| {i} | {name} | [{name}](./{platform}/Index.md) |"
          for i, (platform, name) in enumerate(PLATFORMS.items(), 1)],
        "", "截图文件名保留用例、视口和深浅色。",
        "", "[动画基准](./animations/Index.md)" if (root / "animations/Index.md").is_file() else "",
    ]
    for fixture_index in sorted(root.glob("fixtures/*/Index.md")):
        if not fixture_index.is_file():
            continue
        title = fixture_index.parent.name.replace("-", " ").title()
        target = fixture_index.relative_to(root).as_posix()
        overview.extend(("", f"[独立组件夹具 · {title}](./{target})"))
    paths = [write(root / "Index.md", overview)]
    for platform in platforms:
        name = PLATFORMS[platform]
        folder = root / platform
        cases = json.loads(subprocess.check_output([
            sys.executable, Path(__file__).with_name("run.py"), "list", "--platform", platform, "--case", "*",
        ]))
        groups = defaultdict(list)
        known = set()
        for case in cases:
            component, variant, state = case["component"], case["variant"], case["state"]
            groups.setdefault(component, [])
            for profile in case["profiles"]:
                for theme in case["themes"]:
                    filename = f"{case['name']}-{profile}-{theme}.png"
                    if not (folder / filename).is_file():
                        continue
                    reference = f"{component}/{component}-{variant}-{state}-{theme}.png"
                    groups[component].append((filename, variant, state, profile, theme,
                                              reference if reference in available else ""))
                    known.add(filename)
        unexpected = sorted(path.name for path in folder.glob("*.png") if path.name not in known)
        if unexpected:
            raise ValueError(f"Unindexed {platform} screenshots: {', '.join(unexpected)}")
        rows = [
            f"# {name} 组件截图", "", reference_index, "",
            "| 序号 | 组件 | 本端截图 | shadcn 视觉基准 |",
            "| ---: | --- | --- | --- |",
        ]
        for i, (component, screenshots) in enumerate(sorted(groups.items()), 1):
            title = component.replace("-", " ").title()
            ref_index = f"{component}/Index.md"
            source = f"[参考与记录]({UPSTREAM}/blob/{revision}/{ref_index})" if ref_index in available else "—"
            if not screenshots:
                rows.append(f"| {i} | {title} | 待采集 | {source} |")
                continue
            rows.append(f"| {i} | {title} | [{len(screenshots)} 张](./{component}/Index.md) | {source} |")
            detail = [
                f"# {title}", "", f"[返回 {name} 索引](../Index.md) · {source}", "",
                "| 序号 | 变体 / 状态 | 视口 / 主题 | 本端截图 | shadcn 视觉基准 |",
                "| ---: | --- | --- | --- | --- |",
            ]
            for n, (filename, variant, state, profile, theme, reference) in enumerate(screenshots, 1):
                image = f"![shadcn {theme}]({UPSTREAM}/raw/{revision}/{reference})" if reference else "—"
                detail.append(f"| {n} | {variant} / {state} | {profile} / {theme} | "
                              f"![{title} {theme}](../{filename}) | {image} |")
            paths.append(write(folder / component / "Index.md", detail))
        paths.append(write(folder / "Index.md", rows))
    return paths


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    generate(parser.parse_args().root.resolve())
