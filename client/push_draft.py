"""本机侧：把草稿 JSON + 图片打包并 scp 到服务器 inbox。

只走 scp/ssh（部署时配置 SSH 密钥认证，脚本内不嵌密码、不走密码参数）。
先传 `.tmp` 再在服务器上 rename，避免 ingest 读到半截文件。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

DRAFT_SUFFIX = ".draft.json"
ALLOWED_IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png")
OFFER_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,50}$")


class PushError(RuntimeError):
    pass


def _run(cmd: list[str]) -> None:
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        # 只回显命令与 stderr 尾部，便于定位；不打印任何凭证（命令里本就没有凭证）
        raise PushError(f"命令失败（{result.returncode}）：{' '.join(cmd)}\n{result.stderr.strip()[-800:]}")


def build_draft(
    *,
    offer_id: str,
    name_ru: str,
    images: list[Path],
    name_zh: str | None = None,
    title_source: str = "image_new",
    title_candidates: list[dict[str, str]] | None = None,
    desc_ru: str | None = None,
    desc_zh: str | None = None,
    needs_review: list[str] | None = None,
    source: str | None = None,
    batch_id: str | None = None,
) -> dict[str, Any]:
    """只打包「AI 生成 + 人工已定」的内容；实物数据（尺寸/重量/价格/VAT/类目）一律留空由人在页面填。"""
    if not OFFER_ID_PATTERN.match(offer_id):
        raise PushError(f"offer_id 只能含字母数字 . _ - 且 ≤50 字符：{offer_id!r}")
    if not name_ru.strip():
        raise PushError("name_ru 不能为空")
    if not images:
        raise PushError("至少需要一张图片")
    for image in images:
        if image.suffix.lower() not in ALLOWED_IMAGE_EXTENSIONS:
            raise PushError(f"图片扩展名非法（仅 JPG/PNG）：{image.name}")
        if not image.exists() or image.stat().st_size <= 0:
            raise PushError(f"图片不可用：{image}")
    return {
        "offer_id": offer_id,
        "name_ru": name_ru,
        "name_zh": name_zh,
        "title_source": title_source,
        "title_candidates": title_candidates or [],
        "desc_ru": desc_ru,
        "desc_zh": desc_zh,
        "category_id": None,
        "type_id": None,
        "attrs": {},
        "depth_mm": None,
        "width_mm": None,
        "height_mm": None,
        "weight_g": None,
        "price": None,
        "vat": None,
        "currency": None,
        "needs_review": needs_review or [],
        "source": source,
        "batch_id": batch_id,
        "images": [image.name for image in images],
    }


def push_draft(
    draft: dict[str, Any],
    images: list[Path],
    *,
    host: str,
    user: str,
    remote_dir: str,
    identity: Path | None = None,
    port: int = 22,
) -> list[str]:
    offer_id = str(draft["offer_id"])
    remote_base = f"{user}@{host}"
    ssh_opts = ["-o", "BatchMode=yes", "-p", str(port)]
    scp_opts = ["-o", "BatchMode=yes", "-P", str(port)]
    if identity is not None:
        ssh_opts += ["-i", str(identity)]
        scp_opts += ["-i", str(identity)]

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        draft_name = f"{offer_id}{DRAFT_SUFFIX}"
        local_draft = tmp_dir / draft_name
        local_draft.write_text(
            json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        uploaded: list[str] = []
        # 先图片、最后草稿 JSON：ingest 只扫 `*.draft.json`，草稿 JSON 最后 rename
        # 才能保证「看到草稿时图片已全部就位」，不会被扫到半套文件。
        for source in [*images, local_draft]:
            remote_tmp = f"{remote_dir}/{source.name}.tmp"
            # 远端路径必须加引号：scp 把 `host:path` 的 path 交给远端 shell 解释，含空格会失败
            _run(["scp", *scp_opts, str(source), f"{remote_base}:{shlex.quote(remote_tmp)}"])
            uploaded.append(source.name)

        # 全部文件到齐后再一次性 rename，ingest 不会看到半套草稿
        rename_cmds = " && ".join(
            f"mv {shlex.quote(f'{remote_dir}/{name}.tmp')} {shlex.quote(f'{remote_dir}/{name}')}"
            for name in uploaded
        )
        _run(["ssh", *ssh_opts, remote_base, rename_cmds])

    digests = {
        image.name: hashlib.sha256(image.read_bytes()).hexdigest() for image in images
    }
    print(f"已推送 {offer_id}：{len(uploaded)} 个文件 -> {remote_base}:{remote_dir}")
    for name, digest in digests.items():
        print(f"  {name} sha256={digest}")
    return uploaded


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="推送草稿到服务器 inbox")
    parser.add_argument("--offer-id", required=True)
    parser.add_argument("--name-ru", required=True)
    parser.add_argument("--name-zh")
    parser.add_argument("--title-source", default="image_new")
    parser.add_argument("--desc-ru")
    parser.add_argument("--desc-zh")
    parser.add_argument("--image", action="append", required=True, help="可重复传多张")
    parser.add_argument("--host", required=True)
    parser.add_argument("--user", required=True)
    parser.add_argument("--remote-dir", default="/srv/lotmi/inbox")
    parser.add_argument("--identity", type=Path)
    parser.add_argument("--port", type=int, default=22)
    parser.add_argument("--dry-run", action="store_true", help="只打印将要发送的草稿 JSON")
    args = parser.parse_args(argv)

    images = [Path(item).expanduser().resolve() for item in args.image]
    draft = build_draft(
        offer_id=args.offer_id,
        name_ru=args.name_ru,
        images=images,
        name_zh=args.name_zh,
        title_source=args.title_source,
        desc_ru=args.desc_ru,
        desc_zh=args.desc_zh,
    )
    if args.dry_run:
        print(json.dumps(draft, ensure_ascii=False, indent=2))
        return 0
    push_draft(
        draft,
        images,
        host=args.host,
        user=args.user,
        remote_dir=args.remote_dir,
        identity=args.identity,
        port=args.port,
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except PushError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1)
