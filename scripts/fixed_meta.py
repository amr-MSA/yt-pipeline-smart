"""
عنوان ووصف ثابت يُدمج تلقائيًا في كل نشر.

يُضاف إلى الوصف أيضًا سطر مصدر ديناميكي يذكر اسم مستخدم الحساب الأصلي
المستخرج من بيانات yt-dlp، مع استخدام رابط المصدر عند عدم توفر اسم مستخدم.
"""
import os
import re
from urllib.parse import unquote, urlparse

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXED_TITLE_PATH = os.path.join(PROJECT_DIR, "assets", "fixed_title.txt")
FIXED_DESCRIPTION_PATH = os.path.join(PROJECT_DIR, "assets", "fixed_description.txt")

YOUTUBE_TITLE_MAX = 100
YOUTUBE_DESCRIPTION_MAX = 4900
TITLE_HASHTAG_COUNT = 3
UNKNOWN_USERNAME = "Unknown"


def _read_fixed(path: str) -> str:
    if not os.path.exists(path):
        return ""
    with open(path, "r", encoding="utf-8") as f:
        return f.read().strip()


def format_hashtags(values: object) -> list[str]:
    """وحّد صيغة الهاشتاقات وأزل التكرار دون تغيير ترتيبها."""
    if isinstance(values, str):
        items = re.findall(r"#[\w]+|[\w]+", values, flags=re.UNICODE)
    elif isinstance(values, (list, tuple)):
        items = values
    else:
        return []

    hashtags = []
    seen = set()
    for item in items:
        text = re.sub(r"^[#\s]+", "", str(item or "").strip())
        text = re.sub(r"\s+", "_", text)
        text = re.sub(r"[^\w]", "", text, flags=re.UNICODE).strip("_")[:24].strip("_")
        if not text or text.casefold() in seen:
            continue
        seen.add(text.casefold())
        hashtags.append(f"#{text}")
        if len(hashtags) == 12:
            break
    return hashtags


def build_final_title(
    gemini_title: str,
    hashtags: object = None,
    *,
    include_shorts: bool = False,
) -> str:
    fixed = _read_fixed(FIXED_TITLE_PATH)
    title_hashtags = format_hashtags(hashtags)[:TITLE_HASHTAG_COUNT]
    if title_hashtags or include_shorts:
        suffix_parts = [part for part in (fixed, *title_hashtags) if part]
        if include_shorts and "#shorts" not in {part.casefold() for part in title_hashtags}:
            suffix_parts.append("#Shorts")
        suffix = " ".join(suffix_parts)
        if len(suffix) > YOUTUBE_TITLE_MAX:
            suffix = suffix[-YOUTUBE_TITLE_MAX:].lstrip()
        title = str(gemini_title or "").strip()
        title_room = max(0, YOUTUBE_TITLE_MAX - len(suffix) - (1 if title else 0))
        prefix = title[:title_room].rstrip()
        return " ".join(part for part in (prefix, suffix) if part)[:YOUTUBE_TITLE_MAX]

    if not fixed:
        return gemini_title[:YOUTUBE_TITLE_MAX]
    combined = f"{gemini_title} {fixed}".strip()
    if len(combined) <= YOUTUBE_TITLE_MAX:
        return combined
    # لو تجاوز الحد، نقلّم عنوان جيمناي ونحافظ على التوقيع الثابت كاملاً
    room = YOUTUBE_TITLE_MAX - len(fixed) - 1
    if room <= 0:
        return fixed[:YOUTUBE_TITLE_MAX]
    return f"{gemini_title[:room].rstrip()} {fixed}"


def _clean_handle(value: str | None) -> str:
    value = unquote(str(value or "")).strip().strip("/")
    if "://" in value:
        parsed = urlparse(value)
        value = parsed.path.strip("/").split("/", 1)[0] if parsed.path else ""
    if value.startswith("@"):
        value = value[1:]
    return value.strip().strip("/")


def _is_instagram_url(url: str) -> bool:
    host = (urlparse(str(url or "")).hostname or "").lower().removeprefix("www.")
    return host == "instagram.com" or host.endswith(".instagram.com")


def _instagram_handle_from_url(url: str) -> str:
    if not _is_instagram_url(url):
        return ""
    parts = [unquote(part) for part in urlparse(url).path.split("/") if part]
    if not parts:
        return ""
    reserved = {
        "accounts", "about", "direct", "directory", "emails", "explore",
        "legal", "press", "privacy", "session", "stories", "tags", "tv",
        "web", "challenge", "reel", "reels", "p",
    }
    candidate = parts[0].lstrip("@")
    if candidate.lower() in reserved or candidate.isdigit() or not re.fullmatch(
        r"[A-Za-z0-9._]{1,30}", candidate
    ):
        return ""
    return candidate


def _looks_like_username(value: str | None) -> bool:
    value = _clean_handle(value)
    return bool(value and not value.isdigit() and re.fullmatch(r"[A-Za-z0-9._]{1,30}", value))


def _nested_username(info: dict) -> str:
    for key in ("user", "owner", "author", "account"):
        nested = info.get(key)
        if isinstance(nested, dict):
            for username_key in ("username", "user_name", "handle", "login"):
                value = nested.get(username_key)
                if _looks_like_username(value):
                    return _clean_handle(value)
    return ""


def source_username_from_info(info: dict | None) -> str:
    """استخرج username بالترتيب: URL، metadata، ربط ID، ثم Unknown."""
    info = info or {}
    urls = tuple(str(info.get(key) or "") for key in (
        "uploader_url", "channel_url", "webpage_url", "original_url"
    ))
    for url in urls:
        value = _instagram_handle_from_url(url) if _is_instagram_url(url) else ""
        if value:
            return value
        match = re.search(r"/(?:@|channel/|user/|c/)([^/?#]+)", url)
        value = _clean_handle(match.group(1)) if match else ""
        if value and not value.startswith("UC") and not value.isdigit():
            return value
    for key in (
        "username", "user_name", "uploader", "channel", "handle",
        "channel_handle", "uploader_id",
    ):
        value = _clean_handle(info.get(key))
        if _looks_like_username(value) and not value.startswith("UC"):
            return value
    value = _nested_username(info)
    return value or UNKNOWN_USERNAME


def source_handle_from_info(info: dict | None) -> str:
    username = source_username_from_info(info)
    return "" if username == UNKNOWN_USERNAME else username


def source_attribution(source_handle: str | None = None, source_url: str | None = None) -> str:
    """أنشئ سطر الإسناد المطلوب، مع رابط المصدر إذا تعذر استخراج الـ handle."""
    handle = _clean_handle(source_handle)
    if handle:
        return f"📌 المصدر: هذا المقطع مأخوذ من قناة @{handle}."
    if source_url:
        return f"📌 المصدر: هذا المقطع مأخوذ من الحساب الأصلي: {source_url}"
    return "📌 المصدر: هذا المقطع مأخوذ من الحساب الأصلي، والحقوق محفوظة لأصحابه."


def build_final_description(
    gemini_description: str,
    source_handle: str | None = None,
    source_url: str | None = None,
) -> str:
    fixed = _read_fixed(FIXED_DESCRIPTION_PATH)
    attribution = source_attribution(source_handle, source_url)
    parts = [part for part in (gemini_description.strip(), attribution, fixed) if part]
    return "\n\n".join(parts)[:YOUTUBE_DESCRIPTION_MAX]
