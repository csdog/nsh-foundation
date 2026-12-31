"""Write a portable screenshot review bundle."""

import argparse
from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
from urllib.parse import quote

from PIL import Image, ImageDraw

STATUS = {"passed": "✅ 通过", "failed": "❌ 失败", "review": "🟡 待审核", "pending": "⏸️ 待验"}
IMAGES = {
    "actual": "本次截图",
    "expected": "基准图",
    "repeat": "重拍图",
    "candidate": "候选图",
    "diff": "差异图",
    "shadcn": "shadcn 参考图",
    "source": "上游来源",
}


def escape(value):
    return str(value).replace("|", "\\|").replace("\n", " ")


def link(label, path):
    return f"[{label}]({quote(path)})" if path else "—"


def overview(output, rows):
    # Each row keeps the evidence for the same viewport, theme, and state together.
    columns = ("expected", "actual", "repeat", "diff", "shadcn", "hosted")
    columns = tuple(column for column in columns if any(column in row["files"] for row in rows))
    tile_width, tile_height, label_width = 150, 106, 190
    panel_size = min(32, len(rows))
    panel_width = label_width + tile_width * len(columns)
    panels = (len(rows) + panel_size - 1) // panel_size
    sheet = Image.new("RGB", (panel_width * panels, 34 + tile_height * panel_size), "#eeeeee")
    draw = ImageDraw.Draw(sheet)
    for panel in range(panels):
        for index, column in enumerate(columns):
            draw.text((panel * panel_width + label_width + index * tile_width + 8, 10), column, fill="#171717")
    for index, row in enumerate(rows):
        panel, position = divmod(index, panel_size)
        left, top = panel * panel_width, 34 + position * tile_height
        draw.rectangle((left, top, left + panel_width - 1, top + tile_height - 1), fill="#ffffff" if index % 2 else "#f5f5f5")
        draw.text((left + 10, top + 12), f"{row['platform']} · {row['name']}", fill="#171717")
        draw.text((left + 10, top + 31), row["status"], fill="#a32331" if row["status"] == "failed" else "#454545")
        for number, column in enumerate(columns):
            filename = row["files"].get(column)
            if not filename:
                continue
            x = left + label_width + number * tile_width
            try:
                with Image.open(output / filename) as original:
                    preview = original.convert("RGB")
                    preview.thumbnail((tile_width - 12, tile_height - 12))
            except OSError:
                draw.text((x + 6, top + 12), "Unreadable image", fill="#a32331")
                continue
            sheet.paste(preview, (x + (tile_width - preview.width) // 2, top + (tile_height - preview.height) // 2))
    sheet.save(output / "overview.png")


def write_report(output, metadata, rows, issues):
    counts = Counter(row["status"] for row in rows)
    failure_count = counts["failed"] + len(issues)
    header = [
        f"## NSH Foundation UI 基线报告 · {metadata['platform']}", "",
        f"- 采集模式 `{metadata['mode']}`",
        f"- 源码 checkout `{metadata['checkout']}`",
        f"- 截图基准 `{metadata['baseline']}`",
        f"- shadcn 参考 `{metadata['shadcn']}`",
        f"- 渲染环境 `{metadata['renderer']}`",
        f"- Web 构建 `{metadata['build']}`" if metadata["build"] else "",
        "",
        " · ".join(f"{label} {counts[key] + (len(issues) if key == 'failed' else 0)}" for key, label in STATUS.items()),
        "",
    ]
    images = dict(IMAGES)
    if any("hosted" in row["files"] for row in rows):
        images.update(hosted="官网状态参考", hosted_source="官网复拍记录")
    table = [
        "| 平台 | 用例 | 视口 | 主题 | 结论 | " + " | ".join(images.values()) + " |",
        "| --- | --- | --- | --- | --- | " + " | ".join("---" for _ in images) + " |",
    ]
    def render(row):
        return "| " + " | ".join([
            row["platform"], escape(row["case"]), row["profile"], row["theme"],
            f"{STATUS[row['status']]} · {escape(row['detail'])}",
            *(link(label, row["files"].get(key)) for key, label in images.items()),
        ]) + " |"

    diagnostics = [f"- {escape(issue)}" for issue in issues]
    if any(row.get("files", {}).get("diff") for row in rows):
        diagnostics.append("差异图从左到右为基准（复拍不一致时为复拍图）、本次截图和差异。"
                           "原图左上对齐。橙色为缺失，绿色为新增，洋红色为重叠区域的变化像素。")
    if (output / "capture.log").is_file():
        diagnostics.append("- [采集日志](capture.log)")
    platforms = metadata.get("platform_reports", [])
    reports = [link(platform, f"{platform}/report.md") for platform in platforms]
    pending = metadata.get("pending_platforms", [])
    if pending:
        reports.append(f"待验 · {', '.join(pending)}")
    full = [
        *header, f"[失败报告（{failure_count} 项）](failures.md) · [截图总览](overview.png) · [机器可读结果](result.json)",
        "", " · ".join(reports), *diagnostics, "", *table, *map(render, rows), "",
        "shadcn 参考供人工核对组件变体、状态和样式。像素校验使用同平台 NSH 基准。", "",
    ]
    failed = [row for row in rows if row["status"] == "failed"]
    failures = [
        "## NSH Foundation UI 基线失败报告", "", "[返回总报告](report.md) · [查看截图总览](overview.png)", "",
        *diagnostics, "",
        *([*table, *map(render, failed)] if failed else (["本次没有失败用例。"] if not issues else [])), "",
    ]
    (output / "report.md").write_text("\n".join(full), encoding="utf-8")
    (output / "failures.md").write_text("\n".join(failures), encoding="utf-8")
    (output / "result.json").write_text(
        json.dumps({"run": metadata, "counts": dict(counts), "issues": issues, "cases": rows}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    overview(output, rows)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        evidence = "下载本平台报告附件，打开 `report.md` 或 `overview.png`。"
        if metadata["mode"] == "verify" and not failure_count:
            evidence = "本次复验无失败，比较结果已记录在摘要中。"
        with Path(summary).open("a", encoding="utf-8") as stream:
            stream.write("\n".join([*header, evidence, ""]))
    print(f"Report: {output / 'report.md'}")
    return bool(failure_count)


def attach_fixture_references(output, rows, fixture):
    provenance_path = fixture / "provenance.json"
    provenance_bytes = provenance_path.read_bytes()
    metadata = json.loads(provenance_bytes)
    revision = metadata["sourceRevision"]
    if not re.fullmatch(r"[a-f0-9]{40}", revision) or metadata["deviceScaleFactor"] != 1:
        raise ValueError("Expected a pinned fixture reference at scale 1")
    viewport = metadata["viewport"]
    size = (viewport["width"], viewport["height"])
    group = metadata.get("fixtureGroup")
    native_group = group in ("native-p5", "native-components", "native-surfaces", "native-search", "native-details", "native-content", "native-layout")
    if group in ("native-components", "native-surfaces", "native-search", "native-details", "native-content", "native-layout"):
        published_lock = "72226e8d51b97e69f9ace05eefbf31dc24fec94104b02274ab911b4c985bd000"
        derived_locks = {
            "native-search": "bfb36f797e735cda7b4773dd7df4eef375b45b5189928691a2caf7b1024e5d25",
            "native-layout": "efd8f53bfe45f413394aee0661bceb958464bbd35355c7e3e8e4f94691ebbdb5",
        }
        pinned_lock = derived_locks.get(group, published_lock)
        if group in derived_locks and metadata.get("basePackageLockSha256") != published_lock:
            raise ValueError("Expected the approved source lock for the derived fixture")
        lock = fixture / "package-lock.json"
        if (revision != "0e5b2e621a9ee4cf6a604bbe6c5c0d5b70561eb4"
                or metadata.get("style") != "base-nova" or metadata.get("iconLibrary") != "lucide"
                or metadata.get("reducedMotion") != "reduce" or metadata.get("packageLockSha256") != pinned_lock
                or lock.is_symlink() or not lock.is_file() or sha256(lock.read_bytes()).hexdigest() != pinned_lock):
            raise ValueError("Expected the pinned Base Nova native-component reference sources and lockfile")
    if group == "native-layout" and (
            metadata.get("transformationPatchSha256") != "e6691cb73dfec070deaa85b739a54eac3cf54ace435ad63addd0b23213a0feac"
            or metadata.get("generatedModuleSha256") != {
                "button": "b27aaeff37aa03bf1656a565606c530187c43e9fba8021066cccd882645d1733",
                "empty": "4c1df11ff88f54b5216c2bae80e281589dfa8c3d49cfd3aa2e56b9957a146bc2",
                "item": "66312d5cdc776b1ef098f8d103690393ff8047c75e3a9b36d3d0f7fe19aa33b4",
                "table": "2d7e0e5c842e2dec73ddbec610b2ae57629c92f7e52a1dd8f5d2cca86113339c",
            } or metadata.get("photo") != {
                "source": "https://avatar.vercel.sh/shadcn1",
                "sha256": "82a889804014e7d2669ca3ccb9a0d44985c08dfacafb719195d97de423d25cc3",
            }):
        raise ValueError("Expected the generated Base Nova layout modules and pinned photo")
    if native_group and size != (384, 480):
        raise ValueError("Expected the native P5 reference canvas to be 384×480")
    references = {}
    for case in metadata["captures"]:
        key = (case["case"], case["theme"])
        if key in references:
            raise ValueError(f"Duplicate fixture reference for {key}")
        references[key] = case

    matched = False
    attached = False
    relative_folder = Path("shadcn-fixtures")
    for row in rows:
        if row["platform"] not in ("linux", "windows") or row["profile"] != "desktop":
            continue
        suffix = f"-desktop-{row['theme']}"
        if not row["name"].endswith(suffix):
            continue
        item = references.get((row["name"].removesuffix(suffix), row["theme"]))
        if not item:
            continue
        if row["case"].split("/")[1:] != [item["variant"], item["state"]]:
            raise ValueError(f"Reference state differs from {row['case']}")
        if group == "native-content" and item["case"] == "skeleton-person-static":
            generated = "144c2ce403e0099393a7b80a1b384de04e0b4e0c3cb01fd300c44b6761c27df1"
            evidence = item.get("verification")
            if (not isinstance(evidence, list) or len(evidence) != 2
                    or any(not isinstance(receipt, dict) or not isinstance(receipt.get("state"), dict)
                           or receipt["state"].get("generatedModuleSha256") != generated for receipt in evidence)):
                raise ValueError("Expected the generated Base Nova Skeleton in both reference captures")
        matched = True
        actual_name = row["files"].get("actual")
        if not actual_name:
            row["files"].pop("shadcn", None)
            row["files"].pop("source", None)
            continue
        ref_name = item["image"]
        if not re.fullmatch(r"[a-z0-9-]+[.]png", ref_name):
            raise ValueError("Expected a plain fixture PNG filename")
        image_path = fixture / ref_name
        repeat_path = None
        if native_group:
            repeat_name = item.get("repeatImage")
            if (not isinstance(repeat_name, str) or not re.fullmatch(r"[a-z0-9-]+[.]png", repeat_name)
                    or repeat_name == ref_name):
                raise ValueError("Expected a distinct plain native P5 repeat PNG filename")
            repeat_path = fixture / repeat_name
            if (image_path.is_symlink() or repeat_path.is_symlink()
                    or not image_path.is_file() or not repeat_path.is_file()
                    or image_path.samefile(repeat_path)):
                raise ValueError(f"Expected two separate native P5 reference files for {ref_name}")
        image = image_path.read_bytes()
        if not item["repeatMatches"] or sha256(image).hexdigest() != item["sha256"] or item["sha256"] != item["repeatSha256"]:
            raise ValueError(f"Reference capture and repeat do not match for {ref_name}")
        if repeat_path is not None:
            repeat = repeat_path.read_bytes()
            if item["repeatMatches"] is not True or repeat != image:
                raise ValueError(f"Native P5 repeat bytes do not match the recorded reference for {ref_name}")
        with Image.open(BytesIO(image)) as reference, Image.open(output / actual_name) as actual:
            if reference.format != "PNG" or reference.size != size or actual.size != size:
                raise ValueError(f"Fixture canvas differs for {row['name']}")
            reference.verify()
        target = relative_folder / ref_name
        (output / target).parent.mkdir(parents=True, exist_ok=True)
        (output / target).write_bytes(image)
        if repeat_path is not None:
            # Identical bytes share the primary PNG's validated format, canvas, and SHA-256.
            (output / relative_folder / repeat_path.name).write_bytes(repeat)
        row["files"].update(shadcn=target.as_posix(), source=(relative_folder / "provenance.json").as_posix())
        attached = True
    if not matched:
        raise ValueError("No desktop report rows matched the fixture references")
    if attached:
        (output / relative_folder / "provenance.json").write_bytes(provenance_bytes)
        return revision
    return None


def attach_hosted_states(output, rows, directory):
    """Attach diagnostic references without changing any comparison results."""
    manifest = (directory / "manifest.json").read_bytes()
    captures = json.loads(manifest)["captures"]
    target = output / "hosted-states"
    selected = {}
    for row in rows:
        if row["platform"] == "web":
            continue
        suffix = f'-{row["profile"]}-{row["theme"]}'
        if not row["name"].endswith(suffix):
            continue
        case = row["name"][:-len(suffix)]
        if case == "drawer-open" and row["platform"] not in ("linux", "windows"):
            continue
        if not re.fullmatch("[a-z0-9-]+", case) or row["theme"] not in ("light", "dark"):
            raise ValueError("Invalid hosted state name")
        names = [f"{case}-{theme}.png" for theme in ("light", "dark")]
        if not all(name in captures for name in names):
            continue
        name = f'{case}-{row["theme"]}.png'
        for filename, theme in zip(names, ("light", "dark")):
            if filename in selected:
                continue
            item = captures[filename]
            data = (directory / filename).read_bytes()
            if sha256(data).hexdigest() != item["sha256"] or item["theme"] != theme:
                raise ValueError(f"Hosted state evidence mismatch for {filename}")
            with Image.open(BytesIO(data)) as image:
                if image.format != "PNG" or image.size != (item["viewport"]["width"], item["viewport"]["height"]):
                    raise ValueError(f"Invalid hosted viewport for {filename}")
                image.verify()
            selected[filename] = data
        row["files"].update(hosted=f"hosted-states/{name}", hosted_source="hosted-states/manifest.json")
    if not selected:
        raise ValueError("No matching native states with both hosted themes")
    target.mkdir(exist_ok=True)
    (target / "manifest.json").write_bytes(manifest)
    for name, data in selected.items():
        (target / name).write_bytes(data)


def main():
    parser = argparse.ArgumentParser(description="Combine existing platform reports into a cross-platform report.")
    parser.add_argument("output", type=Path)
    parser.add_argument("--platform", choices=("web", "linux", "windows", "android", "ios"), action="append")
    parser.add_argument("--hosted-states", type=Path, help="Supplemental two-pass hosted examples for native review")
    parser.add_argument("--shadcn-fixtures", type=Path, help="Same-size shadcn fixture images and provenance for desktop review")
    args = parser.parse_args()
    platforms = list(dict.fromkeys(args.platform or ("web", "linux", "windows", "android", "ios")))
    runs, pending, rows, issues = {}, [], [], []
    for platform in platforms:
        result = args.output / platform / "result.json"
        if not result.is_file():
            pending.append(platform)
            continue
        data = json.loads(result.read_text(encoding="utf-8"))
        runs[platform] = data["run"]
        issues.extend(f"{platform} · {issue}" for issue in data["issues"])
        for row in data["cases"]:
            row["platform"] = platform
            row["files"] = {name: f"{platform}/{filename}" for name, filename in row["files"].items()}
            rows.append(row)
    if not rows:
        parser.error("No platform reports were found")
    checkout = {run["checkout"] for run in runs.values()}
    if len(checkout) != 1:
        issues.append("平台报告来自不同的源码 checkout")
    baseline = {run["baseline"] for run in runs.values()}
    published = {item for item in baseline if len(item) == 40 and all(char in "0123456789abcdef" for char in item)}
    if published and (len(published) != 1 or len(baseline) != 1):
        issues.append("平台报告未使用同一个已批准的基准提交")
    shadcn = set(run["shadcn"] for run in runs.values())
    if args.hosted_states:
        attach_hosted_states(args.output, rows, args.hosted_states)
        shadcn.add("官网独立示例复拍（仅辅助审核）")
    if args.shadcn_fixtures:
        try:
            fixture_revision = attach_fixture_references(args.output, rows, args.shadcn_fixtures)
            if fixture_revision:
                shadcn.add(f"{fixture_revision} · 独立夹具参考")
        except (OSError, KeyError, TypeError, ValueError) as error:
            parser.error(str(error))
    return int(write_report(args.output, {
        "platform": "跨平台", "mode": "summary", "checkout": ", ".join(sorted(checkout)),
        "baseline": ", ".join(sorted(published)) if published else "本地基准 · 详见平台报告",
        "shadcn": ", ".join(sorted(shadcn)),
        "renderer": "详见平台报告", "build": runs.get("web", {}).get("build"),
        "platform_reports": list(runs), "pending_platforms": pending,
    }, rows, issues))


if __name__ == "__main__":
    raise SystemExit(main())
