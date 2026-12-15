"""추천 알고리즘만 모아 둔 파일 (화면 코드는 app.py, 유튜브 연결은 youtube.py)

추천 순서
1) 후보 모으기 : 고른 일상 키워드(해시태그)로 유튜브에서 진짜 영상을 검색한다
                 (API 키가 없으면 videos.json의 예시 영상을 쓴다)
2) 점수 매기기 : 고른 해시태그 일치 + 내 시청 기록(선호도) + 인기도(다른 사람 반응, 조회수)
3) 분량 맞추기 : 총 시간이 최소~최대 범위에 들어가면서 점수 합이 가장 큰 영상 묶음을 고른다 (0/1 배낭 문제)
"""
import json
import math
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import youtube as yt

BASE = Path(__file__).parent
VIDEO_FILE = BASE / "videos.json"
HISTORY_FILE = BASE / "history.json"

# 점수 가중치 (발표 때 바꿔 가며 실험해 볼 값들)
W_TAG = 2.0         # 지금 고른 해시태그와 얼마나 겹치는지
W_PREF = 0.6        # 내 취향(시청 기록)과 얼마나 맞는지
W_POP = 0.4         # 인기도 (다른 참여자 좋아요 + 유튜브 조회수)
SWITCH_COST = 0.15  # 영상 하나 넘어갈 때마다 빼는 점수 (짧은 영상만 잔뜩 뽑히는 걸 막음)
NO_TAG_LIMIT = 3    # 해시태그를 안 골랐을 때 대신 검색할 키워드 수 (검색 횟수 아끼기)

CATEGORIES = ["게임", "음악", "공부", "먹방·요리", "뷰티·패션", "과학·기술", "운동", "예능"]
# 일상 키워드 해시태그: 태그 → (유튜브 검색어, 어울리는 카테고리)
LIFE = {
    "시험기간":     ("시험기간 공부 자극 영상", ["공부"]),
    "벼락치기":     ("시험 벼락치기 개념 정리", ["공부"]),
    "수행평가":     ("수행평가 꿀팁 고등학생", ["공부"]),
    "동기부여":     ("공부 동기부여 영상", ["공부"]),
    "갓생":         ("갓생 루틴 브이로그", ["공부"]),
    "집중안될때":   ("집중력 높이는 공부 음악", ["음악", "공부"]),
    "방학계획":     ("방학 갓생 브이로그", ["공부", "예능"]),
    "진로고민":     ("직업 인터뷰 브이로그", ["과학·기술", "공부"]),
    "새벽감성":     ("새벽 감성 플레이리스트", ["음악"]),
    "비오는날":     ("비 오는 날 듣기 좋은 노래", ["음악"]),
    "월요일아침":   ("월요일 아침 신나는 노래", ["음악"]),
    "신나는노래":   ("신나는 노래 모음", ["음악"]),
    "위로노래":     ("위로가 되는 노래", ["음악"]),
    "운동노래":     ("운동할 때 듣는 노래", ["음악", "운동"]),
    "노동요":       ("청소할 때 듣는 노동요", ["음악"]),
    "드라이브노래": ("드라이브 노래 플레이리스트", ["음악"]),
    "잠안올때":     ("잠 안 올 때 듣는 영상", ["음악", "과학·기술"]),
    "혼밥":         ("혼밥 먹방", ["먹방·요리"]),
    "야식":         ("야식 먹방", ["먹방·요리"]),
    "간식먹방":     ("간식 먹방", ["먹방·요리"]),
    "편의점꿀조합": ("편의점 꿀조합", ["먹방·요리"]),
    "카페투어":     ("카페 투어 브이로그", ["먹방·요리"]),
    "간단요리":     ("10분 간단 요리", ["먹방·요리"]),
    "등교준비":     ("등교 준비 5분 메이크업", ["뷰티·패션"]),
    "겨울코디":     ("학생 겨울 코디", ["뷰티·패션"]),
    "주말약속":     ("주말 약속 코디", ["뷰티·패션"]),
    "가성비템":     ("학생 가성비 화장품 추천", ["뷰티·패션"]),
    "거북목":       ("거북목 스트레칭", ["운동"]),
    "방구석홈트":   ("10분 홈트", ["운동"]),
    "자기전스트레칭": ("자기 전 스트레칭", ["운동"]),
    "명상":         ("긴장 풀리는 명상", ["운동"]),
    "스트레스해소": ("스트레스 풀리는 웃긴 영상", ["예능"]),
    "친구랑같이":   ("친구랑 보기 좋은 예능", ["예능"]),
    "가족예능":     ("가족이랑 보기 좋은 예능", ["예능"]),
    "예능클립":     ("예능 레전드 클립", ["예능"]),
    "웃참":         ("웃참 챌린지", ["예능"]),
    "멍때리기":     ("멍때리기 좋은 영상", ["예능", "과학·기술"]),
    "힐링영상":     ("힐링 영상 자연 풍경", ["예능"]),
    "동물영상":     ("귀여운 동물 영상", ["예능"]),
    "여행브이로그": ("국내 여행 브이로그", ["예능"]),
    "게임한판":     ("게임 하이라이트", ["게임"]),
    "공포게임":     ("공포게임 실황", ["게임"]),
    "마크":         ("마인크래프트 건축", ["게임"]),
    "궁금한과학":   ("신기한 과학 상식", ["과학·기술"]),
    "AI뉴스":       ("AI 최신 소식 쉽게 설명", ["과학·기술"]),
}

# 상황: 묶음 → 상황 → (문장에서 알아볼 단어들, 어울리는 해시태그)
SIT_GROUPS = {
    "언제·어디서": {
        "등굣길·버스·지하철": (["등교", "등굣길", "버스", "지하철", "통학", "아침에학교"], ["월요일아침", "동기부여", "AI뉴스", "비오는날", "신나는노래"]),
        "쉬는 시간": (["쉬는시간", "10분남", "잠깐"], ["웃참", "거북목", "게임한판", "궁금한과학", "편의점꿀조합"]),
        "점심시간": (["점심"], ["혼밥", "친구랑같이", "수행평가", "진로고민", "예능클립"]),
        "학교 끝나고": (["하교", "학교끝", "학원가기전", "방과후"], ["간식먹방", "게임한판", "편의점꿀조합", "예능클립"]),
        "자기 전": (["자기전", "잠자기", "잠이안", "잠안와", "못자", "침대", "누워", "밤에"], ["잠안올때", "새벽감성", "자기전스트레칭", "공포게임", "야식"]),
        "새벽": (["새벽"], ["새벽감성", "멍때리기", "잠안올때", "야식"]),
        "주말": (["주말", "토요일", "일요일", "쉬는날"], ["주말약속", "카페투어", "여행브이로그", "마크", "가족예능"]),
        "방학": (["방학"], ["방학계획", "갓생", "마크", "방구석홈트", "진로고민"]),
    },
    "뭐 하면서": {
        "공부하면서": (["공부하", "자습", "야자", "독서실", "스카", "스터디카페", "숙제"], ["집중안될때", "시험기간", "갓생"]),
        "시험 전날": (["시험전날", "내일시험", "벼락치기", "시험공부"], ["벼락치기", "시험기간", "동기부여", "거북목"]),
        "시험 끝난 날": (["시험끝", "시험이끝", "시험망", "시험봤"], ["스트레스해소", "친구랑같이", "게임한판", "야식", "예능클립"]),
        "밥 먹으면서": (["밥먹", "먹으면서", "식사", "혼밥"], ["혼밥", "예능클립", "웃참", "간단요리"]),
        "씻거나 준비할 때": (["씻", "샤워", "준비하", "화장"], ["신나는노래", "등교준비", "월요일아침"]),
        "운동할 때": (["운동", "헬스", "런닝", "달리기", "산책", "걷"], ["운동노래", "방구석홈트", "신나는노래"]),
        "청소·정리할 때": (["청소", "정리", "치우"], ["노동요", "신나는노래"]),
        "긴 이동 중": (["여행", "기차", "차안", "고속버스", "비행기", "이동"], ["드라이브노래", "여행브이로그", "예능클립", "새벽감성"]),
    },
    "기분": {
        "심심할 때": (["심심", "할게없", "지루", "노잼"], ["웃참", "궁금한과학", "마크", "멍때리기", "동물영상"]),
        "우울할 때": (["우울", "슬퍼", "슬프", "힘들", "기분안좋", "울적", "속상"], ["위로노래", "힐링영상", "동물영상"]),
        "스트레스 받을 때": (["스트레스", "짜증", "화나", "빡"], ["스트레스해소", "방구석홈트", "공포게임", "신나는노래"]),
        "졸릴 때": (["졸려", "졸리", "잠깨", "피곤"], ["신나는노래", "웃참", "거북목"]),
        "의욕 없을 때": (["의욕", "동기", "하기싫", "귀찮", "무기력"], ["동기부여", "갓생", "위로노래"]),
        "긴장될 때": (["긴장", "불안", "떨려", "발표", "면접"], ["명상", "위로노래", "힐링영상"]),
        "신날 때": (["신나", "기분좋", "행복", "설레"], ["신나는노래", "친구랑같이", "주말약속"]),
    },
    "누구랑": {
        "혼자": (["혼자"], ["멍때리기", "새벽감성", "혼밥", "공포게임"]),
        "친구랑": (["친구"], ["친구랑같이", "웃참", "공포게임", "게임한판"]),
        "가족이랑": (["가족", "엄마", "아빠", "동생", "언니", "오빠", "누나"], ["가족예능", "간단요리", "동물영상"]),
    },
}
SITS = {name: v for group in SIT_GROUPS.values() for name, v in group.items()}


def match_situations(text):
    """'시험 끝나서 심심해' 같은 문장에서 해당하는 상황들을 찾는다"""
    t = (text or "").replace(" ", "")
    return [name for name, (words, _) in SITS.items() if any(w in t for w in words)]


def minutes_in(text):
    """문장 속 '30분', '1시간' 같은 시간을 분으로 (없으면 None)"""
    import re
    t = (text or "").replace(" ", "")
    h = re.search(r"(\d+)시간", t)
    m = re.search(r"(\d+)분", t)
    total = (int(h.group(1)) * 60 if h else 0) + (int(m.group(1)) if m else 0)
    return total or None


# 이맘때 키워드: 달마다 학생들이 실제로 겪는 일
SEASON = {
    1: ["겨울방학", "새해계획", "방학특강"],
    2: ["설날", "졸업식", "새학기준비"],
    3: ["새학기", "3월모의고사", "반배정"],
    4: ["중간고사", "벚꽃", "봄코디"],
    5: ["체육대회", "축제", "수행평가폭탄"],
    6: ["기말고사", "6월모의고사", "장마"],
    7: ["여름방학", "기말고사끝", "바캉스"],
    8: ["개학", "여름방학", "폭염"],
    9: ["추석", "2학기", "9월모의고사"],
    10: ["중간고사", "할로윈", "가을코디"],
    11: ["수능", "빼빼로데이", "첫눈"],
    12: ["기말고사", "크리스마스", "겨울방학", "연말결산"],
}

# 카테고리를 골랐을 때 검색어 뒤에 붙일 말 (예: #크리스마스 + 음악 → "크리스마스 노래")
CAT_WORD = {"게임": "게임", "음악": "노래", "공부": "공부", "먹방·요리": "먹방", "뷰티·패션": "코디",
            "과학·기술": "과학", "운동": "운동", "예능": "예능"}

# 유튜브 자체 카테고리 번호 → 우리 카테고리
YT_CAT = {"10": "음악", "20": "게임", "24": "예능", "23": "예능", "1": "예능", "27": "공부",
          "28": "과학·기술", "26": "뷰티·패션", "17": "운동", "22": "예능", "19": "먹방·요리"}

# 인기 급상승에서 해시태그를 뽑을 때 버리는 너무 흔한 말
STOP = {"shorts", "short", "쇼츠", "youtube", "유튜브", "youtubeshorts", "video", "official", "mv",
        "music", "vlog", "브이로그", "funny", "fyp", "viral", "trending", "kpop", "korea", "한국"}


# ---------- 기록 저장 ----------
def load_videos():
    return json.loads(VIDEO_FILE.read_text(encoding="utf-8"))


def load_history():
    if HISTORY_FILE.exists():
        return json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
    return {}


def save_history(history):
    HISTORY_FILE.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")


def user_record(history, nick):
    r = history.setdefault(nick, {})
    for k in ("liked", "disliked", "watched"):
        r.setdefault(k, [])
    r.setdefault("info", {})  # 영상 id → 제목·채널·카테고리·태그 (취향 계산에 씀)
    return r


def mark(nick, v, action):
    """봤어요/좋아요/별로를 기록한다"""
    history = load_history()
    r = user_record(history, nick)
    vid = v["id"]
    r["info"][vid] = {"title": v["title"], "channel": v.get("channel", ""),
                      "category": v["category"], "tags": v["tags"]}
    if vid not in r["watched"] and action in ("watched", "liked"):
        r["watched"].append(vid)
    if action == "liked":
        r["liked"].append(vid)
        if vid in r["disliked"]:
            r["disliked"].remove(vid)
    if action == "disliked":
        r["disliked"].append(vid)
        if vid in r["liked"]:
            r["liked"].remove(vid)
    save_history(history)


# ---------- 1) 후보 모으기 ----------
def tag_options(mode, categories=None, situations=None):
    """일상 키워드 중 고른 카테고리(또는 상황들)에 맞는 것"""
    if mode == "카테고리":
        return [t for t, (_, cs) in LIFE.items() if set(cs) & set(categories or [])]
    # 상황이 여러 개면 각 상황의 첫 번째 태그부터 번갈아 섞는다 (한 상황 태그만 앞에 몰리지 않게)
    lists = [SITS[s][1] for s in situations or []]
    out = []
    for i in range(max((len(l) for l in lists), default=0)):
        for l in lists:
            if i < len(l) and l[i] not in out:
                out.append(l[i])
    return out


def season_tags(month=None):
    """지금 달에 맞는 키워드 (컴퓨터 날짜 기준)"""
    return SEASON[month or datetime.now(timezone(timedelta(hours=9))).month]


def trending_tags(mode="상황", categories=None, n=12):
    """인기 급상승 영상들에 실제로 달린 태그 중 많이 겹치는 것 = 지금 뜨는 해시태그"""
    vids = yt.trending()
    if mode == "카테고리" and categories:
        same = [v for v in vids if YT_CAT.get(v["yt_category"]) in categories]
        vids = same or vids  # 그 카테고리 급상승 영상이 없으면 전체에서
    count, first = Counter(), {}
    for rank, v in enumerate(vids):
        seen = set()
        for t in v["yt_tags"]:
            t = t.strip().replace(" ", "")
            key = t.lower()
            if (key in STOP or key in seen or not 2 <= len(t) <= 15 or t.isdigit()
                    or t.lower() == v["channel"].replace(" ", "").lower()):
                continue
            seen.add(key)
            count[t] += 1
            first.setdefault(t, rank)
    return sorted(count, key=lambda t: (-count[t], first[t]))[:n]


def all_tags(include_trending=False):
    """해시태그 검색용: 일상 키워드 + 1년치 이맘때 키워드 (+ 지금 뜨는 해시태그)"""
    out = list(LIFE) + [t for m in sorted(SEASON) for t in SEASON[m]]
    if include_trending:
        try:
            out += trending_tags(n=30)
        except yt.YouTubeError:
            pass
    return list(dict.fromkeys(out))


def find_tags(text, include_trending=False):
    """'축구, 다이어트' 처럼 쓴 말로 해시태그를 찾는다.
    돌려주는 값: (이미 있는 비슷한 태그들, 새로 만들 태그들)"""
    words = [w.strip().lstrip("#").replace(" ", "") for w in (text or "").replace("#", ",").split(",")]
    words = [w for w in words if w]
    pool = all_tags(include_trending)
    found, new = [], []
    for w in words:
        same = [t for t in pool if w.lower() in t.lower() or t.lower() in w.lower()]
        found += [t for t in same if t not in found]
        if w not in pool:
            new.append(w)
    return found, new


def real_mode():
    return bool(yt.api_key())


def query_for(tag, mode, categories):
    """해시태그 하나를 유튜브 검색어로 바꾼다"""
    if tag in LIFE:
        return LIFE[tag][0]
    if mode == "카테고리" and categories:
        return f"{tag} {CAT_WORD[categories[0]]}"
    return tag


def get_candidates(mode, categories, situations, tags, query=None, raw_tags=()):
    """query = 검색창에 직접 쓴 말. 검색어도 해시태그 하나처럼 취급한다
    raw_tags = 사용자가 직접 써 넣은 해시태그: 카테고리 말을 붙이지 않고 쓴 그대로 검색한다"""
    if real_mode():
        use = list(tags or [])
        if not use and not query:
            use = tag_options(mode, categories, situations)[:NO_TAG_LIMIT]
        searches = [(t, t if t in raw_tags or t in CATEGORIES else query_for(t, mode, categories)) for t in use]
        if query:
            searches.append((query, query))  # 검색어는 카테고리 말을 붙이지 않고 그대로 검색
        found = {}
        for t, q in searches:
            for v in yt.search(q):
                if mode == "카테고리" and categories and t != query and t not in raw_tags:
                    cat = next((c for c in categories if t in LIFE and c in LIFE[t][1]), categories[0])
                else:
                    cat = YT_CAT.get(v.get("yt_category"), LIFE[t][1][0] if t in LIFE else "예능")
                x = found.setdefault(v["id"], {**v, "category": cat, "tags": []})
                if t not in x["tags"]:
                    x["tags"].append(t)
        # 다른 키워드로 찾은 영상이라도 제목이나 영상 태그에 고른 키워드가 들어 있으면 그 태그도 붙인다
        for x in found.values():
            text = (x["title"] + " " + " ".join(x.get("yt_tags", []))).replace(" ", "").lower()
            for t, _ in searches:
                if t not in x["tags"] and t.replace(" ", "").lower() in text:
                    x["tags"].append(t)
        return list(found.values())

    # 예시 모드: videos.json에서 거르기
    videos = load_videos()
    if mode == "카테고리":
        out = [v for v in videos if v["category"] in (categories or [])]
    else:
        sit_tags = set(tag_options(mode, None, situations))
        out = [v for v in videos if set(v["tags"]) & sit_tags]
    if tags:
        # 태그가 직접 붙어 있거나, 제목·카테고리에 그 말이 들어 있으면 (직접 만든 해시태그용) 통과
        kept = []
        for v in out:
            text = (v["title"] + v["category"]).replace(" ", "").lower()
            extra = [t for t in tags if t not in v["tags"] and t.replace(" ", "").lower() in text]
            if set(v["tags"]) & set(tags) or extra:
                kept.append({**v, "tags": v["tags"] + extra})
        out = kept
    if query:  # 검색어는 카테고리·상황과 상관없이 전체 영상에서 제목·태그로 찾는다
        q = query.replace(" ", "").lower()
        ids = {v["id"] for v in out}
        for v in videos:
            text = (v["title"] + v["category"] + "".join(v["tags"])).replace(" ", "").lower()
            if q in text:
                if v["id"] in ids:
                    out = [x if x["id"] != v["id"] else {**x, "tags": x["tags"] + [query]} for x in out]
                else:
                    out.append({**v, "tags": v["tags"] + [query]})
    return out


# ---------- 2) 점수 매기기 ----------
def taste_profile(rec):
    """좋아요 누른 영상의 카테고리·태그·채널을 세어서 취향을 숫자로 만든다"""
    cat, tag, ch = Counter(), Counter(), Counter()
    for vid in rec["liked"]:
        m = rec["info"].get(vid)
        if m:
            cat[m["category"]] += 1
            tag.update(m["tags"])
            if m["channel"]:
                ch[m["channel"]] += 1
    for vid in rec["disliked"]:
        m = rec["info"].get(vid)
        if m:
            cat[m["category"]] -= 1
            tag.subtract(m["tags"])
    return cat, tag, ch, max(len(rec["liked"]), 1)


def score_video(v, prof, history, nick, chosen):
    cat, tag, ch, n = prof
    # 선호도: 좋아요한 영상들과 같은 카테고리·태그 비율 + 좋아요한 채널이면 보너스
    pref = (0.5 * cat[v["category"]] / n
            + 0.3 * sum(tag[t] for t in v["tags"]) / (n * len(v["tags"]))
            + 0.2 * (1 if v.get("channel") and ch[v["channel"]] > 0 else 0))

    # 인기도: 다른 참여자 좋아요 비율 + 유튜브 조회수(천만 회면 만점, 로그 스케일)
    others = [r for name, r in history.items() if name != nick]
    friends = (sum((v["id"] in r.get("liked", [])) - (v["id"] in r.get("disliked", [])) for r in others) / len(others)
               if others else 0.0)
    if v.get("views"):
        pop = 0.5 * friends + 0.5 * min(math.log10(v["views"] + 1) / 7, 1)
    else:
        pop = friends

    # 지금 고른 해시태그 일치도 (제곱: 고른 태그를 많이 맞힐수록 점수가 훨씬 커짐)
    hit = [t for t in v["tags"] if chosen and t in chosen]
    tag_match = (len(hit) / len(chosen)) ** 2 if chosen else 0.0

    score = 0.5 + W_TAG * tag_match + W_PREF * pref + W_POP * pop
    return score, pref, friends, hit


def views_text(n):
    return f"{n / 10000:.0f}만 회" if n >= 10000 else f"{n:,}회"


def reason(v, pref, friends, hit, prof, history, nick):
    cat, tag, ch, n = prof
    if hit and len(hit) >= 2:
        return "고른 해시태그 " + " ".join("#" + t for t in hit) + " 모두에 해당하는 영상이에요"
    if v.get("channel") and ch[v["channel"]] > 0:
        return f"좋아요를 누른 적 있는 '{v['channel']}' 채널 영상이에요"
    if pref > 0:
        top = [t for t in v["tags"] if tag[t] > 0]
        if top:
            return f"내가 좋아요한 영상들처럼 #{top[0]} 영상이에요"
        return f"좋아요를 많이 누른 '{v['category']}' 카테고리예요"
    if friends > 0:
        fans = [name for name, r in history.items() if name != nick and v["id"] in r.get("liked", [])]
        return f"다른 참여자 {len(fans)}명이 좋아했어요"
    if v.get("views", 0) >= 1_000_000:
        return f"조회수 {views_text(v['views'])}의 인기 영상이에요"
    if hit:
        return f"고른 #{hit[0]} 키워드로 찾은 영상이에요"
    return "조건에 맞는 영상이에요"


# ---------- 3) 분량 맞추기 (0/1 배낭 문제) ----------
def fit_time(items, lo, hi):
    """items = [(분, 점수, 영상)], 총 시간이 lo분 이상 hi분 이하가 되게 고른다.
    dp[t] = 딱 t분이 되게 골랐을 때 얻을 수 있는 최대 점수 (만들 수 없는 시간은 None)"""
    dp = [None] * (hi + 1)
    dp[0] = 0.0
    pick = [[] for _ in range(hi + 1)]
    for m, s, v in items:
        value = s - SWITCH_COST
        if value <= 0 or m > hi:
            continue
        for t in range(hi, m - 1, -1):  # 뒤에서부터 돌아야 같은 영상을 두 번 안 넣음
            if dp[t - m] is not None and (dp[t] is None or dp[t - m] + value > dp[t]):
                dp[t] = dp[t - m] + value
                pick[t] = pick[t - m] + [v]
    ok = [t for t in range(max(lo, 1), hi + 1) if dp[t] is not None]
    if not ok:
        return []
    best = max(ok, key=lambda t: dp[t])
    return pick[best]


def recommend(nick, mode, time_range, categories=None, situations=None, skip_watched=True, tags=None,
              query=None, video_len=(1, 999), raw_tags=()):
    """time_range = (최소, 최대) 총 시청 시간, video_len = (최소, 최대) 영상 한 개 길이"""
    history = load_history()
    rec = user_record(history, nick)
    query = (query or "").strip()

    cands = get_candidates(mode, categories, situations, tags, query, raw_tags)
    cands = [v for v in cands if v["id"] not in rec["disliked"]
             and video_len[0] <= v["minutes"] <= video_len[1]]
    if skip_watched:
        cands = [v for v in cands if v["id"] not in rec["watched"]]

    chosen_tags = list(tags or []) + ([query] if query else [])
    prof = taste_profile(rec)
    items, info = [], {}
    for v in cands:
        s, pref, friends, hit = score_video(v, prof, history, nick, chosen_tags)
        items.append((v["minutes"], s, v))
        why = reason(v, pref, friends, hit, prof, history, nick)
        if query and query in hit and len(hit) == 1:
            why = f"검색어 '{query}' 검색 결과에 나온 영상이에요"
        info[v["id"]] = {"score": s, "hit": hit, "why": why}

    chosen = fit_time(items, *time_range)
    chosen.sort(key=lambda v: info[v["id"]]["score"], reverse=True)
    picked = {v["id"] for v in chosen}
    rest = sorted((v for v in cands if v["id"] not in picked), key=lambda v: -info[v["id"]]["score"])
    return ([(v, info[v["id"]]) for v in chosen], recommend_channels(cands, info, rec),
            [(v, info[v["id"]]) for v in rest])  # 마지막 = 더보기용 나머지 후보


def recommend_channels(cands, info, rec, n=3):
    """후보 영상 점수를 채널별로 모아서, 이 조건에 잘 맞는 영상을 꾸준히 올리는 채널을 고른다"""
    ch = {}
    for v in cands:
        if not v.get("channel_id"):
            continue
        c = ch.setdefault(v["channel_id"], {"name": v["channel"], "scores": [], "tags": Counter(), "views": 0})
        c["scores"].append(info[v["id"]]["score"])
        c["tags"].update(v["tags"])
        c["views"] += v.get("views", 0)
    liked_ch = {m["channel"] for i, m in rec["info"].items() if i in rec["liked"]}
    out = []
    for cid, c in ch.items():
        top = sorted(c["scores"], reverse=True)[:3]
        # 점수 높은 영상 3개 평균 + 후보에 여러 번 나온 채널 보너스
        s = sum(top) / len(top) + 0.2 * (len(c["scores"]) - 1)
        out.append({"name": c["name"], "url": "https://www.youtube.com/channel/" + cid, "score": s,
                    "count": len(c["scores"]), "tags": [t for t, _ in c["tags"].most_common(3)],
                    "liked": c["name"] in liked_ch})
    return sorted(out, key=lambda c: -c["score"])[:n]
