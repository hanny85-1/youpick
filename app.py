"""실행: 터미널에서  streamlit run app.py"""
from collections import Counter
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))  # 서버가 외국에 있어도 한국 시간으로

import streamlit as st
import streamlit.components.v1 as components

import recommender as rc
from understand import understand
import youtube as yt

st.set_page_config(page_title="맞춤 영상 추천기", page_icon="▶", layout="centered")

# 크롬 자동 번역이 화면을 건드리면 'removeChild' 에러가 나서, 이 페이지는 한국어이고 번역하지 말라고 알려 준다
NO_TRANSLATE = """<script>
const d = (window.parent || window).document.documentElement;
d.lang = 'ko'; d.setAttribute('translate', 'no'); d.classList.add('notranslate');
</script>"""
try:
    st.html(NO_TRANSLATE, unsafe_allow_javascript=True)  # 새 버전 Streamlit
except TypeError:
    components.html(NO_TRANSLATE, height=0)  # 예전 버전 Streamlit


def esc(s):
    """제목에 들어 있는 *, _ 같은 기호가 굵은 글씨로 바뀌지 않게"""
    for ch in "\\*_`[]#":
        s = s.replace(ch, "\\" + ch)
    return s

st.title("지금 나한테 맞는 영상 추천")
st.caption("카테고리나 상황을 고르고, 지금 내 일상에 맞는 해시태그를 누르면 볼 시간에 맞춰 영상을 골라 줘요.")

# ---------- 옆 칸: 인기 급상승 ----------
if rc.real_mode():
    with st.sidebar:
        st.header("지금 인기 급상승")
        try:
            hot = yt.trending()
            st.caption(f"한국 기준 · {datetime.now(KST):%m월 %d일 %H시} · 1시간마다 새로고침")
            for i, v in enumerate(hot[:10], 1):
                st.markdown(f"**{i}.** [{esc(v['title'])}]({v['url']})")
                st.caption(f"{esc(v['channel'])} · 조회수 {rc.views_text(v['views'])}")
            st.write("급상승에 많이 달린 해시태그")
            st.write(" ".join("#" + t for t in rc.trending_tags()[:8]) or "-")
        except yt.YouTubeError as e:
            st.error(str(e))

nick = st.text_input("닉네임", placeholder="실명 말고 닉네임").strip()
if not nick:
    st.info("닉네임을 입력하면 시작할 수 있어요. 같은 닉네임을 쓰면 기록이 이어져요.")
    st.stop()



tab_rec, tab_me = st.tabs(["추천받기", "내 기록"])

with tab_rec:
    query = st.text_input("직접 검색 (선택)", placeholder="예: 마크 건축, 기말고사 국어, 아이돌 라이브")
    mode = st.radio("무엇으로 고를까요?", ["카테고리", "상황"], horizontal=True)
    if mode == "카테고리":
        cats = st.multiselect("보고 싶은 카테고리", rc.CATEGORIES, default=rc.CATEGORIES[2:3])
        sit = None
        sent_tags = []
    else:
        cats = None
        sent_tags = []
        sit_text = st.text_input("지금 상황을 편하게 써 봐 (선택)",
                                 placeholder="예: 시험 끝나서 심심해 / 버스 30분 타야 해 / 우울해서 잠이 안 와")
        und = understand(sit_text)  # 형태소 분석으로 문장을 상황·해시태그·검색어·시간으로 나눈다
        matched, mins = und["situations"], und["minutes"]
        sent_tags = und["tags"]
        if mins and st.session_state.get("_mins_from") != sit_text:
            # 문장에 시간이 있으면 볼 시간 슬라이더를 그 근처로 맞춘다 (한 번만)
            st.session_state["time_range"] = (max(1, mins - 5), min(180, mins))
            st.session_state["_mins_from"] = sit_text
        if sit_text:
            parts = []
            if matched:
                parts.append("상황 " + ", ".join(matched))
            if sent_tags:
                parts.append("해시태그 " + " ".join("#" + t for t in sent_tags))
            if und["query"]:
                parts.append(f"검색어 '{und['query']}'")
            if mins:
                parts.append(f"{mins}분")
            if parts:
                st.caption("이렇게 이해했어요: " + " · ".join(parts))
                if und["query"] and not query:
                    query = und["query"]
            else:
                st.caption("문장에서 아는 낱말을 못 찾아서, 쓴 문장 그대로 유튜브에서 찾아볼게요.")
                if not query:
                    query = sit_text
        st.write("아니면 직접 골라 줘 (여러 개 가능)")
        picked = []
        for group, items in rc.SIT_GROUPS.items():
            picked += st.pills(group, list(items), selection_mode="multi", key="sit_" + group) or []
        sit = list(dict.fromkeys(matched + picked))
        if not sit and not query:
            st.info("상황을 하나 이상 고르거나 문장으로 써 줘.")
    key = f"{mode}_{cats}_{sit}"
    tags = list(sent_tags)  # 문장에서 알아낸 해시태그는 자동으로 들어간다
    if rc.real_mode():
        try:
            hot_tags = rc.trending_tags(mode, cats)
        except yt.YouTubeError:
            hot_tags = []
        if hot_tags:
            tags += st.pills("지금 뜨는 해시태그 (인기 급상승 영상에 실제로 달린 태그)", hot_tags,
                             selection_mode="multi", format_func=lambda t: "#" + t, key="hot_" + key) or []
        tags += st.pills(f"{datetime.now(KST).month}월 이맘때 키워드", rc.season_tags(),
                         selection_mode="multi", format_func=lambda t: "#" + t, key="season_" + key) or []
    opts = rc.tag_options(mode, cats, sit)
    if opts:
        tags += st.pills("내 일상 키워드", opts, selection_mode="multi",
                         format_func=lambda t: "#" + t, key="life_" + key) or []
    # ---------- 해시태그 직접 넣기: 엔터 치면 바로 추가·선택, 여러 개 계속 쌓기 ----------
    st.session_state.setdefault("my_tags", [])
    st.session_state.setdefault("tag_suggest", [])

    def add_typed():
        text = st.session_state.get("tag_input", "")
        words = [w.strip().lstrip("#").strip() for w in text.replace("#", ",").split(",")]
        known = rc.all_tags()
        for w in [w for w in words if w]:
            same = next((t for t in known if t.lower() == w.replace(" ", "").lower()), w)  # 이미 있는 태그면 그 이름으로
            if same not in st.session_state.my_tags:
                st.session_state.my_tags.append(same)
        picked_now = set(st.session_state.get("my_tags_pick") or []) | {
            next((t for t in known if t.lower() == w.replace(" ", "").lower()), w) for w in words if w}
        st.session_state["my_tags_pick"] = [t for t in st.session_state.my_tags if t in picked_now]
        found, _ = rc.find_tags(text, False)
        st.session_state.tag_suggest = [t for t in found if t not in st.session_state.my_tags][:8]
        st.session_state.tag_input = ""  # 입력칸 비우기

    def clear_typed():
        st.session_state.my_tags = []
        st.session_state.tag_suggest = []
        st.session_state["my_tags_pick"] = []

    st.text_input("해시태그 직접 넣기", key="tag_input", on_change=add_typed,
                  placeholder="예: 축구 입력하고 엔터 → 또 다이어트 입력하고 엔터 (쉼표로 한 번에 여러 개도 돼요)")
    if st.session_state.my_tags:
        tags += st.pills("내가 넣은 해시태그 (눌러서 켜고 끄기)", st.session_state.my_tags, selection_mode="multi",
                         format_func=lambda t: "#" + t, key="my_tags_pick") or []
        st.button("넣은 해시태그 모두 지우기", on_click=clear_typed)
    if st.session_state.tag_suggest:
        tags += st.pills("비슷한 해시태그도 있어요 (누르면 같이 써요)", st.session_state.tag_suggest,
                         selection_mode="multi", format_func=lambda t: "#" + t, key="suggest_pick") or []
    tags = list(dict.fromkeys(tags))
    default_tags = rc.tag_options(mode, cats, sit)[:rc.NO_TAG_LIMIT]
    if tags or query:
        st.caption("여러 개 고를수록 그 키워드들에 함께 걸린 영상이 위로 와요.")
    elif default_tags and rc.real_mode():
        st.caption("해시태그를 안 고르면 " + " ".join("#" + t for t in default_tags) + " 로 찾아요.")
    if "time_range" not in st.session_state:
        st.session_state["time_range"] = (20, 30)
    lo, hi = st.slider("총 볼 시간 (추천 영상들을 다 합친 시간, 분)", 1, 180, key="time_range")
    with st.expander("영상 한 개 길이도 정하기 (선택)"):
        vlo, vhi = st.slider("영상 한 개 길이 (분)", 1, 120, (1, 120),
                             help="예: 4~15로 하면 4분보다 짧거나 15분보다 긴 영상은 빼요")
    skip = st.checkbox("이미 본 영상은 빼기", value=True)

    if st.button("추천받기", type="primary"):
        try:
            with st.spinner("영상 찾는 중…"):
                (st.session_state.result, st.session_state.channels,
                 st.session_state.rest) = rc.recommend(nick, mode, (lo, hi), cats, sit, skip, tags, query, (vlo, vhi),
                                                   raw_tags=st.session_state.my_tags)
                st.session_state.more = 0
            st.session_state.range = (lo, hi)
        except yt.YouTubeError as e:
            st.error(str(e))

    def show_card(v, info, r, where):
        """영상 카드 한 장 (where: 같은 영상이 두 군데 나와도 버튼 이름이 안 겹치게)"""
        with st.container(border=True):
            if v.get("thumb"):
                left, right = st.columns([2, 3])
                left.image(v["thumb"])
            else:
                right = st.container()
            right.markdown(f"**{esc(v['title'])}**")
            meta = [v["category"], f"{v['minutes']}분"]
            if v.get("channel"):
                meta.insert(0, v["channel"])
            if v.get("views"):
                meta.append("조회수 " + rc.views_text(v["views"]))
            right.caption(" · ".join(esc(m) for m in meta))
            right.caption(" ".join(("**#" + t + "**") if t in info["hit"] else "#" + t for t in v["tags"])
                          + f" · 점수 {info['score']:.2f}")
            right.write(info["why"])
            if v.get("url"):
                right.link_button("유튜브에서 보기", v["url"])
            c1, c2, c3 = st.columns(3)
            if c1.button("봤어요", key=where + "w" + v["id"], disabled=v["id"] in r["watched"]):
                rc.mark(nick, v, "watched")
                st.rerun()
            if c2.button("좋아요", key=where + "l" + v["id"], disabled=v["id"] in r["liked"]):
                rc.mark(nick, v, "liked")
                st.rerun()
            if c3.button("별로", key=where + "d" + v["id"], disabled=v["id"] in r["disliked"]):
                rc.mark(nick, v, "disliked")
                st.rerun()

    result = st.session_state.get("result")
    rest = st.session_state.get("rest", [])
    if result is not None:
        r = rc.user_record(rc.load_history(), nick)
        if not result:
            st.warning("이 시간 범위에 딱 맞는 영상 조합이 없어요. 범위를 넓히거나 다른 해시태그·검색어를 써 보세요.")
        else:
            total = sum(v["minutes"] for v, _ in result)
            r_lo, r_hi = st.session_state.range
            st.subheader(f"{len(result)}개 · 총 {total}분 (원하는 시간 {r_lo}~{r_hi}분)")
            for v, info in result:
                show_card(v, info, r, "pick_")

        # ---------- 더보기: 시간 묶음에 못 들어간 후보를 점수 순으로 5개씩 ----------
        shown = st.session_state.get("more", 0)
        if shown:
            st.subheader("더 볼 만한 영상")
            st.caption("시간 묶음에는 안 들어갔지만 점수가 높은 순서예요.")
            for v, info in rest[:shown]:
                show_card(v, info, r, "more_")
        if shown < len(rest):
            if st.button(f"더보기 ({len(rest) - shown}개 남음)"):
                st.session_state.more = shown + 5
                st.rerun()
        elif rest:
            st.caption("후보 영상을 다 봤어요. 해시태그를 더 고르거나 검색어를 바꿔 보세요.")

    channels = st.session_state.get("channels")
    if result and channels:
        st.subheader("이 조건이면 이 채널도 볼 만해요")
        for c in channels:
            with st.container(border=True):
                st.markdown(f"**[{esc(c['name'])}]({c['url']})**" + ("  · 좋아요 누른 적 있는 채널" if c["liked"] else ""))
                st.caption(f"후보 영상 {c['count']}개 · " + " ".join("#" + t for t in c["tags"]) + f" · 점수 {c['score']:.2f}")

with tab_me:
    history = rc.load_history()
    r = rc.user_record(history, nick)
    liked = [r["info"][i] for i in r["liked"] if i in r["info"]]
    a, b = st.columns(2)
    a.metric("본 영상", len(r["watched"]))
    b.metric("좋아요", len(liked))
    if liked:
        st.write("좋아요한 카테고리")
        st.bar_chart(dict(Counter(m["category"] for m in liked)))
        tags = Counter(t for m in liked for t in m["tags"]).most_common(8)
        st.write("내가 자주 고른 일상 키워드: " + " ".join(f"#{t}({n})" for t, n in tags))
        chans = Counter(m["channel"] for m in liked if m["channel"]).most_common(5)
        if chans:
            st.write("좋아요를 많이 누른 채널: " + ", ".join(f"{esc(c)}({n})" for c, n in chans))
        st.caption("이 숫자들이 추천 점수의 '선호도'에 그대로 들어가요.")
    else:
        st.write("아직 좋아요한 영상이 없어요. 추천받은 영상에 반응해 보세요.")
    st.caption(f"지금까지 참여한 사람: {len(history)}명")
