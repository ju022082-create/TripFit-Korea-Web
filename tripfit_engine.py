import pandas as pd

from recommend_engine import load_places, normalize_preferences

from recommend_driving import recommend_driving

from nearby_facilities import prepare_facilities, analyze_nearby

from diversify_results import diversify_results

# =========================
# 1. 숙박 접근성 점수
# =========================


def calculate_lodging_score(nearby):

    count = nearby["lodging_count_5km"]

    if count == 0:
        return 0.0

    nearest = nearby["nearest_lodging"]

    distance = nearest[0]["nearby_distance_km"]

    count_score = min(count / 10, 1) * 50

    distance_score = max(0, 1 - distance / 5) * 50

    return round(count_score + distance_score, 2)


# =========================
# 2. 최종 추천 점수
# =========================


def calculate_final_score(match_score, lodging_score, lodging_importance):

    weights = {"상관없음": 0, "있으면 좋음": 0.15, "중요함": 0.30}

    weight = weights.get(lodging_importance, 0)

    return round(match_score * (1 - weight) + lodging_score * weight, 2)


# =========================
# 3. 통합 여행지 추천
# =========================



def select_balanced_results(
    candidates,
    preferences,
    distance_ranges,
    custom_min_km,
    custom_max_km,
    limit
):

    if candidates.empty or limit <= 0:
        return candidates.head(0).copy()

    bands = []

    if custom_min_km is not None or custom_max_km is not None:

        minimum = float(custom_min_km or 0)

        if custom_max_km is None:

            step = max(50.0, minimum * 0.25)

            bands = [
                (minimum, minimum + step),
                (minimum + step, minimum + step * 2),
                (minimum + step * 2, None)
            ]

        else:

            maximum = float(custom_max_km)

            if maximum == minimum:

                return diversify_results(
                    candidates=candidates,
                    preferences=preferences,
                    limit=limit,
                    penalty=3.0
                )

            step = (maximum - minimum) / 3

            bands = [
                (minimum, minimum + step),
                (minimum + step, minimum + step * 2),
                (minimum + step * 2, maximum)
            ]

        distance = candidates["driving_km"]

        pools = []

        for index, (lower, upper) in enumerate(bands):

            mask = distance >= lower

            if upper is not None:

                if index == len(bands) - 1:
                    mask = mask & (distance <= upper)
                else:
                    mask = mask & (distance < upper)

            pools.append(candidates.loc[mask].copy())

    else:

        if isinstance(distance_ranges, str):
            distance_ranges = [distance_ranges]

        ranges = set(distance_ranges or [])

        no_preference = "\uc0c1\uad00\uc5c6\uc74c"

        if no_preference in ranges or len(ranges) <= 1:

            return diversify_results(
                candidates=candidates,
                preferences=preferences,
                limit=limit,
                penalty=3.0
            )

        distance = candidates["driving_km"]

        pools = []

        if "\uadfc\uac70\ub9ac" in ranges:
            pools.append(
                candidates.loc[distance <= 15].copy()
            )

        if "\uc911\uac70\ub9ac" in ranges:
            pools.append(
                candidates.loc[
                    (distance > 15) & (distance <= 50)
                ].copy()
            )

        if "\uc7a5\uac70\ub9ac" in ranges:
            pools.append(
                candidates.loc[distance > 50].copy()
            )

    ranked_pools = []

    for pool in pools:

        if pool.empty:
            continue

        ranked = diversify_results(
            candidates=pool,
            preferences=preferences,
            limit=len(pool),
            penalty=3.0
        )

        ranked_pools.append(
            iter(ranked.to_dict("records"))
        )

    selected = []
    used_ids = set()
    active = ranked_pools.copy()

    while active and len(selected) < limit:

        for iterator in active.copy():

            if len(selected) >= limit:
                break

            found = False

            for item in iterator:

                place_id = item["contentid"]

                if place_id in used_ids:
                    continue

                selected.append(item)
                used_ids.add(place_id)

                found = True
                break

            if not found:
                active.remove(iterator)

    if not selected:
        return candidates.head(0).copy()

    result = pd.DataFrame(selected)

    print("\n===== Final distance distribution =====")

    for index, row in result.iterrows():

        print(
            f"{index + 1}. "
            f"{row['title']} - "
            f"{row['driving_km']:.2f} km"
        )

    return result


def recommend_trip(
    df,
    origin_name,
    preferences,
    distance_ranges=None,
    lodging_importance="상관없음",
    limit=10,
    max_api_calls=30,
    custom_min_km=None,
    custom_max_km=None,
):

    # 실제 자동차 거리 기반 후보 확보
    # 사용자 지정 최소·최대 이동거리 전달

    candidates = recommend_driving(
        df=df,
        origin_name=origin_name,
        preferences=preferences,
        distance_ranges=distance_ranges,
        limit=max_api_calls,
        max_api_calls=max_api_calls,
        custom_min_km=custom_min_km,
        custom_max_km=custom_max_km,
    )

    if candidates.empty:
        return pd.DataFrame()

    # 주변 시설 데이터 준비

    facilities = prepare_facilities(df)

    results = []

    for _, place in candidates.iterrows():

        # 주변 시설 분석

        nearby = analyze_nearby(place, facilities)

        # 숙박 접근성 계산

        lodging_score = calculate_lodging_score(nearby)

        # 최종 추천 점수 계산

        final_score = calculate_final_score(
            place["match_score"], lodging_score, lodging_importance
        )

        item = place.to_dict()

        item.update(nearby)

        item["lodging_score"] = lodging_score

        item["final_score"] = final_score

        results.append(item)

    result = pd.DataFrame(results)

    # 최종 점수 기준 정렬

    result = result.sort_values(["final_score", "driving_km"], ascending=[False, True])

    # 추천 결과 다양성 적용

    return select_balanced_results(
        candidates=result,
        preferences=preferences,
        distance_ranges=distance_ranges,
        custom_min_km=custom_min_km,
        custom_max_km=custom_max_km,
        limit=limit
    )


# =========================
# 4. 결과 출력
# =========================


def print_results(result, preferences):

    print("\n===== TripFit Korea 최종 추천 =====")

    if result.empty:

        print("추천 가능한 여행지가 없습니다.")

        return

    has_preferences = any(normalize_preferences(preferences).values())

    for rank, (_, row) in enumerate(result.iterrows(), start=1):

        print(f"\n{rank}. {row['title']}")

        print(f"   최종 추천 점수: " f"{row['final_score']:.1f}점")

        if has_preferences:

            print(f"   조건 적합도: " f"{row['match_score']:.1f}점")

        else:

            print("   조건 적합도: 선호 조건 없음")

        print(f"   자동차 이동거리: " f"{row['driving_km']:.2f}km")

        print(f"   예상 소요시간: " f"{row['driving_minutes']:.1f}분")

        print(f"   일치 태그: " f"{row['matched_tags'] or '조건 없음'}")

        print(f"   1km 이내 음식점: " f"{row['food_count_1km']}개")

        print(f"   3km 이내 음식점: " f"{row['food_count_3km']}개")

        print(f"   5km 이내 숙박시설: " f"{row['lodging_count_5km']}개")

        print(f"   5km 이내 캠핑시설: " f"{row['camping_count_5km']}개")

        print(f"   숙박 접근성: " f"{row['lodging_score']:.1f}점")

        if row["nearest_lodging"]:

            nearest = row["nearest_lodging"][0]

            print(
                f"   가장 가까운 숙박시설: "
                f"{nearest['title']} "
                f"({nearest['nearby_distance_km']:.2f}km)"
            )

        print(f"   시설 유형: {row['minor_name']}")

        print(f"   주소: {row['addr1']}")


# =========================
# 5. 테스트 실행
# =========================

if __name__ == "__main__":

    df = load_places()

    preferences = {"purpose_tags": ["자연과 풍경"]}

    result = recommend_trip(
        df=df,
        origin_name="한국에너지공과대학교",
        preferences=preferences,
        distance_ranges=None,
        custom_min_km=150,
        custom_max_km=300,
        lodging_importance="중요함",
        limit=10,
        max_api_calls=15,
    )

    print_results(result, preferences)
