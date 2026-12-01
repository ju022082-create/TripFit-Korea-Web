import json
import html
from pathlib import Path
from urllib.parse import quote

import pandas as pd
import streamlit as st
import folium

from streamlit_folium import st_folium
from recommend_engine import load_places
from recommend_driving import get_location
from tripfit_engine import recommend_trip

BASE = Path(__file__).resolve().parent

st.set_page_config(page_title="TripFit Korea", page_icon="🧭", layout="wide")


# =========================
# 1. 데이터 불러오기
# =========================


@st.cache_data
def load_data():

    with open(BASE / "search_options.json", encoding="utf-8") as f:

        return load_places(), json.load(f)


df, options = load_data()


# =========================
# 2. 웹사이트 디자인
# =========================

st.markdown(
    """
<style>

.block-container {
    max-width: 1100px;
    padding-top: 2rem;
    padding-bottom: 3rem;
}

.hero {
    background: #174c3b;
    color: white;
    padding: 32px;
    border-radius: 20px;
    margin-bottom: 24px;
}

.hero h1 {
    color: white;
    margin: 0;
    font-size: 2.5rem;
}

.hero p {
    color: #e1eee6;
    margin: 12px 0 0;
}

.stButton button {
    border-radius: 12px;
    min-height: 48px;
}

</style>
""",
    unsafe_allow_html=True,
)


st.markdown(
    f"""
    <div class="hero">
        <h1>🧭 TripFit Korea</h1>
        <p>당신의 취향에서 시작하는 여행</p>
        <p>
            {len(df):,}개의 국내 관광 및 편의시설 데이터
        </p>
    </div>
    """,
    unsafe_allow_html=True,
)


# =========================
# 3. 관심 분야 대분류
# =========================

GROUPS = {
    "🌿 자연·생태": """
        자연 동물 식물 곤충 해양생물 공룡
        화석 지질 고생물 바다 산 산림
        생물 생태 수변 자연과학 자연사
        정원 지구과학 하천 해양 환경
        농업 어업
    """.split(),
    "🔬 과학·기술": """
        과학 에너지 원자력 우주 천문학
        로봇 IT 자동차 항공 교통 기술
        드론 산업기술 제조업 철도
    """.split(),
    "🏛️ 역사·문화": """
        역사 전통문화 근현대사 문화유산
        종교 안보 고고학 군사 독립운동
        문화 보훈 불교 선사시대 역사유물
        역사유적 지역문화 추모 한옥
    """.split(),
    "🎨 예술·공연": """
        미술 음악 공연 영화 건축 공예
        예술 조각
    """.split(),
    "🏄 레저·스포츠": """
        레저 스포츠 수상스포츠 항공스포츠
        겨울스포츠 모터스포츠 승마 낚시
        캠핑 골프 놀이 서핑 수상레저
        스케이트 스키 야구 육상스포츠
        자전거 축구
    """.split() + ["익스트림 스포츠"],
    "🍽️ 음식·쇼핑": """
        음식 카페 디저트 전통주 쇼핑
        지역특산물 기념품 베이커리
        서양식 음료 일식 중식 한식
    """.split(),
    "🌱 휴식·건강": """
        건강 웰니스 명상 스파
    """.split(),
    "🎮 기타": """
        게임 문학 책 축제
    """.split(),
}


# 실제 데이터에 존재하는 태그만 사용

actual = set(options["interest_tags"]) - {"상관없음"}

GROUPS = {key: sorted(set(values) & actual) for key, values in GROUPS.items()}

assigned = set().union(*map(set, GROUPS.values()))

GROUPS["🎮 기타"] = sorted(set(GROUPS["🎮 기타"]) | (actual - assigned))


# =========================
# 4. 복수 선택 기능
# =========================


def choose(label, values, key, pills=False):

    values = ["상관없음"] + [x for x in values if x != "상관없음"]

    prev = key + "_prev"

    if key not in st.session_state:

        st.session_state[key] = ["상관없음"]

    if prev not in st.session_state:

        st.session_state[prev] = ["상관없음"]

    def change():

        current = list(st.session_state[key] or [])

        previous = st.session_state[prev]

        if not current:

            current = ["상관없음"]

        elif "상관없음" in current and len(current) > 1:

            if "상관없음" not in previous:

                current = ["상관없음"]

            else:

                current = [x for x in current if x != "상관없음"]

        st.session_state[key] = current
        st.session_state[prev] = current.copy()

    if pills and hasattr(st, "pills"):

        return st.pills(
            label, values, selection_mode="multi", key=key, on_change=change
        )

    return st.multiselect(label, values, key=key, on_change=change)


# =========================
# 5. 출발지 및 이동거리
# =========================

st.header("01. 출발지와 이동거리")

origin = st.text_input("출발 장소 또는 주소", placeholder="예: 한국에너지공과대학교")


distance_options = [
    "\uc0c1\uad00\uc5c6\uc74c",
    "\uadfc\uac70\ub9ac",
    "\uc911\uac70\ub9ac",
    "\uc7a5\uac70\ub9ac",
    "\uc9c1\uc811 \uc124\uc815"
]

no_preference = distance_options[0]
custom_option = distance_options[-1]

distance_key = "distance_v3"
previous_key = "distance_v3_prev"

if distance_key not in st.session_state:
    st.session_state[distance_key] = [no_preference]

if previous_key not in st.session_state:
    st.session_state[previous_key] = [no_preference]


def change_distance():

    current = list(st.session_state[distance_key] or [])
    previous = st.session_state[previous_key]

    added = [x for x in current if x not in previous]

    if not current:
        current = [no_preference]

    elif custom_option in added:
        current = [custom_option]

    elif no_preference in added:
        current = [no_preference]

    elif added:
        current = [
            x for x in current
            if x not in [no_preference, custom_option]
        ]

    st.session_state[distance_key] = current or [no_preference]
    st.session_state[previous_key] = st.session_state[distance_key].copy()


distance_label = "\ud76c\ub9dd \uc774\ub3d9\uac70\ub9ac"

if hasattr(st, "pills"):
    ranges = st.pills(
        distance_label,
        distance_options,
        selection_mode="multi",
        key=distance_key,
        on_change=change_distance
    )
else:
    ranges = st.multiselect(
        distance_label,
        distance_options,
        key=distance_key,
        on_change=change_distance
    )

custom_min_km = None
custom_max_km = None
distance_valid = True

if custom_option in ranges:

    unlimited = st.checkbox(
        "\ucd5c\ub300 \uc774\ub3d9\uac70\ub9ac \uc81c\ud55c \uc5c6\uc74c",
        key="distance_unlimited_v3"
    )

    left, right = st.columns(2)

    with left:
        custom_min_km = st.number_input(
            "\ucd5c\uc18c \uc774\ub3d9\uac70\ub9ac (km)",
            min_value=0.0,
            value=50.0,
            step=5.0,
            key="custom_min_v3"
        )

    with right:
        maximum_input = st.number_input(
            "\ucd5c\ub300 \uc774\ub3d9\uac70\ub9ac (km)",
            min_value=0.0,
            value=300.0,
            step=5.0,
            disabled=unlimited,
            key="custom_max_v3"
        )

    custom_max_km = None if unlimited else maximum_input

    if custom_max_km is not None and custom_max_km < custom_min_km:
        distance_valid = False
        st.error("최대 이동거리는 최소 이동거리보다 작을 수 없습니다.")

    elif unlimited:
        st.info(f"{custom_min_km:g}km 이상")

    else:
        st.info(f"{custom_min_km:g} - {custom_max_km:g} km")

    ranges = []

else:
    st.caption(
        f"{distance_options[1]}: 15km 이하 | "
        f"{distance_options[2]}: 15km 초과 - 50km 이하 | "
        f"{distance_options[3]}: 50km 초과"
    )

st.divider()


# =========================
# 6. 여행 목적
# =========================

st.header("02. 여행 목적")

purpose = choose("어떤 여행을 원하시나요?", options["purpose_tags"], "purpose_v2", True)

st.divider()


# =========================
# 7. 관심 분야
# =========================

st.header("03. 관심 분야")

selected = choose("관심 있는 분야를 선택하세요", list(GROUPS), "groups_v2", True)

interest_groups = []

with st.expander("세부 관심 분야 선택 (선택사항)"):

    for group in selected:

        if group == "상관없음":
            continue

        tags = st.multiselect(
            group,
            GROUPS[group],
            key="detail_" + group,
            placeholder="선택하지 않으면 분야 전체 적용",
        )

        if tags:

            interest_groups.extend({tag} for tag in tags)

        else:

            interest_groups.append(set(GROUPS[group]))

    if selected == ["상관없음"]:

        st.caption("먼저 관심 분야를 선택하세요.")

st.divider()


# =========================
# 8. 숙박 중요도
# =========================

st.header("04. 숙박 중요도")

lodging = st.radio(
    "숙박시설이 중요하신가요?", ["상관없음", "있으면 좋음", "중요함"], horizontal=True
)


# =========================
# 9. 상세 여행 조건
# =========================

with st.expander("⚙️ 상세 여행 조건 (선택사항)"):

    facility = choose("시설 유형", options["facility_tags"], "facility_v2")

    space = choose("공간 특성", options["space_tags"], "space_v2", True)

    activity = choose("희망 활동", options["activity_tags"], "activity_v2")

    companion = choose("동행 유형", options["companion_tags"], "companion_v2", True)

    weather = choose("날씨 적합성", options["weather_tags"], "weather_v2", True)


preferences = {
    "purpose_tags": purpose,
    "interest_tags": [],
    "facility_tags": facility,
    "space_tags": space,
    "activity_tags": activity,
    "companion_tags": companion,
    "weather_tags": weather,
}


# =========================
# 10. 대분류 추천 처리
# =========================


def prepare_interest_data(source, groups):

    if not groups:

        return source, [], {}

    data = source.copy()

    labels = {}
    virtual = []

    for group in groups:

        if len(group) == 1:

            virtual.append(next(iter(group)))

        else:

            token = "__group_" + str(len(labels))

            labels[token] = next(
                (name for name, tags in GROUPS.items() if set(tags) == group),
                ", ".join(sorted(group)),
            )

            virtual.append(token)

    broad = [(token, group) for token, group in zip(virtual, groups) if token in labels]

    data["interest_tags"] = data["interest_tags"].map(
        lambda tags: set(tags) | {token for token, group in broad if set(tags) & group}
    )

    return data, virtual, labels


# =========================
# 11. 추천 엔진 실행
# =========================

st.divider()

if st.button("🔍 나에게 맞는 여행지 찾기", type="primary", use_container_width=True):

    st.session_state.pop("trip_v2", None)

    if not distance_valid:
        st.warning("이동거리 범위를 다시 설정해 주세요.")
    elif not origin.strip():

        st.warning("출발지를 입력해 주세요.")

    else:

        try:

            with st.spinner(
                "여행지를 분석하고 실제 자동차 " "이동거리를 계산하고 있습니다..."
            ):

                data, tags, labels = prepare_interest_data(df, interest_groups)

                prefs = dict(preferences, interest_tags=tags)

                start = get_location(origin.strip())

                result = recommend_trip(
                    df=data,
                    origin_name=origin.strip(),
                    preferences=prefs,
                    distance_ranges=ranges,
                    custom_min_km=custom_min_km,
                    custom_max_km=custom_max_km,
                    lodging_importance=lodging,
                    limit=10,
                    max_api_calls=30,
                )

                st.session_state["trip_v2"] = (result, start, labels, origin.strip())

        except Exception as e:

            st.error(f"추천 중 오류가 발생했습니다: {e}")


# =========================
# 12. 추천 결과
# =========================

if "trip_v2" in st.session_state:

    result, start, labels, query = st.session_state["trip_v2"]

    st.divider()

    st.header("🎯 맞춤 여행지 추천 결과")

    st.caption(f"검색된 출발지: {start['name']}")

    st.caption("마지막 검색 결과입니다. " "조건을 변경했다면 다시 검색해 주세요.")

    if result.empty:

        st.warning(
            "확인한 후보 중 조건에 맞는 여행지가 " "없습니다. 조건을 변경해 보세요."
        )

    else:

        st.success(f"{len(result)}개의 여행지를 추천합니다.")

        st.caption(
            "추천 점수는 실제 평점이 아닙니다. "
            "주변 시설은 등록 데이터 및 "
            "직선거리 기준입니다."
        )

        # =========================
        # 13. 추천 여행지 지도
        # =========================

        st.subheader("🗺️ 추천 여행지 지도")

        travel_map = folium.Map(location=[start["lat"], start["lon"]], zoom_start=10)

        bounds = [[start["lat"], start["lon"]]]

        folium.Marker(
            bounds[0], tooltip="출발지", icon=folium.Icon(color="red", icon="home")
        ).add_to(travel_map)

        for rank, (_, row) in enumerate(result.iterrows(), 1):

            loc = [float(row["mapy"]), float(row["mapx"])]

            bounds.append(loc)

            folium.Marker(
                loc,
                tooltip=html.escape(f"{rank}. {row['title']}"),
                popup=html.escape(str(row["title"])),
                icon=folium.Icon(color="blue", icon="info-sign"),
            ).add_to(travel_map)

        travel_map.fit_bounds(bounds)

        st_folium(
            travel_map,
            height=460,
            use_container_width=True,
            returned_objects=[],
            key="trip_map_v2",
        )

        # =========================
        # 14. 여행지 상세 정보
        # =========================

        st.subheader("추천 여행지 상세 정보")

        for rank, (_, row) in enumerate(result.iterrows(), 1):

            with st.container(border=True):

                a, b = st.columns([1, 2])

                with a:

                    url = row.get("firstimage")

                    if isinstance(url, str) and url.startswith(("http://", "https://")):

                        st.image(url, use_container_width=True)

                    else:

                        st.caption("등록된 사진 없음")

                with b:

                    st.subheader(f"{rank}. {row['title']}")

                    st.caption(str(row["minor_name"]))

                    st.write(row["addr1"])

                    x, y, z = st.columns(3)

                    x.metric("추천 점수", f"{row['final_score']:.1f}")

                    y.metric("자동차 거리", f"{row['driving_km']:.1f}km")

                    z.metric("예상 시간", f"{row['driving_minutes']:.0f}분")

                    matched = str(row["matched_tags"] or "")

                    for token, label in labels.items():

                        matched = matched.replace(token, label)

                    st.write("일치 조건:", matched or "선호 조건 없음")

                st.divider()

                x, y, z = st.columns(3)

                x.metric("음식점 (3km)", f"{row['food_count_3km']}개")

                y.metric("숙박시설 (5km)", f"{row['lodging_count_5km']}개")

                z.metric("캠핑시설 (5km)", f"{row['camping_count_5km']}개")

                with st.expander("주변 편의시설 보기"):

                    facility_groups = [
                        ("음식점", "nearest_food"),
                        ("숙박시설", "nearest_lodging"),
                        ("캠핑시설", "nearest_camping"),
                    ]

                    for label, key in facility_groups:

                        st.markdown(f"**{label}**")

                        for place in row[key]:

                            st.write(
                                f"{place['title']} · "
                                f"{place['nearby_distance_km']:.2f}km"
                            )

                        if not row[key]:

                            st.caption("해당 반경 내 등록 시설 없음")

                place_name = quote(str(row["title"]), safe="")

                map_url = (
                    "https://map.kakao.com/link/map/"
                    f"{place_name},"
                    f"{row['mapy']},{row['mapx']}"
                )

                st.link_button("카카오맵에서 위치 확인", map_url)
