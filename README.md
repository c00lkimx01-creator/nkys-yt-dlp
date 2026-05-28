# yt-dlp Video URL API (FastAPI + Render)

YouTube などの動画 ID から再生可能な URL(progressive と HLS / m3u8 両方)を返す API。
yt-dlp をバックエンドに使用し、ブラウザの Cookie を渡すことで YouTube のボット判定によるブロックを回避します。

## エンドポイント

- `GET /api/videos/{video_id}` — 動画 URL を取得
  - クエリ `?url=` で完全な URL を渡すことも可能(YouTube 以外も対応)
- `GET /healthz`

レスポンス例:
```json
{
  "id": "dQw4w9WgXcQ",
  "title": "...",
  "stream_url": "https://...mp4",
  "hls_url": "https://...m3u8",
  "best": { "progressive": {...}, "hls": {...}, "video_only": {...}, "audio_only": {...} },
  "formats": [ ... ]
}
```

## ローカル実行

```bash
pip install -r requirements.txt
# 開発時はブラウザの Cookie を直接使用
export COOKIES_FROM_BROWSER=chrome
uvicorn main:app --reload
```

`http://localhost:8000/api/videos/dQw4w9WgXcQ`

## Cookie の用意(ブロック回避)

Render は ephemeral でブラウザが無いため、**ローカルで Cookie を書き出して環境変数に貼る**方式を使います。

```bash
python export_cookies.py --browser chrome --out cookies.txt
```

生成された `cookies.txt` の中身全部を、Render ダッシュボードの環境変数 `YTDLP_COOKIES` に貼り付けてください。

> 重要: 普段使いではない **YouTube 専用のサブアカウント** で取得することを推奨します(BAN リスクのため)。

## Render へのデプロイ

1. このディレクトリを GitHub にプッシュ
2. Render で New + → Blueprint → リポジトリ選択(`render.yaml` を自動検出)
3. 環境変数 `YTDLP_COOKIES` に `cookies.txt` の中身を貼り付け
4. デプロイ完了後 `https://<your-app>.onrender.com/api/videos/<id>` で動作確認

## 参考

- yt-dlp: https://github.com/yt-dlp/yt-dlp
