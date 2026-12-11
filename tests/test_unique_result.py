from __future__ import annotations

import json
import os
import time
from unittest.mock import MagicMock

from ytclip import worker
from ytclip.worker import finalize_unique_result


def test_temporary_marker_is_removed(tmp_path) -> None:
    temporary = tmp_path / "Видео [abc].__clipify_job123.webm"
    temporary.write_bytes(b"new")

    result = finalize_unique_result(temporary, "job123")

    assert result.name == "Видео [abc].webm"
    assert result.read_bytes() == b"new"
    assert not temporary.exists()


def test_existing_download_is_preserved_and_numbered(tmp_path) -> None:
    existing = tmp_path / "Видео [abc].webm"
    second = tmp_path / "Видео [abc] (2).webm"
    existing.write_bytes(b"first")
    second.write_bytes(b"second")
    temporary = tmp_path / "Видео [abc].__clipify_job123.webm"
    temporary.write_bytes(b"third")

    result = finalize_unique_result(temporary, "job123")

    assert existing.read_bytes() == b"first"
    assert second.read_bytes() == b"second"
    assert result.name == "Видео [abc] (3).webm"
    assert result.read_bytes() == b"third"


def test_worker_reports_its_download_after_renaming(tmp_path, monkeypatch) -> None:
    existing = tmp_path / "Видео [abc].webm"
    existing.write_bytes(b"previous download")
    temporary = tmp_path / "Видео [abc].__clipify_0123456789.webm"
    events = tmp_path / "events.jsonl"
    downloader = MagicMock()
    downloader.__enter__.return_value = downloader

    def download(_url, *, download):
        temporary.write_bytes(b"new download")
        newer = time.time() + 1
        os.utime(existing, (newer, newer))
        if downloader.add_post_hook.called:
            downloader.add_post_hook.call_args.args[0](str(temporary))
        return {"id": "abc"}

    downloader.extract_info.side_effect = download
    monkeypatch.setattr(worker, "YoutubeDL", lambda _options: downloader)
    monkeypatch.setattr(worker, "build_options", lambda _args, _token: {})
    monkeypatch.setattr(worker, "_event_file", None)

    assert worker.worker_main([
        "--url", "https://www.youtube.com/watch?v=abcdefghijk", "--output", str(tmp_path),
        "--event-file", str(events), "--job-token", "0123456789",
    ]) == 0

    result = tmp_path / "Видео [abc] (2).webm"
    completion = json.loads(events.read_text(encoding="utf-8").splitlines()[-1].removeprefix(worker.EVENT_PREFIX))
    assert completion == {"event": "complete", "filepath": str(result)}
    assert existing.read_bytes() == b"previous download"
    assert result.read_bytes() == b"new download"
