# ATS — 採用管理システム

Flask + SQLite で構築したシンプルな採用管理システム（Applicant Tracking System）です。

## 機能

- **求人管理**: 作成・編集・削除・公開ステータスの切り替え
- **応募者管理**: 求人に紐づく応募者の登録・編集・検索
- **選考パイプライン**: 応募受付 → 書類選考 → 一次/二次/最終面接 → 内定 → 入社／不採用／辞退
- **メモ機能**: 応募者ごとの選考メモ投稿・削除
- **ダッシュボード**: 求人数・応募者数・ステージ別件数・最近の更新
- **検索・フィルタ**: 氏名・メール・職歴・ステージでの絞り込み

## セットアップ

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

ブラウザで <http://localhost:5000> を開きます。初回起動時に `ats.db` が自動生成されます。

## 構成

```
app.py              Flask アプリ本体（ルーティング・DB 操作）
requirements.txt    依存ライブラリ
templates/          Jinja2 テンプレート
static/style.css    スタイルシート
ats.db              SQLite データベース（実行時に生成）
```

## 環境変数

- `ATS_SECRET`: Flask のセッション用シークレット（本番では必ず設定してください）
- `PORT`: リッスンするポート（デフォルト 5000）
