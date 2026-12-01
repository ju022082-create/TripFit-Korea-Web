import pandas as pd

from recommend_engine import load_places, calculate_distance

# =========================
# 1. 주변 시설 데이터 준비
# =========================


def prepare_facilities(df):

    return {
        "food": df[df["recommendation_role"] == "food"].copy(),
        "lodging": df[df["recommendation_role"] == "lodging"].copy(),
        "camping": df[df["is_camping"]].copy(),
    }


# =========================
# 2. 주변 시설 거리 계산
# =========================


def find_nearby(facilities, lat, lon, radius_km, limit=3, exclude_id=None):

    candidates = facilities.copy()

    if exclude_id is not None:

        candidates = candidates[candidates["contentid"] != exclude_id].copy()

    candidates["nearby_distance_km"] = calculate_distance(
        lat, lon, candidates["mapy"].to_numpy(), candidates["mapx"].to_numpy()
    )

    nearby = candidates[candidates["nearby_distance_km"] <= radius_km].sort_values(
        "nearby_distance_km"
    )

    return {
        "count": len(nearby),
        "nearest": nearby.head(limit)[
            [
                "contentid",
                "title",
                "addr1",
                "minor_name",
                "mapx",
                "mapy",
                "nearby_distance_km",
            ]
        ].to_dict("records"),
    }


# =========================
# 3. 여행지 주변 시설 분석
# =========================


def analyze_nearby(place, facilities):

    lat = place["mapy"]
    lon = place["mapx"]
    place_id = place["contentid"]

    food_1km = find_nearby(
        facilities["food"], lat, lon, radius_km=1, exclude_id=place_id
    )

    food_3km = find_nearby(
        facilities["food"], lat, lon, radius_km=3, exclude_id=place_id
    )

    lodging_5km = find_nearby(
        facilities["lodging"], lat, lon, radius_km=5, exclude_id=place_id
    )

    camping_5km = find_nearby(
        facilities["camping"], lat, lon, radius_km=5, exclude_id=place_id
    )

    return {
        "food_count_1km": food_1km["count"],
        "food_count_3km": food_3km["count"],
        "lodging_count_5km": lodging_5km["count"],
        "camping_count_5km": camping_5km["count"],
        "nearest_food": food_3km["nearest"],
        "nearest_lodging": lodging_5km["nearest"],
        "nearest_camping": camping_5km["nearest"],
    }


# =========================
# 4. 결과 출력 함수
# =========================


def print_facilities(name, places):

    print(f"\n[{name}]")

    if not places:

        print("  해당 반경 내 시설 없음")
        return

    for place in places:

        print(f"  {place['title']} - " f"{place['nearby_distance_km']:.2f}km")

        print(f"    시설 유형: " f"{place['minor_name']}")


# =========================
# 5. 테스트 실행
# =========================

if __name__ == "__main__":

    df = load_places()

    facilities = prepare_facilities(df)

    print("===== 주변 시설 데이터 =====")

    for name, data in facilities.items():
        print(f"{name}: {len(data):,}개")

    test_places = ["영산강정원", "나주 은행나무 수목원", "광주시립수목원", "죽녹원"]

    for name in test_places:

        matched = df[df["title"] == name]

        if matched.empty:

            print(f"\n{name}: 장소 검색 실패")
            continue

        place = matched.iloc[0]

        result = analyze_nearby(place, facilities)

        print("\n" + "=" * 60)
        print("여행지:", name)
        print("=" * 60)

        print("1km 이내 음식점:", result["food_count_1km"])

        print("3km 이내 음식점:", result["food_count_3km"])

        print("5km 이내 숙박시설:", result["lodging_count_5km"])

        print("5km 이내 캠핑시설:", result["camping_count_5km"])

        print_facilities("가까운 음식점", result["nearest_food"])

        print_facilities("가까운 숙박시설", result["nearest_lodging"])

        print_facilities("가까운 캠핑시설", result["nearest_camping"])
