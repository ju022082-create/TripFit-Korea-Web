import os
import math
import requests
import pandas as pd

from pathlib import Path
from dotenv import load_dotenv

from recommend_engine import load_places, recommend

BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env")

api_key = os.getenv("KAKAO_REST_API_KEY")

if not api_key:

    raise ValueError("KAKAO_REST_API_KEY가 설정되지 않았습니다.")


session = requests.Session()

session.headers.update({"Authorization": f"KakaoAK {api_key}"})


# =========================
# 1. 출발지 검색
# =========================


def get_location(name):

    endpoints = [
        ("https://dapi.kakao.com/v2/local/search/keyword.json", "place_name"),
        ("https://dapi.kakao.com/v2/local/search/address.json", "address_name"),
    ]

    for url, name_field in endpoints:

        response = session.get(url, params={"query": name}, timeout=15)

        response.raise_for_status()

        documents = response.json().get("documents", [])

        if documents:

            place = documents[0]

            return {
                "name": place.get(name_field, name),
                "lat": float(place["y"]),
                "lon": float(place["x"]),
            }

    raise ValueError(f"출발지를 찾을 수 없습니다: {name}")


# =========================
# 2. 실제 자동차 경로
# =========================


def get_driving_route(origin_lat, origin_lon, dest_lat, dest_lon):

    url = "https://apis-navi.kakaomobility.com" "/v1/directions"

    params = {
        "origin": f"{origin_lon},{origin_lat}",
        "destination": f"{dest_lon},{dest_lat}",
        "priority": "RECOMMEND",
        "summary": "true",
    }

    try:

        response = session.get(url, params=params, timeout=20)

    except requests.RequestException:

        return None

    if response.status_code in [401, 403, 429]:

        raise RuntimeError(f"카카오 API 오류: " f"{response.status_code}")

    if response.status_code != 200:

        return None

    routes = response.json().get("routes", [])

    if not routes:

        return None

    route = routes[0]

    if route.get("result_code") != 0:

        return None

    summary = route.get("summary", {})

    if "distance" not in summary or "duration" not in summary:

        return None

    return {
        "driving_km": summary["distance"] / 1000,
        "driving_minutes": summary["duration"] / 60,
    }


# =========================
# 3. 기본 이동거리 조건
# =========================


def normalize_ranges(ranges):

    if isinstance(ranges, str):

        ranges = [ranges]

    ranges = set(ranges or [])

    if "상관없음" in ranges:

        return set()

    return ranges


# =========================
# 4. 직접 설정 거리 검증
# =========================


def validate_custom_distance(custom_min_km=None, custom_max_km=None):

    if custom_min_km is None and custom_max_km is None:

        return None

    minimum = 0.0 if custom_min_km is None else float(custom_min_km)

    maximum = None if custom_max_km is None else float(custom_max_km)

    if not math.isfinite(minimum):

        raise ValueError("최소 이동거리가 올바르지 않습니다.")

    if minimum < 0:

        raise ValueError("최소 이동거리는 0km 이상이어야 합니다.")

    if maximum is not None:

        if not math.isfinite(maximum):

            raise ValueError("최대 이동거리가 올바르지 않습니다.")

        if maximum < minimum:

            raise ValueError("최대 이동거리는 최소 이동거리보다 " "작을 수 없습니다.")

    return minimum, maximum


# =========================
# 5. 실제 이동거리 판단
# =========================


def matches_distance(distance, ranges, custom_distance=None):

    # 사용자 지정 거리 우선 적용

    if custom_distance is not None:

        minimum, maximum = custom_distance

        if distance < minimum:

            return False

        if maximum is not None and distance > maximum:

            return False

        return True

    # 기존 거리 구간

    if not ranges:

        return True

    if distance <= 15:

        return "근거리" in ranges

    elif distance <= 50:

        return "중거리" in ranges

    else:

        return "장거리" in ranges


# =========================
# 6. 직접 설정 후보 탐색
# =========================



def prepare_custom_candidates(
    candidates,
    custom_distance,
    max_api_calls
):

    minimum, maximum = custom_distance

    pool = candidates.copy()

    if maximum is not None:
        pool = pool[
            pool["distance_km"] <= maximum
        ].copy()

    if pool.empty or max_api_calls <= 0:
        return pool.iloc[0:0].copy()

    pool["estimated_driving_km"] = (
        pool["distance_km"] * 1.3
    )

    # Create three distance bands

    if maximum is None:

        step = max(50.0, minimum * 0.25)

        bands = [
            (minimum, minimum + step),
            (minimum + step, minimum + step * 2),
            (minimum + step * 2, None)
        ]

    else:

        step = (maximum - minimum) / 3

        bands = [
            (minimum, minimum + step),
            (minimum + step, minimum + step * 2),
            (minimum + step * 2, maximum)
        ]

    pools = []

    for lower, upper in bands:

        group = pool.copy()

        estimated = group["estimated_driving_km"]

        group["distance_priority"] = (
            lower - estimated
        ).clip(lower=0)

        if upper is not None:

            group["distance_priority"] += (
                estimated - upper
            ).clip(lower=0)

            target = (lower + upper) / 2

        else:

            target = lower + step / 2

        group["target_difference"] = (
            estimated - target
        ).abs()

        group = group.sort_values(
            [
                "distance_priority",
                "match_score",
                "target_difference"
            ],
            ascending=[True, False, True]
        )

        pools.append(
            iter(group.to_dict("records"))
        )

    selected = []
    used_ids = set()
    active = list(range(len(pools)))

    while active and len(selected) < max_api_calls:

        for index in active.copy():

            if len(selected) >= max_api_calls:
                break

            found = False

            for item in pools[index]:

                place_id = item["contentid"]

                if place_id in used_ids:
                    continue

                item["candidate_band"] = index + 1

                selected.append(item)

                used_ids.add(place_id)

                found = True

                break

            if not found:
                active.remove(index)

    if not selected:
        return pool.iloc[0:0].copy()

    result = pd.DataFrame(selected)

    print("\n===== Distance band allocation =====")

    for index, (lower, upper) in enumerate(bands):

        count = (
            result["candidate_band"] == index + 1
        ).sum()

        upper_text = (
            "Unlimited"
            if upper is None
            else f"{upper:.1f}"
        )

        print(
            f"{lower:.1f} ~ {upper_text} km: "
            f"{count} candidates"
        )

    return result


# =========================
# 7. Standard distance ranges
# =========================


def prepare_distance_candidates(
    candidates, ranges, max_api_calls, custom_distance=None
):

    candidates = candidates.copy()

    candidates = candidates.sort_values(
        ["match_score", "distance_km"], ascending=[False, True]
    )

    if custom_distance is not None:

        return prepare_custom_candidates(candidates, custom_distance, max_api_calls)

    if not ranges:

        return candidates.head(max_api_calls)

    ordered_ranges = [name for name in ["근거리", "중거리", "장거리"] if name in ranges]

    if not ordered_ranges:

        return candidates.head(max_api_calls)

    pools = {}

    for name in ordered_ranges:

        if name == "근거리":

            pool = candidates[candidates["distance_km"] <= 15].copy()

        elif name == "중거리":

            pool = candidates[candidates["distance_km"] <= 50].copy()

            pool["distance_priority"] = (pool["distance_km"] < 12).astype(int)

            pool = pool.sort_values(
                ["distance_priority", "match_score", "distance_km"],
                ascending=[True, False, True],
            )

        else:

            pool = candidates.copy()

            pool["distance_priority"] = (pool["distance_km"] < 50).astype(int)

            pool = pool.sort_values(
                ["distance_priority", "match_score", "distance_km"],
                ascending=[True, False, True],
            )

        pools[name] = iter(pool.to_dict("records"))

    selected = []

    used_ids = set()

    active_ranges = ordered_ranges.copy()

    while active_ranges and len(selected) < max_api_calls:

        for name in active_ranges.copy():

            if len(selected) >= max_api_calls:

                break

            iterator = pools[name]

            found = False

            for item in iterator:

                place_id = item["contentid"]

                if place_id in used_ids:

                    continue

                item["candidate_range"] = name

                selected.append(item)

                used_ids.add(place_id)

                found = True

                break

            if not found:

                active_ranges.remove(name)

    if not selected:

        return candidates.iloc[0:0].copy()

    return pd.DataFrame(selected)


# =========================
# 8. 실제 자동차 추천
# =========================


def recommend_driving(
    df,
    origin_name,
    preferences,
    distance_ranges=None,
    limit=10,
    max_api_calls=30,
    custom_min_km=None,
    custom_max_km=None,
):

    ranges = normalize_ranges(distance_ranges)

    custom_distance = validate_custom_distance(custom_min_km, custom_max_km)

    origin = get_location(origin_name)

    print(f"\n출발지: {origin['name']}")

    print(f"위도: {origin['lat']}")

    print(f"경도: {origin['lon']}")

    if custom_distance is not None:

        minimum, maximum = custom_distance

        if maximum is None:

            print(f"직접 설정 거리: " f"{minimum}km 이상")

        else:

            print(f"직접 설정 거리: " f"{minimum}~{maximum}km")

    candidates = recommend(df, origin["lat"], origin["lon"], preferences, limit=len(df))

    print(f"1차 추천 후보: {len(candidates)}")

    candidates = prepare_distance_candidates(
        candidates, ranges, max_api_calls, custom_distance
    )

    print(f"경로 확인 예정 후보: " f"{len(candidates)}")

    results = []

    api_calls = 0

    failed = 0

    excluded = 0

    for _, row in candidates.iterrows():

        if api_calls >= max_api_calls:

            break

        api_calls += 1

        try:

            route = get_driving_route(
                origin["lat"], origin["lon"], float(row["mapy"]), float(row["mapx"])
            )

        except RuntimeError as e:

            print(e)

            failed += 1

            break

        if route is None:

            failed += 1

            print(f"[{api_calls}] " f"{row['title']} - " f"경로 확인 실패")

            continue

        distance = route["driving_km"]

        if not matches_distance(distance, ranges, custom_distance):

            excluded += 1

            print(
                f"[{api_calls}] "
                f"{row['title']} - "
                f"거리 조건 제외 "
                f"({distance:.2f}km)"
            )

            continue

        item = row.to_dict()

        item.update(route)

        results.append(item)

        print(
            f"[{api_calls}] "
            f"{row['title']} - "
            f"{distance:.2f}km / "
            f"{route['driving_minutes']:.1f}분"
        )

    print("\n===== API 사용 결과 =====")

    print(f"API 호출: {api_calls}")

    print(f"경로 확인 실패: {failed}")

    print(f"거리 조건 제외: {excluded}")

    print(f"거리 조건 충족: {len(results)}")

    if not results:

        return pd.DataFrame()

    result = pd.DataFrame(results)

    result = result.sort_values(["match_score", "driving_km"], ascending=[False, True])

    return result.head(limit).copy()


# =========================
# 9. 직접 설정 거리 테스트
# =========================

if __name__ == "__main__":

    df = load_places()

    preferences = {"purpose_tags": ["자연과 풍경"]}

    result = recommend_driving(
        df=df,
        origin_name="한국에너지공과대학교",
        preferences=preferences,
        distance_ranges=None,
        custom_min_km=150,
        custom_max_km=300,
        limit=10,
        max_api_calls=15,
    )

    if result.empty:

        print("\n추천 결과 없음")

    else:

        print("\n===== 최종 추천 =====")

        print(
            result[
                ["title", "distance_km", "driving_km", "driving_minutes", "match_score"]
            ].to_string(index=False)
        )
