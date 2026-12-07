# セキュリティポリシー

## サポート対象バージョン

| バージョン | サポート |
| --- | --- |
| 最新リリース | ✅ |
| それ以前 | ❌ |

## 脆弱性の報告

脆弱性を見つけた場合は、**公開 Issue には書かず**、GitHub の
[Private vulnerability reporting](https://docs.github.com/ja/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability)
（リポジトリの Security タブ → "Report a vulnerability"）から報告してください。

報告には次の情報を含めてください。

- 影響を受けるバージョン・OS
- 再現手順
- 想定される影響

受け取りから 7 日以内を目安に返信します。

## このソフトのセキュリティ方針

- 外部との通信は、初回の AI モデルのダウンロードのみです。利用者の音声ファイルを外部に送信しません。
- AI モデルは公式の配布元（HuggingFace Hub の `adefossez/HTDemucs-6s`）からのみ取得します。テレメトリは無効化しています。
- M4A などの変換に外部コマンド `ffmpeg` / `ffprobe` を使います。ファイルパスは引数として渡し、シェルは経由しません。
- 開いた音声ファイルとその分離結果は、利用者のローカルディスクにのみ保存します。
- 依存ライブラリは `uv.lock` でバージョンを固定し、定期的に更新します。
