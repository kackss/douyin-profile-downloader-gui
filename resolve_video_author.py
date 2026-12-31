"""Read an author's profile URL from one post using upstream metadata APIs."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent / "douyin-downloader"
sys.path.insert(0, str(REPO))

from config import ConfigLoader  # noqa: E402
from core.api_client import DouyinAPIClient  # noqa: E402
from core.metadata import build_author_home_url, extract_author_sec_uid  # noqa: E402
from core.url_parser import URLParser  # noqa: E402
from utils.validators import is_short_url, normalize_short_url  # noqa: E402


async def resolve(url: str) -> dict[str, str]:
    config = ConfigLoader(str(Path(__file__).resolve().parent / "config.yml"))
    cookies = config.get_cookies()
    async with DouyinAPIClient(cookies, proxy=config.get("proxy")) as api:
        if is_short_url(url):
            url = await api.resolve_short_url(normalize_short_url(url))
            if not url:
                raise ValueError("短链接无法解析，请粘贴完整作品链接。")
        parsed = URLParser.parse(url)
        if not parsed or parsed.get("type") != "video" or not parsed.get("aweme_id"):
            raise ValueError("链接不是可识别的抖音视频作品地址。")
        aweme_id = str(parsed["aweme_id"])
        detail = await api.get_video_detail(aweme_id)
        if not detail:
            if not cookies:
                raise ValueError("读取作品作者需要登录。请在主界面点击“登录抖音”，完成官方登录后重试。")
            raise ValueError(f"无法读取作品作者：{api.detail_failure_reason(aweme_id)}")
        sec_uid = extract_author_sec_uid(detail)
        profile = build_author_home_url(sec_uid)
        if not profile:
            raise ValueError("作品详情中没有作者主页 ID，无法开始批量下载。")
        return {"profile_url": profile, "nickname": str((detail.get("author") or {}).get("nickname") or "")}


if __name__ == "__main__":
    try:
        result = asyncio.run(resolve(sys.argv[1]))
        print(json.dumps({"ok": True, **result}, ensure_ascii=False))
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        raise SystemExit(1)
