
import json
import math

from pathlib import Path
from functools import lru_cache
from threading import Lock

import numpy as np
import pandas as pd

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from recommend_engine import load_places
from tripfit_engine import recommend_trip
from recommend_driving import get_location


BASE = Path(__file__).resolve().parent

app = FastAPI(
    title="TripFit Korea API",
    description="Domestic Travel Recommendation API",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "https://trip-fit-korea-web.vercel.app"
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"]
)

search_lock = Lock()


@lru_cache(maxsize=1)
def get_data():
    return load_places()


@lru_cache(maxsize=1)
def get_options():
    with open(
        BASE / "search_options.json",
        encoding="utf-8"
    ) as f:
        return json.load(f)




@lru_cache(maxsize=1)
def get_interest_groups():

    options = get_options()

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

    actual = set(options["interest_tags"]) - {"\uc0c1\uad00\uc5c6\uc74c"}

    GROUPS = {
        key: sorted(set(values) & actual)
        for key, values in GROUPS.items()
    }

    assigned = set().union(*map(set, GROUPS.values()))

    other = list(GROUPS)[-1]

    GROUPS[other] = sorted(
        set(GROUPS[other]) | (actual - assigned)
    )

    return GROUPS


def prepare_interest_data(source, selections):

    if not selections:
        return source, [], {}

    data = source.copy()

    available = get_interest_groups()

    labels = {}
    virtual = []
    broad = []

    for name, details in selections.items():

        if name not in available:
            continue

        allowed = set(available[name])

        if details:

            virtual.extend(
                sorted(set(details) & allowed)
            )

        elif allowed:

            if len(allowed) == 1:
                virtual.extend(allowed)
            else:
                token = "__group_" + str(len(labels))
                labels[token] = name
                virtual.append(token)
                broad.append((token, allowed))

    data["interest_tags"] = data["interest_tags"].map(
        lambda tags: set(tags) | {
            token for token, group in broad
            if set(tags) & group
        }
    )

    return data, list(dict.fromkeys(virtual)), labels


@app.get("/api/interest-groups")
def interest_groups():
    return get_interest_groups()


class RecommendationRequest(BaseModel):

    origin_name: str = Field(
        min_length=1,
        max_length=200
    )

    preferences: dict[str, list[str]] = Field(
        default_factory=dict
    )

    interest_groups: dict[str, list[str]] = Field(
        default_factory=dict
    )

    distance_ranges: list[str] = Field(
        default_factory=list
    )

    lodging_importance: str = "\uc0c1\uad00\uc5c6\uc74c"

    custom_min_km: float | None = Field(
        default=None,
        ge=0,
        allow_inf_nan=False
    )

    custom_max_km: float | None = Field(
        default=None,
        ge=0,
        allow_inf_nan=False
    )


def clean_value(value):

    if value is None:
        return None

    if isinstance(value, dict):
        return {
            str(k): clean_value(v)
            for k, v in value.items()
        }

    if isinstance(value, set):
        return [
            clean_value(v)
            for v in sorted(value, key=str)
        ]

    if isinstance(value, (list, tuple)):
        return [clean_value(v) for v in value]

    if isinstance(value, np.generic):
        return clean_value(value.item())

    if isinstance(value, float):
        if not math.isfinite(value):
            return None

    if pd.isna(value):
        return None

    return value


@app.get("/")
def root():

    return {
        "service": "TripFit Korea",
        "status": "running",
        "version": "1.0.0"
    }


@app.get("/api/health")
def health():

    df = get_data()

    return {
        "status": "ok",
        "total_places": len(df)
    }


@app.get("/api/options")
def options():

    return get_options()


@app.post("/api/recommend")
def recommend(request: RecommendationRequest):

    origin = request.origin_name.strip()

    if not origin:
        raise HTTPException(
            status_code=400,
            detail="Origin is required."
        )

    minimum = request.custom_min_km
    maximum = request.custom_max_km

    if minimum is not None and maximum is not None:
        if minimum > maximum:
            raise HTTPException(
                status_code=400,
                detail="Invalid distance range."
            )

    try:

        with search_lock:

            df = get_data()

            prefs = dict(request.preferences)

            df, tags, labels = prepare_interest_data(
                df,
                request.interest_groups
            )

            if request.interest_groups:
                prefs["interest_tags"] = tags

            start = get_location(origin)

            result = recommend_trip(
                df=df,
                origin_name=origin,
                preferences=prefs,
                distance_ranges=request.distance_ranges,
                lodging_importance=request.lodging_importance,
                limit=10,
                max_api_calls=30,
                custom_min_km=minimum,
                custom_max_km=maximum
            )

        records = [
            clean_value(record)
            for record in result.to_dict("records")
        ]

        return {
            "status": "success",
            "origin": origin,
            "start": clean_value(start),
            "interest_labels": labels,
            "count": len(records),
            "results": records
        }

    except HTTPException:
        raise

    except Exception as error:

        print(type(error).__name__)

        raise HTTPException(
            status_code=500,
            detail="Recommendation failed."
        ) from error
