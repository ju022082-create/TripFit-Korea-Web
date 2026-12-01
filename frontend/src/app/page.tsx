
"use client";

import { useEffect, useState } from "react";
import dynamic from "next/dynamic";
import {
  Compass, MapPin, Search, Car, Clock,
  SlidersHorizontal, LoaderCircle, ArrowUpRight
} from "lucide-react";

const TravelMap = dynamic(
  () => import("../components/TravelMap"),
  { ssr: false }
);

const API = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
const NONE = "상관없음";

type Options = Record<string, string[]>;

type Nearby = {
  title: string;
  nearby_distance_km: number;
};

type Place = {
  contentid: string;
  title: string;
  addr1: string;
  minor_name: string;
  firstimage: string | null;
  mapx: number;
  mapy: number;
  final_score: number;
  driving_km: number;
  driving_minutes: number;
  matched_tags: string | string[];
  food_count_3km: number;
  lodging_count_5km: number;
  camping_count_5km: number;
  nearest_food: Nearby[];
  nearest_lodging: Nearby[];
  nearest_camping: Nearby[];
};

function Chips({
  values, selected, onChange
}: {
  values: string[];
  selected: string[];
  onChange: (v: string[]) => void;
}) {
  return (
    <div className="flex flex-wrap gap-2">
      {values.map(value => (
        <button
          type="button"
          key={value}
          aria-pressed={selected.includes(value)}
          onClick={() => {
            if (value === NONE) {
              onChange([NONE]);
              return;
            }
            const next = selected.includes(value)
              ? selected.filter(v => v !== value)
              : [...selected.filter(v => v !== NONE), value];
            onChange(next.length ? next : [NONE]);
          }}
          className={`rounded-xl border px-4 py-2.5 text-sm transition ${
            selected.includes(value)
              ? "border-emerald-700 bg-emerald-700 text-white"
              : "border-slate-200 bg-white text-slate-700 hover:border-emerald-500"
          }`}
        >
          {value}
        </button>
      ))}
    </div>
  );
}

export default function Home() {
  const [options, setOptions] = useState<Options>({});
  const [groups, setGroups] = useState<Options>({});
  const [total, setTotal] = useState(0);
  const [ready, setReady] = useState(false);
  const [origin, setOrigin] = useState("");
  const [ranges, setRanges] = useState([NONE]);
  const [minimum, setMinimum] = useState(50);
  const [maximum, setMaximum] = useState(300);
  const [unlimited, setUnlimited] = useState(false);
  const [prefs, setPrefs] = useState<Options>({});
  const [selectedGroups, setSelectedGroups] = useState([NONE]);
  const [details, setDetails] = useState<Options>({});
  const [lodging, setLodging] = useState(NONE);
  const [results, setResults] = useState<Place[]>([]);

  const [start, setStart] = useState<{
    name: string;
    lat: number;
    lon: number;
  } | null>(null);
  const [labels, setLabels] = useState<Record<string, string>>({});
  const [searchedOrigin, setSearchedOrigin] = useState("");
  const [loading, setLoading] = useState(false);
  const [searched, setSearched] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all(
      ["options", "interest-groups", "health"].map(async path => {
        const response = await fetch(`${API}/api/${path}`);
        if (!response.ok) throw new Error("API connection failed");
        return response.json();
      })
    ).then(([o, g, h]) => {
      setOptions(o);
      setGroups(g);
      setTotal(h.total_places);
      setReady(true);
    }).catch(() => {
      setError("백엔드 서버에 연결할 수 없습니다. 서버를 확인한 후 새로고침해 주세요.");
    });
  }, []);

  const custom = ranges.includes("직접 설정");

  function updateRanges(next: string[]) {
    const added = next.find(v => !ranges.includes(v));
    if (added === "직접 설정") {
      setRanges(["직접 설정"]);
    } else if (added === NONE) {
      setRanges([NONE]);
    } else {
      const filtered = added
        ? next.filter(v => v !== "직접 설정" && v !== NONE)
        : next;
      setRanges(filtered.length ? filtered : [NONE]);
    }
  }

  function preference(key: string, title: string) {
    return (
      <div className="space-y-3">
        <h3 className="font-semibold">{title}</h3>
        <Chips
          values={options[key] || []}
          selected={prefs[key] || [NONE]}
          onChange={v => setPrefs(old => ({ ...old, [key]: v }))}
        />
      </div>
    );
  }

  async function recommend() {
    setError("");

    if (!origin.trim()) {
      setError("출발지를 입력해 주세요.");
      return;
    }

    if (custom && (
      !Number.isFinite(minimum) ||
      minimum < 0 ||
      (!unlimited && (
        !Number.isFinite(maximum) || maximum < minimum
      ))
    )) {
      setError("이동거리 범위를 다시 확인해 주세요.");
      return;
    }

    setLoading(true);
    setSearched(false);
    setResults([]);

    const interestGroups = Object.fromEntries(
      selectedGroups.filter(g => g !== NONE).map(g => [
        g, (details[g] || []).filter(v => v !== NONE)
      ])
    );

    try {
      const response = await fetch(`${API}/api/recommend`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          origin_name: origin.trim(),
          preferences: prefs,
          interest_groups: interestGroups,
          distance_ranges: custom ? [] : ranges,
          lodging_importance: lodging,
          custom_min_km: custom ? minimum : null,
          custom_max_km: custom && !unlimited ? maximum : null
        })
      });

      if (!response.ok) throw new Error("Recommendation failed");

      const data = await response.json();

      setResults(data.results || []);
      setStart(data.start || null);
      setLabels(data.interest_labels || {});
      setSearchedOrigin(data.start?.name || data.origin);
      setSearched(true);
    } catch {
      setError("추천 중 오류가 발생했습니다. 출발지와 서버 상태를 확인해 주세요.");
    } finally {
      setLoading(false);
    }
  }

  function matchedText(value: Place["matched_tags"]) {
    let text = Array.isArray(value) ? value.join(", ") : value || "";
    for (const [token, label] of Object.entries(labels)) {
      text = text.split(token).join(label);
    }
    return text || "선호 조건 없음";
  }

  const panel = "rounded-3xl border border-slate-200 bg-white p-5 shadow-sm sm:p-8";

  return (
    <main className="min-h-screen bg-[#f4f7f4] text-slate-800">
      <header className="border-b border-emerald-100 bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-5 py-5">
          <div className="flex items-center gap-2 font-bold text-xl text-emerald-800">
            <Compass size={30} />
            TripFit Korea
          </div>
          <span className="text-xs text-slate-500 sm:text-sm">
            국내 맞춤 여행 추천
          </span>
        </div>
      </header>

      <div className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:py-10">
        <section className="rounded-3xl bg-gradient-to-br from-emerald-950 via-emerald-800 to-teal-600 px-7 py-12 text-white sm:px-12 sm:py-16">
          <p className="mb-4 text-sm font-medium tracking-widest text-emerald-200">
            DISCOVER YOUR KOREA
          </p>
          <h1 className="text-3xl font-bold leading-tight sm:text-5xl">
            당신의 취향에서<br />시작하는 여행
          </h1>
          <p className="mt-5 text-emerald-100">
            원하는 거리와 관심 분야에 맞는 국내 여행지를 발견하세요.
          </p>
          <p className="mt-7 inline-block rounded-full bg-white/15 px-4 py-2 text-sm">
            {total ? `${total.toLocaleString()}개의 관광 및 편의시설 데이터` : "관광 데이터 연결 중"}
          </p>
        </section>

        <section className={panel}>
          <h2 className="mb-5 text-xl font-bold">01. 출발지와 이동거리</h2>

          <div className="flex items-center gap-3 rounded-xl border border-slate-200 px-4">
            <MapPin className="shrink-0 text-emerald-700" />
            <input
              value={origin}
              onChange={e => setOrigin(e.target.value)}
              placeholder="예: 한국에너지공과대학교"
              className="w-full bg-transparent py-4 outline-none"
            />
          </div>

          <p className="mb-3 mt-6 font-semibold">희망 이동거리</p>
          <Chips
            values={[NONE, "근거리", "중거리", "장거리", "직접 설정"]}
            selected={ranges}
            onChange={updateRanges}
          />

          {custom ? (
            <div className="mt-5 space-y-4 rounded-xl bg-emerald-50 p-4">
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={unlimited}
                  onChange={e => setUnlimited(e.target.checked)}
                />
                최대 이동거리 제한 없음
              </label>
              <div className="grid grid-cols-2 gap-3">
                <label className="text-sm">
                  최소 거리 (km)
                  <input type="number" min={0} value={minimum}
                    onChange={e => setMinimum(Number(e.target.value))}
                    className="mt-2 w-full rounded-lg border bg-white p-3" />
                </label>
                <label className="text-sm">
                  최대 거리 (km)
                  <input type="number" min={0} value={maximum}
                    disabled={unlimited}
                    onChange={e => setMaximum(Number(e.target.value))}
                    className="mt-2 w-full rounded-lg border bg-white p-3 disabled:opacity-40" />
                </label>
              </div>
            </div>
          ) : (
            <p className="mt-3 text-xs leading-relaxed text-slate-500">
              근거리: 15km 이하 · 중거리: 15km 초과 - 50km 이하 · 장거리: 50km 초과
            </p>
          )}
        </section>

        <section className={panel}>
          <h2 className="mb-5 text-xl font-bold">02. 여행 목적</h2>
          {preference("purpose_tags", "어떤 여행을 원하시나요?")}
        </section>

        <section className={panel}>
          <h2 className="mb-5 text-xl font-bold">03. 관심 분야</h2>
          <Chips
            values={[NONE, ...Object.keys(groups)]}
            selected={selectedGroups}
            onChange={setSelectedGroups}
          />

          <details className="mt-5 rounded-xl bg-slate-50 p-4">
            <summary className="cursor-pointer font-medium">
              세부 관심 분야 선택 (선택사항)
            </summary>
            <div className="mt-4 space-y-5">
              {selectedGroups.filter(g => g !== NONE).map(g => (
                <div key={g} className="space-y-3">
                  <h3 className="font-semibold">{g}</h3>
                  <Chips
                    values={[NONE, ...(groups[g] || [])]}
                    selected={details[g] || [NONE]}
                    onChange={v => setDetails(old => ({ ...old, [g]: v }))}
                  />
                </div>
              ))}
              <p className="text-sm text-slate-500">
                세부 분야를 선택하지 않으면 해당 분야 전체를 적용합니다.
              </p>
            </div>
          </details>
        </section>

        <section className={panel}>
          <h2 className="mb-5 text-xl font-bold">04. 숙박 중요도</h2>
          <div className="flex flex-wrap gap-3">
            {[NONE, "있으면 좋음", "중요함"].map(v => (
              <button
                key={v}
                aria-pressed={lodging === v}
                onClick={() => setLodging(v)}
                className={`rounded-xl border px-5 py-3 text-sm ${
                  lodging === v
                    ? "border-emerald-700 bg-emerald-700 text-white"
                    : "border-slate-200 bg-white"
                }`}
              >
                {v}
              </button>
            ))}
          </div>
        </section>

        <details className={panel}>
          <summary className="cursor-pointer font-bold text-lg">
            <SlidersHorizontal className="mr-2 inline" size={20} />
            상세 여행 조건 (선택사항)
          </summary>
          <div className="mt-6 space-y-6">
            {preference("facility_tags", "시설 유형")}
            {preference("space_tags", "공간 특성")}
            {preference("activity_tags", "희망 활동")}
            {preference("companion_tags", "동행 유형")}
            {preference("weather_tags", "날씨 적합성")}
          </div>
        </details>

        {error && (
          <div role="alert" className="rounded-xl bg-red-50 p-4 text-red-700">
            {error}
          </div>
        )}

        <button
          onClick={recommend}
          disabled={loading || !ready}
          className="flex w-full items-center justify-center gap-3 rounded-2xl bg-emerald-700 p-5 text-lg font-bold text-white shadow-lg transition hover:bg-emerald-800 disabled:opacity-50"
        >
          {loading ? <LoaderCircle className="animate-spin" /> : <Search />}
          {loading ? "여행지를 분석하고 있습니다..." : "나에게 맞는 여행지 찾기"}
        </button>

        {loading && (
          <p className="text-center text-sm text-slate-500">
            실제 자동차 이동거리와 주변 시설을 분석하고 있습니다.
            잠시 기다려 주세요.
          </p>
        )}

        {searched && (
          <section className="space-y-5">
            <div className="pt-5">
              <h2 className="text-2xl font-bold">
                맞춤 여행지 추천 결과 ({results.length}개)
              </h2>
              <p className="mt-2 text-sm text-slate-500">
                검색된 출발지: {searchedOrigin}
              </p>
              <p className="mt-1 text-xs text-slate-500">
                추천 점수는 실제 평점이 아니며, 주변 시설은 등록 데이터와 직선거리 기준입니다.
              </p>
            </div>

            {!results.length && (
              <div className={panel}>
                확인한 후보 중 조건에 맞는 여행지가 없습니다.
                조건을 변경해 보세요.
              </div>
            )}

            {results.length > 0 && (
              <div className={panel}>
                <h2 className="mb-5 text-xl font-bold">
                  추천 여행지 지도
                </h2>
                <TravelMap start={start} places={results} />
              </div>
            )}

            {results.map((place, index) => (
              <article key={place.contentid} className={panel}>
                <div className="grid gap-5 sm:grid-cols-[240px_1fr]">
                  <div className="overflow-hidden rounded-2xl bg-emerald-50">
                    {place.firstimage?.startsWith("https://") ? (
                      /* eslint-disable-next-line @next/next/no-img-element */
                      <img src={place.firstimage} alt={place.title}
                        className="h-52 w-full object-cover" loading="lazy" />
                    ) : (
                      <div className="flex h-52 items-center justify-center text-sm text-slate-400">
                        등록된 사진 없음
                      </div>
                    )}
                  </div>

                  <div>
                    <span className="text-sm font-medium text-emerald-700">
                      추천 {index + 1} · {place.minor_name}
                    </span>
                    <h3 className="mt-2 text-2xl font-bold">{place.title}</h3>
                    <p className="mt-2 text-sm text-slate-500">{place.addr1}</p>

                    <div className="mt-5 grid grid-cols-3 gap-2">
                      {[
                        ["추천 점수", `${place.final_score.toFixed(1)}점`],
                        ["자동차 거리", `${place.driving_km.toFixed(1)}km`],
                        ["예상 시간", `${Math.round(place.driving_minutes)}분`]
                      ].map(([name, value]) => (
                        <div key={name} className="rounded-xl bg-emerald-50 p-3">
                          <p className="text-xs text-slate-500">{name}</p>
                          <p className="mt-1 font-bold text-emerald-800">{value}</p>
                        </div>
                      ))}
                    </div>

                    <p className="mt-4 text-sm">
                      일치 조건: {matchedText(place.matched_tags)}
                    </p>
                  </div>
                </div>

                <div className="mt-5 grid grid-cols-3 gap-2 border-t pt-5 text-center text-sm">
                  <div>음식점 (3km)<br /><strong>{place.food_count_3km}개</strong></div>
                  <div>숙박 (5km)<br /><strong>{place.lodging_count_5km}개</strong></div>
                  <div>캠핑 (5km)<br /><strong>{place.camping_count_5km}개</strong></div>
                </div>

                <details className="mt-5 rounded-xl bg-slate-50 p-4">
                  <summary className="cursor-pointer font-medium">
                    주변 편의시설 보기
                  </summary>
                  {([
                    ["음식점", place.nearest_food],
                    ["숙박시설", place.nearest_lodging],
                    ["캠핑시설", place.nearest_camping]
                  ] as [string, Nearby[]][]).map(([name, items]) => (
                    <div key={name} className="mt-4">
                      <h4 className="font-semibold">{name}</h4>
                      {items?.length ? items.map((item, i) => (
                        <p key={i} className="mt-1 text-sm text-slate-600">
                          {item.title} · {item.nearby_distance_km.toFixed(2)}km
                        </p>
                      )) : <p className="text-sm text-slate-400">등록 시설 없음</p>}
                    </div>
                  ))}
                </details>

                <a
                  href={`https://map.kakao.com/link/map/${encodeURIComponent(place.title)},${place.mapy},${place.mapx}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="mt-5 inline-flex items-center gap-2 font-semibold text-emerald-700"
                >
                  카카오맵에서 위치 확인 <ArrowUpRight size={16} />
                </a>
              </article>
            ))}
          </section>
        )}

        <footer className="py-8 text-center text-xs leading-relaxed text-slate-500">
          TripFit Korea · 국내 데이터 기반 여행 추천 서비스<br />
          관광 데이터 출처: 한국관광공사 TourAPI
        </footer>
      </div>
    </main>
  );
}
