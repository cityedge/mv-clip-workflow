"""Suggest main-cut times, using SRT cue starts and editorial section decisions."""
import argparse
from bisect import bisect_left, bisect_right
import json
from pathlib import Path
import sys

# The two skills ship together. Use the same cue parser, clock and rounding as JIZURA.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "make-jizura-srt/scripts"))
from jizura import equal_intervals, milliseconds, read_srt


def vocal_cuts(start, end, starts, target):
    # Use starts, not printed line breaks. Only add internal points to unavoidable >30 s spans.
    anchors = [start, *(t for t in starts if start < t < end), end]
    points = [start]
    for left, right in zip(anchors, anchors[1:]):
        length = right - left
        count = 1
        if length > 30000:
            count = max(2, (length + target // 2) // target) if target else (length + 29999) // 30000
        points.extend(b for _, b in equal_intervals(left, right, count))

    if not target and all(b - a >= 1000 for a, b in zip(points, points[1:])):
        return list(zip(points, points[1:]))

    # For each feasible cut count, minimize variation across the *whole* phrase.
    # A locally nearest boundary can otherwise leave an unusably short last cut.
    paths = [{0: (0, None)}]
    for i, stop in enumerate(points[1:], 1):
        best = {}
        for j in range(i - 1, -1, -1):
            length = stop - points[j]
            if length > 30000:
                break
            if length < 1000:
                continue
            for n, (score, _) in paths[j].items():
                cost = score + length ** 2
                if n + 1 not in best or cost < best[n + 1][0]:
                    best[n + 1] = (cost, j)
        paths.append(best)
    if not paths[-1]:
        # Even the last cue might be sub-second following a 30 s sustained phrase.
        return list(equal_intervals(start, end, (end - start + 29999) // 30000))
    count = (min(paths[-1], key=lambda n: (abs((end - start) / n - target), paths[-1][n][0]))
             if target else max(paths[-1]))
    result = []
    i = len(points) - 1
    while count:
        _, j = paths[i][count]
        result.append((points[j], points[i]))
        i, count = j, count - 1
    return result[::-1]


def suggest(cues, total, mode, breaks=(), sections=()):
    if total < 1000:
        raise ValueError("曲尺が1秒未満です")
    target = None if mode == "srt" else int(mode) * 1000
    # Number the original cues in time order, independent of their printed SRT indices.
    starts = [c.start for c in cues]
    ends = [c.end for c in cues]
    bounds = {0, total}
    if cues:
        if starts[0] >= 1000:
            bounds.add(starts[0])
        if total - ends[-1] >= 1000:
            bounds.add(ends[-1])
    for n in breaks:
        if not 1 <= n < len(cues) or starts[n] - ends[n - 1] < 1000:
            raise ValueError(f"字幕{n}の後に1秒以上の間奏を設定できません")
        bounds.update((ends[n - 1], starts[n]))
    for n in sections:
        if not 1 <= n <= len(cues):
            raise ValueError(f"字幕{n}がありません")
        bounds.add(starts[n - 1])
    bounds = sorted(bounds)
    cuts = []
    for start, end in zip(bounds, bounds[1:]):
        if end - start < 1000:
            raise ValueError(f"{start}〜{end}ms は1秒未満です。間奏・セクションの指定を確認してください")
        vocal = bisect_right(ends, start) < bisect_left(starts, end)
        if vocal:
            spans = vocal_cuts(start, end, starts, target)
        else:
            interval = target or 10000
            spans = equal_intervals(start, end, max(1, (end - start + interval // 2) // interval))
        for a, b in spans:
            first, last = bisect_right(ends, a), bisect_left(starts, b)
            cuts.append(dict(start_ms=a, end_ms=b, cues=list(range(first + 1, last + 1))))
    return cuts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lyrics", type=Path)
    parser.add_argument("duration", type=milliseconds)
    parser.add_argument("--mode", choices=["10", "8", "6", "srt"], default="10")
    parser.add_argument("--instrumental-after", type=int, nargs="+", default=[],
                        help="間奏に入る直前の字幕の通し番号（1始まり）")
    parser.add_argument("--section-start", type=int, nargs="+", default=[],
                        help="必ずカットを切り替える字幕の通し番号（1始まり）")
    args = parser.parse_args()
    try:
        cues = read_srt(args.lyrics, args.duration)
        cuts = suggest(cues, args.duration, args.mode, args.instrumental_after, args.section_start)
        print(json.dumps(dict(count=len(cuts), mean_seconds=round(args.duration / len(cuts) / 1000, 3),
                              cuts=cuts)))
    except (ValueError, OSError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
