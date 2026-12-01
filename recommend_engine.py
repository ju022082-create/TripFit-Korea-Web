import pandas as pd
import numpy as np
import json

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

TAG_GROUPS = {
    "purpose_tags": 25,
    "interest_tags": 30,
    "facility_tags": 20,
    "activity_tags": 15,
    "space_tags": 10,
    "companion_tags": 10,
    "weather_tags": 10,
}

# =========================
# 1. 데이터 불러오기
# =========================


def load_places():

    df = pd.read_csv(
        BASE_DIR / "places_final.csv", low_memory=False, dtype={"contentid": str}
    )

    for group in TAG_GROUPS:
        df[group] = df[group].apply(lambda x: set(json.loads(x)))

    return df


# =========================
# 2. 직선거리 계산
# =========================


def calculate_distance(lat, lon, latitudes, longitudes):

    radius = 6371

    lat1 = np.radians(lat)
    lon1 = np.radians(lon)

    lat2 = np.radians(latitudes)
    lon2 = np.radians(longitudes)

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = np.sin(dlat / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin(dlon / 2) ** 2

    return 2 * radius * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


# =========================
# 3. 사용자 선택 조건 정리
# =========================


def normalize_preferences(preferences):

    normalized = {}

    for group in TAG_GROUPS:

        selected = preferences.get(group, [])

        if isinstance(selected, str):
            selected = [selected]

        if "상관없음" in selected:
            selected = []

        normalized[group] = set(selected)

    return normalized


# =========================
# 4. 여행지 추천
# =========================


def recommend(df, origin_lat, origin_lon, preferences, limit=20):

    preferences = normalize_preferences(preferences)

    candidates = df[df["is_recommendable"]].copy()

    # Exclude festivals, performances and temporary events

    event_mask = pd.to_numeric(
        candidates["contenttypeid"],
        errors="coerce"
    ).eq(15)

    excluded_events = int(event_mask.sum())

    candidates = candidates.loc[
        ~event_mask
    ].copy()

    print(f"Excluded events: {excluded_events}")

    selected_tags = set().union(*preferences.values())

    # 일반 여행지 우선 추천
    allowed_roles = {"destination"}

    # 먹거리 관련 조건
    if selected_tags & {
        "먹거리",
        "음식",
        "식사",
        "카페",
        "한식",
        "중식",
        "일식",
        "서양식",
        "디저트",
        "베이커리",
        "음료",
    }:
        allowed_roles.add("food")

    # 쇼핑 관련 조건
    if selected_tags & {
        "쇼핑",
        "시장",
        "시장 구경",
        "백화점",
        "복합쇼핑몰",
        "아웃렛",
        "기념품",
        "지역특산물",
    }:
        allowed_roles.add("shopping")

    # 면세점은 명시적으로 선택한 경우
    if selected_tags & {"사후면세점", "시내면세점", "공항면세점"}:
        allowed_roles.add("duty_free")

    # 교통 관련 관광
    if selected_tags & {"교통", "철도", "철도역", "공항/비행장", "휴게소"}:
        allowed_roles.add("transport")

    # 세부 시설 유형이나 관심 분야에
    # 직접 일치하는 음식점/쇼핑시설 허용
    for role in ["food", "shopping"]:

        role_data = candidates[candidates["recommendation_role"] == role]

        for group in ["facility_tags", "interest_tags", "activity_tags"]:

            wanted = preferences[group]

            if (
                wanted
                and role_data[group].apply(lambda tags: bool(tags & wanted)).any()
            ):

                allowed_roles.add(role)
                break

    candidates = candidates[
        candidates["recommendation_role"].isin(allowed_roles)
    ].copy()

    # 직선거리 계산
    candidates["distance_km"] = calculate_distance(
        origin_lat,
        origin_lon,
        candidates["mapy"].to_numpy(),
        candidates["mapx"].to_numpy(),
    )

    # =========================
    # 5. 적합도 계산
    # =========================

    scores = []
    reasons = []

    active_weight = sum(
        weight for group, weight in TAG_GROUPS.items() if preferences[group]
    )

    for _, row in candidates.iterrows():

        score = 0
        matched_tags = set()

        for group, weight in TAG_GROUPS.items():

            wanted = preferences[group]

            if not wanted:
                continue

            matched = row[group] & wanted

            if matched:

                ratio = len(matched) / len(wanted)

                score += weight * ratio

                matched_tags.update(matched)

        if active_weight > 0:
            score = score / active_weight * 100
        else:
            score = 100

        scores.append(round(score, 2))
        reasons.append(", ".join(sorted(matched_tags)))

    candidates["match_score"] = scores
    candidates["matched_tags"] = reasons

    # 선택 조건이 있다면 최소 한 개 이상 일치
    if active_weight > 0:

        candidates = candidates[candidates["match_score"] > 0].copy()

    # 적합도가 높은 장소 우선
    # 동일 점수에서는 가까운 장소 우선
    candidates = candidates.sort_values(
        ["match_score", "distance_km"], ascending=[False, True]
    )

    return candidates.head(limit).copy()


# =========================
# 6. 테스트 실행
# =========================

if __name__ == "__main__":

    df = load_places()

    print("전체 장소:", len(df))

    # 한국에너지공과대학교 좌표
    origin_lat = 35.010730725532824
    origin_lon = 126.80351200019396

    tests = [
        (
            "TEST 1 - 과학 및 에너지 여행",
            {"interest_tags": ["과학", "에너지", "원자력"]},
        ),
        ("TEST 2 - 자연과 데이트", {"purpose_tags": ["자연과 풍경", "데이트"]}),
        ("TEST 3 - 레저 및 스포츠", {"interest_tags": ["레저", "스포츠"]}),
        ("TEST 4 - 모든 조건 상관없음", {}),
    ]

    for name, preferences in tests:

        print("\n" + "=" * 60)
        print(name)
        print("=" * 60)

        result = recommend(df, origin_lat, origin_lon, preferences, limit=10)

        if result.empty:

            print("추천 장소 없음")
            continue

        for rank, (_, row) in enumerate(result.iterrows(), start=1):

            print(f"\n{rank}. {row['title']}")

            print(f"   적합도: " f"{row['match_score']:.1f}점")

            print(f"   직선거리: " f"{row['distance_km']:.2f}km")

            print(f"   일치 태그: " f"{row['matched_tags'] or '조건 없음'}")

            print(f"   시설 유형: " f"{row['minor_name']}")
