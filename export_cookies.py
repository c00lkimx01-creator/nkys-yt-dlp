"""
ローカルのブラウザから YouTube のクッキーを Netscape 形式で書き出すヘルパー。
出力した cookies.txt の中身を Render の環境変数 YTDLP_COOKIES に貼り付けてください。

使い方:
    python export_cookies.py --browser chrome --out cookies.txt
    python export_cookies.py --browser firefox
    python export_cookies.py --browser edge

対応: chrome / chromium / brave / edge / firefox / opera / safari / vivaldi / whale
"""
import argparse
import sys
import yt_dlp


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--browser", required=True,
                   help="chrome / firefox / edge / brave / opera / safari ...")
    p.add_argument("--profile", default=None, help="ブラウザのプロファイル名(任意)")
    p.add_argument("--out", default="cookies.txt", help="出力ファイル")
    p.add_argument("--domain", default="youtube.com",
                   help="絞り込みドメイン (デフォルト youtube.com)")
    args = p.parse_args()

    browser_spec = (args.browser, args.profile) if args.profile else (args.browser,)

    ydl_opts = {
        "quiet": True,
        "cookiesfrombrowser": browser_spec,
        "cookiefile": args.out,
        "skip_download": True,
    }
    # extract_info は呼ばずに cookie jar だけ書き出す
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        jar = ydl.cookiejar
        # ドメインフィルタ
        filtered = [c for c in jar if args.domain in c.domain]
        with open(args.out, "w", encoding="utf-8") as f:
            f.write("# Netscape HTTP Cookie File\n")
            for c in filtered:
                f.write("\t".join([
                    c.domain,
                    "TRUE" if c.domain.startswith(".") else "FALSE",
                    c.path,
                    "TRUE" if c.secure else "FALSE",
                    str(int(c.expires)) if c.expires else "0",
                    c.name,
                    c.value or "",
                ]) + "\n")

    print(f"Wrote {len(filtered)} cookies -> {args.out}")
    print("Render の環境変数 YTDLP_COOKIES にこのファイルの中身をそのまま貼り付けてください。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
