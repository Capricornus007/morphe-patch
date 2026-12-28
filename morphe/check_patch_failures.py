#!/usr/bin/env python3
"""檢查 patch.log 裡的失敗是否全在已知不相容清單內。

用法：check_patch_failures.py <app> <version> <patch.log>
清單：morphe/incompatible_patches.json，鍵為 "<package>|<version>"，
      值為 {"patches": [...], "reason": "..."}。

全部失敗都在清單內 → 印出原因並回傳 0（可發布，成品缺該補丁）；
有任何未列出的失敗 → 回傳 1（必須讓 CI 紅）。
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

APP_PACKAGE = {
    "youtube": "com.google.android.youtube",
    "youtube-music": "com.google.android.apps.youtube.music",
    "twitter": "com.twitter.android",
    "battery-guru": "com.paget96.batteryguru",
}


def main():
    app, version, log_path = sys.argv[1:4]
    package = APP_PACKAGE.get(app, app)
    failed = sorted({
        m.group(1).strip()
        for line in open(log_path, errors="replace")
        if (m := re.match(r"^ERROR: Failed: (.+)$", line.strip()))
    })
    if not failed:
        print("patch.log 沒有失敗補丁")
        return 0
    try:
        with open(os.path.join(HERE, "incompatible_patches.json")) as f:
            known = json.load(f)
    except Exception:
        known = {}
    entry = known.get("%s|%s" % (package, version), {})
    allowed = set(entry.get("patches", []))
    unexpected = [p for p in failed if p not in allowed]
    if unexpected:
        print("未列在不相容清單的失敗補丁：%s" % ", ".join(unexpected))
        return 1
    print("已知不相容補丁（%s %s）：%s" % (package, version, ", ".join(failed)))
    print("原因：%s" % entry.get("reason", ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
