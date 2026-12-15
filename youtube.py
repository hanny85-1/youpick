"""유튜브 Data API로 진짜 영상을 가져오는 부분

- api_key.txt 파일에 API 키 한 줄을 넣어 두면 진짜 유튜브 모드로 동작한다
- 검색은 하루 100번까지만 무료라서, 한 번 검색한 결과는 youtube_cache.json에 저장해 두고 재사용한다
  (검색 결과 24시간, 인기 급상승 1시간)
"""
import html
import json
import math
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = Path(__file__).parent
KEY_FILE = BASE / "api_key.txt"
CACHE_FILE = BASE / "youtube_cache.json"
API = "https://www.googleapis.com/youtube/v3/"


class YouTubeError(Exception):
    pass


def api_key():
    key = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if not key and KEY_FILE.exists():
        key = KEY_FILE.read_text(encoding="utf-8").strip()
    if not key:
        # Streamlit Cloud에 올렸을 때: Secrets 칸에 넣은 YOUTUBE_API_KEY를 읽는다
        try:
            import streamlit as st
            key = str(st.secrets.get("YOUTUBE_API_KEY", "")).strip()
        except Exception:
            pass
    return key


def _get(endpoint, params):
    url = API + endpoint + "?" + urllib.parse.urlencode({**params, "key": api_key()})
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "ignore")
        if "quotaExceeded" in body:
            raise YouTubeError("오늘 쓸 수 있는 유튜브 검색 횟수를 다 썼어요. 내일 오후 5시쯤(한국 시간) 다시 채워져요.")
        if "keyInvalid" in body or "API key not valid" in body:
            raise YouTubeError("API 키가 틀렸어요. api_key.txt를 확인해 주세요.")
        if e.code == 403:
            raise YouTubeError("이 API 키로는 YouTube Data API v3를 쓸 수 없어요. 구글 클라우드에서 'YouTube Data API v3'를 사용 설정했는지 확인해 주세요.")
        raise YouTubeError(f"유튜브 서버 오류 ({e.code})")
    except urllib.error.URLError:
        raise YouTubeError("인터넷 연결을 확인해 주세요.")


def _seconds(iso):
    """'PT12M30S' 같은 유튜브 영상 길이를 초로 바꾼다"""
    m = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", iso or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return ((d * 24 + h) * 60 + mi) * 60 + s


def _cached(key, hours, fetch):
    cache = {}
    if CACHE_FILE.exists():
        try:
            cache = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            cache = {}
    saved = cache.get(key)
    if saved and time.time() - saved["t"] < hours * 3600:
        return saved["videos"]
    videos = fetch()
    cache[key] = {"t": time.time(), "videos": videos}
    CACHE_FILE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    return videos


def _clean(items, min_sec=60):
    """유튜브 응답을 우리 프로그램이 쓰기 편한 모양으로 바꾼다 (1분 미만 쇼츠는 뺀다)"""
    out = []
    for it in items:
        sec = _seconds(it.get("contentDetails", {}).get("duration"))
        if sec < min_sec:
            continue
        sn = it["snippet"]
        title = html.unescape(sn.get("title", ""))
        text = title + " " + sn.get("description", "")[:300]
        out.append({
            "id": it["id"],
            "title": title,
            "channel": html.unescape(sn.get("channelTitle", "")),
            "channel_id": sn.get("channelId", ""),
            "yt_category": sn.get("categoryId", ""),
            "minutes": math.ceil(sec / 60),
            "views": int(it.get("statistics", {}).get("viewCount", 0)),
            "thumb": sn.get("thumbnails", {}).get("medium", {}).get("url", ""),
            "url": "https://www.youtube.com/watch?v=" + it["id"],
            # 영상에 달린 태그 + 제목·설명에 쓴 #해시태그 (지금 뜨는 해시태그를 뽑을 때 씀)
            "yt_tags": list(dict.fromkeys(sn.get("tags", []) + re.findall(r"#(\w+)", text))),
        })
    return out


def search(query, max_results=15):
    """검색어로 영상을 찾고, 길이·조회수까지 붙여서 돌려준다"""
    def fetch():
        found = _get("search", {"part": "snippet", "q": query, "type": "video", "maxResults": max_results,
                                "regionCode": "KR", "relevanceLanguage": "ko", "safeSearch": "strict"})
        ids = [it["id"]["videoId"] for it in found.get("items", []) if it.get("id", {}).get("videoId")]
        if not ids:
            return []
        detail = _get("videos", {"part": "snippet,contentDetails,statistics", "id": ",".join(ids)})
        return _clean(detail.get("items", []))
    return _cached("search:" + query, 24, fetch)


def trending():
    """한국 인기 급상승 영상 50개 (검색이 아니라서 할당량을 거의 안 씀)"""
    def fetch():
        d = _get("videos", {"part": "snippet,contentDetails,statistics", "chart": "mostPopular",
                            "regionCode": "KR", "maxResults": 50})
        return _clean(d.get("items", []), min_sec=0)
    return _cached("trending:KR", 1, fetch)
