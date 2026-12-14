"""本机推送端：远端路径必须加引号，且草稿 JSON 必须最后 rename（L4）。"""

from __future__ import annotations

import client.push_draft as push_module
from client.push_draft import build_draft, push_draft


def _capture(monkeypatch):
    commands: list[list[str]] = []
    monkeypatch.setattr(push_module, "_run", lambda cmd: commands.append(cmd))
    return commands


def test_remote_paths_are_quoted_and_draft_renamed_last(tmp_path, monkeypatch):
    commands = _capture(monkeypatch)
    image = tmp_path / "a b.jpg"
    image.write_bytes(b"\xff\xd8\xff\xe0")
    draft = build_draft(offer_id="OFFER-1", name_ru="Куртка", images=[image])

    uploaded = push_draft(
        draft,
        [image],
        host="example.invalid",
        user="www-data",
        remote_dir="/srv/lot mi/inbox",
    )

    scp_targets = [cmd[-1] for cmd in commands if cmd[0] == "scp"]
    assert scp_targets, "应当有 scp 调用"
    for target in scp_targets:
        remote = target.split(":", 1)[1]
        # 含空格的远端路径必须被引号包住，否则远端 shell 会拆成两个参数
        assert remote.startswith("'") and remote.endswith("'")
        assert remote.strip("'") in {
            "/srv/lot mi/inbox/a b.jpg.tmp",
            "/srv/lot mi/inbox/OFFER-1.draft.json.tmp",
        }

    rename_cmd = [cmd for cmd in commands if cmd[0] == "ssh"][-1][-1]
    assert rename_cmd.count("mv ") == 2
    # 图片先 rename，草稿 JSON 最后 rename：ingest 只会看到完整的一套
    assert rename_cmd.index("a b.jpg") < rename_cmd.index("OFFER-1.draft.json")
    assert uploaded[-1] == "OFFER-1.draft.json"


def test_upload_order_puts_draft_json_last(tmp_path, monkeypatch):
    commands = _capture(monkeypatch)
    first = tmp_path / "OFFER-1.1.jpg"
    first.write_bytes(b"\xff\xd8\xff\xe0")
    second = tmp_path / "OFFER-1.2.png"
    second.write_bytes(b"\x89PNG")
    draft = build_draft(offer_id="OFFER-1", name_ru="Куртка", images=[first, second])

    push_draft(
        draft,
        [first, second],
        host="example.invalid",
        user="www-data",
        remote_dir="/srv/lotmi/inbox",
    )

    scp_sources = [cmd[-2] for cmd in commands if cmd[0] == "scp"]
    assert scp_sources[-1].endswith("OFFER-1.draft.json")
