import datetime
import json
import os
import re
import urllib.request

# Соответствие ID домиков из index-standalone.html и секретов GitHub
SOURCES = {
    "river": [
        os.environ.get("AVITO_RIVER_ICS", "").strip(),
        os.environ.get("GCAL_RIVER_ICS", "").strip(),
    ],
    "pine": [
        os.environ.get("AVITO_PINE_ICS", "").strip(),
        os.environ.get("GCAL_PINE_ICS", "").strip(),
    ],
}


def fetch_ics(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "CalendarSync/1.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8", errors="replace")


def parse_date(raw: str) -> datetime.date | None:
    m = re.search(r"(\d{4})(\d{2})(\d{2})", raw)
    if not m:
        return None
    return datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))


def extract_ranges(ics_text: str, today: datetime.date) -> list[tuple[datetime.date, datetime.date]]:
    unfolded = re.sub(r"\r?\n[ \t]", "", ics_text)
    ranges = []

    for block in unfolded.split("BEGIN:VEVENT")[1:]:
        event = block.split("END:VEVENT")[0]
        if re.search(r"^STATUS:CANCELLED\b", event, re.MULTILINE):
            continue

        dt_start = re.search(r"^DTSTART[^:]*:(.+)$", event, re.MULTILINE)
        dt_end = re.search(r"^DTEND[^:]*:(.+)$", event, re.MULTILINE)
        if not dt_start:
            continue

        start = parse_date(dt_start.group(1))
        end = parse_date(dt_end.group(1)) if dt_end else None
        if not start:
            continue
        if not end or end <= start:
            end = start + datetime.timedelta(days=1)

        if end <= today:
            continue
        ranges.append((start, end))

    return ranges


def merge_ranges(ranges: list[tuple[datetime.date, datetime.date]]) -> list[list[str]]:
    if not ranges:
        return []
    ranges.sort()
    merged = [list(ranges[0])]
    for start, end in ranges[1:]:
        if start <= merged[-1][1]:
            if end > merged[-1][1]:
                merged[-1][1] = end
        else:
            merged.append([start, end])
    return [[s.isoformat(), e.isoformat()] for s, e in merged]


def main() -> None:
    today = datetime.date.today()
    cabins_data = {}

    for cabin_id, urls in SOURCES.items():
        all_ranges = []
        for url in urls:
            if not url:
                continue
            try:
                ics_text = fetch_ics(url)
                all_ranges.extend(extract_ranges(ics_text, today))
            except Exception as exc:
                print(f"Ошибка загрузки {cabin_id} ({url[:40]}...): {exc}")
        cabins_data[cabin_id] = merge_ranges(all_ranges)

    payload = {
        "updatedAt": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "cabins": cabins_data,
    }

    with open("busy.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()
