"""상황 문장 이해하기 (형태소 분석)

'아이유 노래 듣고 싶은데 비가 와서 좀 우울해' 같은 긴 문장을
  상황   : 우울할 때
  해시태그: #비오는날
  검색어 : 아이유 노래
  시간   : (없음)
으로 나눈다.

순서
1) 형태소 분석기(kiwipiepy)로 문장을 낱말로 쪼개고, 원래 모양(기본형)으로 바꾼다  예) 졸려 → 졸리, 슬퍼서 → 슬프
2) 낱말마다 '상황 사전'과 '해시태그 사전'을 찾아본다
3) 어디에도 안 걸린 이름·명사(아이유, 노래, 수학…)는 유튜브 검색어로 쓴다
4) '20분', '1시간' 같은 숫자는 볼 시간으로 쓴다
"""
import re

import recommender as rc

# 기본형 낱말 → 상황 (문장에 이 낱말이 나오면 그 상황 점수 +1)
WORD_SIT = {
    "잠": "자기 전", "침대": "자기 전", "밤": "자기 전", "눕": "자기 전", "자": "자기 전",
    "새벽": "새벽",
    "버스": "등굣길·버스·지하철", "지하철": "등굣길·버스·지하철", "등교": "등굣길·버스·지하철", "통학": "등굣길·버스·지하철",
    "쉬는시간": "쉬는 시간", "점심": "점심시간", "점심시간": "점심시간",
    "하교": "학교 끝나고", "방과후": "학교 끝나고", "학원": "학교 끝나고",
    "주말": "주말", "토요일": "주말", "일요일": "주말",
    "방학": "방학",
    "자습": "공부하면서", "야자": "공부하면서", "독서실": "공부하면서", "숙제": "공부하면서", "스카": "공부하면서",
    "벼락치기": "시험 전날",
    "밥": "밥 먹으면서", "식사": "밥 먹으면서", "먹": "밥 먹으면서", "혼밥": "밥 먹으면서",
    "샤워": "씻거나 준비할 때", "씻": "씻거나 준비할 때", "화장": "씻거나 준비할 때",
    "운동": "운동할 때", "헬스": "운동할 때", "산책": "운동할 때", "달리기": "운동할 때", "걷": "운동할 때",
    "청소": "청소·정리할 때", "정리": "청소·정리할 때", "치우": "청소·정리할 때",
    "여행": "긴 이동 중", "기차": "긴 이동 중", "비행기": "긴 이동 중", "이동": "긴 이동 중",
    "심심": "심심할 때", "지루": "심심할 때", "노잼": "심심할 때",
    "우울": "우울할 때", "슬프": "우울할 때", "힘들": "우울할 때", "속상": "우울할 때", "울적": "우울할 때", "외롭": "우울할 때",
    "스트레스": "스트레스 받을 때", "짜증": "스트레스 받을 때", "화나": "스트레스 받을 때", "빡치": "스트레스 받을 때",
    "졸리": "졸릴 때", "피곤": "졸릴 때",
    "귀찮": "의욕 없을 때", "의욕": "의욕 없을 때", "무기력": "의욕 없을 때", "싫": "의욕 없을 때",
    "긴장": "긴장될 때", "불안": "긴장될 때", "떨리": "긴장될 때", "발표": "긴장될 때", "면접": "긴장될 때",
    "신나": "신날 때", "행복": "신날 때", "설레": "신날 때",
    "혼자": "혼자",
    "친구": "친구랑",
    "가족": "가족이랑", "엄마": "가족이랑", "아빠": "가족이랑", "동생": "가족이랑", "언니": "가족이랑", "오빠": "가족이랑", "누나": "가족이랑",
}

# 기본형 낱말 → 해시태그 (상황보다 더 구체적인 것)
WORD_TAG = {
    "비": "비오는날", "장마": "비오는날", "웃기": "웃참", "웃": "웃참",
    "고양이": "동물영상", "강아지": "동물영상", "동물": "동물영상",
    "다이어트": "방구석홈트", "홈트": "방구석홈트", "거북목": "거북목", "목": "거북목", "어깨": "거북목",
    "야식": "야식", "편의점": "편의점꿀조합", "카페": "카페투어", "요리": "간단요리",
    "마크": "마크", "마인크래프트": "마크", "공포": "공포게임", "게임": "게임한판",
    "진로": "진로고민", "꿈": "진로고민", "직업": "진로고민", "AI": "AI뉴스", "인공지능": "AI뉴스",
    "과학": "궁금한과학", "우주": "궁금한과학", "코디": "겨울코디", "화장품": "가성비템",
    "동기": "동기부여", "자극": "동기부여", "갓생": "갓생", "집중": "집중안될때", "명상": "명상",
    "크리스마스": "크리스마스", "기말고사": "기말고사", "중간고사": "중간고사", "수능": "수능",
}

# 검색어로 쓰기엔 너무 흔하거나 뜻이 없는 낱말
STOP = {"거", "것", "게", "때", "좀", "그냥", "진짜", "너무", "오늘", "내일", "지금", "요즘", "나", "저", "우리",
        "영상", "유튜브", "추천", "볼", "보", "하", "있", "없", "되", "싶", "듣", "생각", "기분", "분", "시간",
        "정도", "중", "뭐", "무엇", "때문", "날", "번", "개", "쯤", "동안", "만", "시험", "공부", "학교",
        "고민", "저녁", "아침", "같이", "많이", "생각", "느낌", "마음", "사람"}


_kiwi = None


def _analyzer():
    """형태소 분석기는 처음 한 번만 불러온다 (1~2초 걸림)"""
    global _kiwi
    if _kiwi is None:
        from kiwipiepy import Kiwi
        _kiwi = Kiwi()
        # 분석기가 모르는 요즘 말은 한 낱말로 알려 준다 (안 하면 '브이로그'를 '브이 + 로그'로 자름)
        for w in ("브이로그", "먹방", "홈트", "웃참", "갓생", "스카", "노잼", "꿀조합", "플레이리스트",
                  "스터디윗미", "쇼츠", "마크", "롤", "로파이", "캐롤", "혼밥", "야자", "벼락치기"):
            _kiwi.add_user_word(w, "NNG")
    return _kiwi


def tokens(text):
    """(기본형, 품사) 목록. 분석기가 없으면 띄어쓰기로만 자른다"""
    try:
        return [(t.form, t.tag) for t in _analyzer().tokenize(text)]
    except Exception:
        return [(w, "NNG") for w in re.findall(r"[가-힣A-Za-z0-9]+", text)]


NEG = {"않", "안", "못", "말", "빼", "제외"}  # "없"은 빼: "영상 없나?"는 부정이 아니라 질문


def negated(toks, i):
    """i번째 낱말 뒤 3칸 안에 '않다·안·못·말고·빼고'가 오면 부정된 말 (예: 방해되지 않는, 공포 말고)"""
    return any(f in NEG for f, _ in toks[i + 1:i + 4])


def is_action(toks, i):
    """'방해되다', '정리하다'처럼 뒤에 하다·되다가 붙은 명사는 영상 주제가 아니라 행동"""
    return i + 1 < len(toks) and toks[i + 1][1] in ("XSV", "XSA")


def understand(text):
    text = (text or "").strip()
    if not text:
        return {"situations": [], "tags": [], "query": "", "minutes": None, "words": []}
    toks = tokens(text)
    lemmas = [f for f, _ in toks]

    # 1) 상황: 사전에 걸린 낱말 수로 점수
    score = {}
    used = set()
    for f, tag in toks:
        sit = WORD_SIT.get(f)
        if sit:
            score[sit] = score.get(sit, 0) + 1
            used.add(f)
    # 낱말 두 개가 같이 나와야 하는 경우
    if "시험" in lemmas and ("내일" in lemmas or "전날" in lemmas or "앞두" in lemmas):
        score["시험 전날"] = score.get("시험 전날", 0) + 2
    if "시험" in lemmas and any(w in lemmas for w in ("끝", "끝나", "망하", "망치", "보")):
        if "내일" not in lemmas:
            score["시험 끝난 날"] = score.get("시험 끝난 날", 0) + 2
    # '잠 자는 시간이 아깝다', '자기 싫다', '안 자고 싶다' → 자기 싫은 것: 잠 깨는 영상
    if ("잠" in lemmas or "자" in lemmas) and any(w in lemmas for w in ("아깝", "싫", "아쉽")) or \
            ("안" in lemmas and "자" in lemmas and "깨" not in lemmas and "오" not in lemmas):
        score["자기 전"] = 0
        score["졸릴 때"] = score.get("졸릴 때", 0) + 3
        score["새벽"] = score.get("새벽", 0) + 1
        score["의욕 없을 때"] = 0
    if "공부" in lemmas and "싫" not in lemmas:
        score["공부하면서"] = score.get("공부하면서", 0) + 1
    # 원래 쓰던 단어 목록(띄어쓰기 무시)도 함께 본다
    for name in rc.match_situations(text):
        score[name] = score.get(name, 0) + 1
    if "잠" in lemmas and "깨" in lemmas:  # '잠이 안 깨' 는 자기 전이 아니라 졸릴 때
        score["자기 전"] = 0
        score["졸릴 때"] = score.get("졸릴 때", 0) + 2
    situations = [s for s, n in sorted(score.items(), key=lambda x: -x[1]) if n > 0][:3]

    # 2) 해시태그: 낱말 사전 + 이미 있는 해시태그 이름과 같은 낱말
    known = set(rc.all_tags())
    tags = []
    for i, (f, _) in enumerate(toks):
        t = WORD_TAG.get(f) or (f if f in known else None)
        if t and negated(toks, i):  # '공포 말고' → #공포게임 안 넣음
            used.add(f)
            continue
        if t and t not in tags and t in known:
            tags.append(t)
            used.add(f)
    # '잠에 방해 안 되는', '조용한', '잔잔한' → 잠들기 좋은 영상
    if any(f in ("조용", "잔잔", "차분") for f in lemmas) or ("잠" in lemmas and "깨" not in lemmas and score.get("자기 전", 0) > 0
             and any(f in NEG for f in lemmas)):
        for t in ("잠안올때", "새벽감성"):
            if t not in tags:
                tags.append(t)

    # 3) 시간: '20분', '1시간 반'
    minutes = rc.minutes_in(text)

    # 4) 검색어: 어디에도 안 쓰인 고유명사·일반명사·외국어 (문장에 나온 순서대로, 3개까지)
    #    해시태그로 쓰인 낱말이라도 검색어 낱말 바로 옆에 붙어 있으면 같이 쓴다 (마크 건축, 공포 게임 실황)
    nouns = [(i, f) for i, (f, tag) in enumerate(toks) if tag in ("NNP", "NNG", "SL", "XR")]
    content = [(i, f) for i, f in nouns if f not in used and f not in STOP and (len(f) >= 2 or toks[i][1] != "NNG")
               and not negated(toks, i) and not (is_action(toks, i) and toks[i][1] != "NNP")]
    near = {i for i, _ in content}
    words = []
    for i, f in nouns:
        if f in words or f in STOP:
            continue
        if (i, f) in content or (f in used and (i - 1 in near or i + 1 in near) and f not in WORD_SIT
                                 and not negated(toks, i)):
            words.append(f)
    query = " ".join(words[:3]) if content else ""

    return {"situations": situations, "tags": tags, "query": query, "minutes": minutes, "words": words}
