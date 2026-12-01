import pandas as pd

from collections import Counter


def diversify_results(candidates, preferences=None, limit=10, penalty=3.0):

    if candidates.empty:
        return candidates.copy()

    preferences = preferences or {}

    facility_preferences = preferences.get("facility_tags", [])

    if isinstance(facility_preferences, str):
        facility_preferences = [facility_preferences]

    # 특정 시설 유형을 선택했다면
    # 기존 추천 순서 유지
    if facility_preferences and "상관없음" not in facility_preferences:

        return (
            candidates.sort_values(
                ["final_score", "driving_km"], ascending=[False, True]
            )
            .head(limit)
            .reset_index(drop=True)
        )

    remaining = candidates.to_dict("records")

    selected = []

    facility_counts = Counter()

    while remaining and len(selected) < limit:

        for item in remaining:

            facility = item["minor_name"]

            repeat_count = facility_counts[facility]

            item["ranking_score"] = round(
                item["final_score"] - penalty * repeat_count, 2
            )

        remaining.sort(key=lambda item: (-item["ranking_score"], item["driving_km"]))

        best = remaining.pop(0)

        selected.append(best)

        facility_counts[best["minor_name"]] += 1

    return pd.DataFrame(selected).reset_index(drop=True)


# 테스트 실행
if __name__ == "__main__":

    sample = pd.DataFrame(
        [
            {
                "title": "수목원 A",
                "minor_name": "수목원ㆍ정원",
                "final_score": 100,
                "driving_km": 10,
            },
            {
                "title": "수목원 B",
                "minor_name": "수목원ㆍ정원",
                "final_score": 99,
                "driving_km": 12,
            },
            {
                "title": "수목원 C",
                "minor_name": "수목원ㆍ정원",
                "final_score": 98,
                "driving_km": 15,
            },
            {
                "title": "전망대 A",
                "minor_name": "타워 / 전망대",
                "final_score": 97,
                "driving_km": 18,
            },
            {
                "title": "자연공원 A",
                "minor_name": "국립공원",
                "final_score": 95,
                "driving_km": 20,
            },
        ]
    )

    result = diversify_results(sample, preferences={}, limit=5)

    print("===== 다양성 적용 결과 =====")

    print(
        result[["title", "minor_name", "final_score", "ranking_score"]].to_string(
            index=False
        )
    )
