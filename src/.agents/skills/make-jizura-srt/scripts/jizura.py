"""Build JIZURA lyric captions from original vocal cues and editorial gap captions."""
import argparse
from dataclasses import dataclass, replace
from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

CLOCK = r"\d+:[0-5]\d:[0-5]\d[,.]\d{1,3}"
TIMING = re.compile(rf"^[ \t]*({CLOCK})[ \t]*-->[ \t]*({CLOCK})([ \t]+[^\n]*)?$")


@dataclass(frozen=True)
class Cue:
    start: int
    end: int
    text: str
    settings: str = ""


def milliseconds(value):
    value = value.strip().replace(",", ".")
    if not re.fullmatch(r"(?:\d+:){0,2}\d+(?:\.\d{1,3})?", value):
        raise ValueError(f"時刻を秒・分:秒・時:分:秒のいずれかで指定してください ({value})")
    whole, _, fraction = value.partition(".")
    parts = [int(part) for part in whole.split(":")]
    if any(part >= 60 for part in parts[1:]):
        raise ValueError(f"時刻の分または秒が範囲外です ({value})")
    seconds = 0
    for part in parts:
        seconds = seconds * 60 + part
    return seconds * 1000 + int(fraction.ljust(3, "0"))


def stamp(ms):
    seconds, frac = divmod(ms, 1000)
    minutes, sec = divmod(seconds, 60)
    hour, minute = divmod(minutes, 60)
    return f"{hour:02d}:{minute:02d}:{sec:02d},{frac:03d}"


def read_srt(path, total):
    data = path.read_bytes()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        raw = data.decode("utf-16")
    else:
        try:
            raw = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            raw = data.decode("cp932")
    raw = raw.replace("\r\n", "\n").replace("\r", "\n").strip("\n")
    if not raw.strip():
        return []
    cues = []
    for i, block in enumerate(re.split(r"\n[ \t]*\n(?:[ \t]*\n)*", raw), 1):
        if not block.strip():
            continue
        lines = block.split("\n")
        if lines[0].strip().isdecimal():
            lines.pop(0)
        match = TIMING.fullmatch(lines[0]) if lines else None
        text = "\n".join(lines[1:])
        if not match or not text.strip():
            raise ValueError(f"入力の第{i}区画の時刻または本文を確認してください")
        start, end = map(milliseconds, match.group(1, 2))
        if end <= start or end > total:
            raise ValueError(f"入力の第{i}区画の長さまたは曲尺を確認してください ({stamp(start)} ～ {stamp(end)})")
        if cues and start < cues[-1].end:
            raise ValueError(f"入力の第{i}区画の開始が直前の終了より早く、重複または順序違いです ({stamp(start)})")
        cues.append(Cue(start, end, text, match.group(3) or ""))
    return cues


def equal_intervals(start, end, count):
    bounds = [start + (end - start) * i // count for i in range(count + 1)]
    return zip(bounds, bounds[1:])


def gaps(cues, total):
    previous = 0
    for cue in cues:
        if previous < cue.start:
            yield previous, cue.start
        previous = cue.end
    if previous < total:
        yield previous, total


def main_cuts(path, total):
    """Only the final main timeline controls captions. Ignore floating inserts."""
    if path is None:
        return []
    plan = json.loads(path.read_text(encoding="utf-8-sig"), parse_float=Decimal)
    if (not isinstance(plan, dict) or plan.get("format") not in ("mv-video-plan/1", "mv-video-plan/2")
            or not isinstance(plan.get("cuts"), list)):
        raise ValueError("mv-video-plan/1 または /2 の企画JSONを指定してください")

    def ms(value):
        if type(value) not in (int, Decimal) or not 0 <= value <= total // 1000 + 1:
            raise ValueError("企画の時刻は秒単位の数値で指定してください")
        return int((Decimal(value) * 1000).to_integral_value(rounding=ROUND_HALF_UP))

    if ms(plan.get("song_duration")) != total:
        raise ValueError("企画と指定した曲尺が一致しません")
    cuts, ids, cursor = [], set(), 0
    for row in plan["cuts"]:
        if not isinstance(row, dict) or row.get("kind") not in ("main", "cutin"):
            raise ValueError("企画のカット種別を確認してください")
        if row["kind"] == "cutin":
            continue
        cid = row.get("id")
        start, end = ms(row.get("start")), ms(row.get("end"))
        if not isinstance(cid, str) or not cid or cid in ids or start != cursor or end <= start:
            raise ValueError(f"本編のID、時刻、連続性を確認してください ({cid})")
        ids.add(cid)
        cuts.append((cid, start, end))
        cursor = end
    if not cuts or cursor != total:
        raise ValueError("本編が曲末までつながっていません")
    return cuts


def gap_cuts(start, end, cuts):
    # A cut can include lyrics on either side. Never extend beyond the actual gap.
    spans = [(cid, max(a, start), min(b, end)) for cid, a, b in cuts if a < end and b > start]
    # Avoid flashing a caption for a sliver of the adjacent vocal shot.
    if len(spans) > 1 and spans[0][2] - start < 1000:
        spans.pop(0)
        cid, _, b = spans[0]
        spans[0] = cid, start, b
    if len(spans) > 1 and end - spans[-1][1] < 1000:
        spans.pop()
        cid, a, _ = spans[-1]
        spans[-1] = cid, a, end
    return spans


def gap_template(cues, total, cuts):
    return {f"{a}-{b}": {cid: [] for cid, _, _ in gap_cuts(a, b, cuts)} if cuts else []
            for a, b in gaps(cues, total)}


def flat_intervals(start, end, count, spans):
    """Reuse old word lists in order, placing changes at as many real cuts as possible."""
    if not spans:
        return equal_intervals(start, end, count)
    if count < len(spans):
        # Pick actual boundaries nearest the ideal display times, keeping room for the rest.
        bounds = [start]
        first = 1
        for i in range(1, count):
            target = start + (end - start) * i // count
            chosen = min(range(first, len(spans) - (count - i) + 1),
                         key=lambda j: abs(spans[j][1] - target))
            bounds.append(spans[chosen][1])
            first = chosen + 1
        return zip(bounds, bounds[1:] + [end])
    counts = [1] * len(spans)
    for _ in range(count - len(spans)):
        longest = max(range(len(spans)), key=lambda i: (spans[i][2] - spans[i][1]) / counts[i])
        counts[longest] += 1
    return (pair for (_, a, b), n in zip(spans, counts) for pair in equal_intervals(a, b, n))


def with_captions(cues, total, words, cuts=()):
    intervals = list(gaps(cues, total))
    expected = {f"{start}-{end}" for start, end in intervals}
    if not isinstance(words, dict) or set(words) != expected:
        raise ValueError("表示語JSONの区間を gaps の出力と一致させてください")
    rows = list(cues)
    lyrics_ending_at = {cue.end: i for i, cue in enumerate(cues)}
    for start, end in intervals:
        key = f"{start}-{end}"
        captions = words[key]
        spans = gap_cuts(start, end, cuts)
        times = None
        if isinstance(captions, dict):
            if not spans or captions.keys() != {cid for cid, _, _ in spans}:
                raise ValueError(f"{key}: 表示語の本編IDを gaps --plan の結果と一致させてください")
            groups = [(a, b, captions[cid]) for cid, a, b in spans]
            if any(not isinstance(group, list) or not 1 <= len(group) <= b - a for a, b, group in groups):
                raise ValueError(f"{key}: 器楽区間は各カットに1語以上、歌の継ぎ目は区間全体を [] にします")
            captions = [word for _, _, group in groups for word in group]
            times = (pair for a, b, group in groups for pair in equal_intervals(a, b, len(group)))
        if not isinstance(captions, list) or len(captions) > end - start:
            raise ValueError(f"{key}: 表示語を配列で指定してください")
        if captions:
            if times is None:
                times = flat_intervals(start, end, len(captions), spans)
            for (a, b), word in zip(times, captions):
                if not isinstance(word, str) or not word.strip() or any(
                    not line.strip() for line in word.split("\n")
                ) or "\r" in word:
                    raise ValueError(f"{key}: 空行を含まない表示語を指定してください")
                rows.append(Cue(a, b, word))
        elif start in lyrics_ending_at and end < total and end - start <= 2000:
            i = lyrics_ending_at[start]
            rows[i] = replace(rows[i], end=end)
    if not rows:
        raise ValueError("表示できる字幕がありません")
    return sorted(rows, key=lambda cue: cue.start)


def save_checked(rows, total, destination):
    blocks = [f"{i}\n{stamp(cue.start)} --> {stamp(cue.end)}{cue.settings}\n{cue.text}\n"
              for i, cue in enumerate(rows, 1)]
    payload = "\n".join(blocks).encode("utf-8")
    with NamedTemporaryFile(dir=destination.parent, delete=False) as stream:
        staged = Path(stream.name)
    try:
        staged.write_bytes(payload)
        if staged.read_bytes() != payload or read_srt(staged, total) != rows:
            raise ValueError("保存したSRTと予定した字幕の時刻・本文が一致しません")
        staged.replace(destination)
    finally:
        staged.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    inspect = commands.add_parser("gaps")
    build = commands.add_parser("build")
    for command in (inspect, build):
        command.add_argument("lyrics", type=Path)
        command.add_argument("duration", type=milliseconds)
        command.add_argument("--plan", type=Path, help="確定した mv-video-plan.json（本編の器楽字幕を同期）")
    build.add_argument("words", type=Path)
    build.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        cues = read_srt(args.lyrics, args.duration)
        cuts = main_cuts(args.plan, args.duration)
        if args.command == "gaps":
            print(json.dumps(gap_template(cues, args.duration, cuts), ensure_ascii=False, indent=2))
            return
        if any(p and args.output.resolve() == p.resolve() for p in (args.lyrics, args.words, args.plan)):
            raise ValueError("出力先には元歌詞SRT・表示語JSON・企画JSONとは別のファイルを指定してください")
        words = json.loads(args.words.read_text(encoding="utf-8-sig"))
        rows = with_captions(cues, args.duration, words, cuts)
        save_checked(rows, args.duration, args.output)
        print(f"PASS {args.output.name}: {len(cues)} lyric cues, {len(rows)} total cues")
    except (ValueError, OSError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
