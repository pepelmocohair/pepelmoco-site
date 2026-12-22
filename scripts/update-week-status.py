#!/usr/bin/env python3
"""index.html の「今週の空き状況」を予約システムの空き状況から書き換える。

GitHub Actions（.github/workflows/week-status.yml）が毎日18時ごろに1回実行する。
夕方に更新するので、翌日から7日分を出す（翌日の昼に見ても過去の日が並ばない）。
予約システム（https://yoyaku.pepelmoco-hair.com）の公開APIを読むだけで、予約データは変更しない。
判定（OWNER 12/22）：
  × … カット（60分・ご来店経験あり）が1件も入れない
  △ … 営業時間の半分以上が埋まっている（30分メニューの空き枠×30分 を空き時間とみなす）
  ◎ … それ以外 ／ 休 … 定休日・休業日
API が失敗したときは何も書き換えずに終了コード1で止める（古い表示が残る。更新時刻で分かる）。
"""
import datetime as dt
import json
import pathlib
import re
import sys
import urllib.request

API = "https://yoyaku.pepelmoco-hair.com/api/availability"
MENU = "PM0001"  # カット 60分（× の判定）
SLOT_MENU = "PM0005"  # 刈り上げメンテ 30分（空き時間の目安。予約の開始間隔も30分）
SLOT_MINUTES = 30
ANSWERS = "visit:returning"  # 初回カウンセリング(+30分)を含めない目安
DAYS = 7
START = "<!-- WEEK STATUS START: scripts/update-week-status.py が自動更新（手で編集しない） -->"
END = "<!-- WEEK STATUS END -->"
JST = dt.timezone(dt.timedelta(hours=9))
WEEKDAYS = "月火水木金土日"


def minutes(hhmm):
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def mark(day, slot_day, is_today=False):
    if day.get("closed"):
        return "休", "お休み"
    if not day.get("availableStartTimes"):
        return ("×", "本日の受付は終了") if is_today else ("×", "満席")
    open_, close = day.get("open"), day.get("close")
    total = minutes(close) - minutes(open_) if open_ and close else 0
    free = len((slot_day or {}).get("availableStartTimes") or []) * SLOT_MINUTES
    if total > 0 and free * 2 <= total:
        return "△", "混み合っています"
    return "◎", "空きあり"


def fetch(start, menu=MENU):
    url = f"{API}?menuIds={menu}&answers={ANSWERS}&days={DAYS}&startDate={start}"
    req = urllib.request.Request(url, headers={"User-Agent": "pepelmoco-site-week-status", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if not isinstance(data, dict) or data.get("ok") is False or not data:
        raise RuntimeError(f"unexpected response: {str(data)[:200]}")
    return data


def render(days, slots, now):
    # 7日を横1列（スマホ幅390pxでも1行）。style.css はブラウザにキャッシュされるので触らずインライン指定。
    cells = []
    for date in sorted(days)[:DAYS]:
        d = dt.date.fromisoformat(date)
        symbol, label = mark(days[date], slots.get(date), d == now.date())
        wd = WEEKDAYS[d.weekday()]
        cells.append(
            f'        <li aria-label="{d.month}月{d.day}日（{wd}）{label}" style="text-align: center;">'
            f'<span style="display: block; font-size: 12px;">{d.month}/{d.day}</span>'
            f'<span style="display: block; font-size: 12px;">{wd}</span>'
            f'<span style="display: block; font-size: 20px; line-height: 1.8;">{symbol}</span></li>'
        )
    stamp = f"{now.month}/{now.day} {now.hour}:{now.minute:02d}"
    return "\n".join([
        START,
        # PCでは INFORMATION 見出しの右列（grid-column: 2）、スマホ（display: block）では無視される。
        '    <article class="notice" style="grid-column: 2; margin-top: 32px;">',
        "      <h3>今週の空き状況</h3>",
        "      <div>",
        '      <ul style="list-style: none; padding: 0; margin: 0 0 12px; display: grid; grid-template-columns: repeat(7, 1fr); gap: 4px; max-width: 420px;">',
        *cells,
        "      </ul>",
        f'      <p style="font-size: 12px;"><span style="white-space: nowrap;">◎ 空きあり</span>　<span style="white-space: nowrap;">△ 混み合っています</span>　<span style="white-space: nowrap;">× 満席</span>　<span style="white-space: nowrap;">休 お休み</span><br>（目安・{stamp}更新）<br>'
        '正確な空き時間は<a href="reservation.html">ご予約のページ</a>からご確認ください。</p>',
        "      </div>",
        "    </article>",
        "    " + END,
    ])


def main():
    path = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "index.html")
    now = dt.datetime.now(JST)
    html = path.read_text(encoding="utf-8")
    pattern = re.compile(re.escape(START) + r".*?" + re.escape(END), re.S)
    if not pattern.search(html):
        print("WEEK STATUS markers not found", file=sys.stderr)
        return 1
    try:
        start = (now.date() + dt.timedelta(days=1)).isoformat()
        days = fetch(start)
        slots = fetch(start, SLOT_MENU)
    except Exception as e:  # noqa: BLE001
        print(f"availability fetch failed: {e}", file=sys.stderr)
        return 1
    new = pattern.sub(lambda _: render(days, slots, now), html, count=1)
    path.write_text(new, encoding="utf-8")
    print(render(days, slots, now))
    return 0


if __name__ == "__main__":
    sys.exit(main())
