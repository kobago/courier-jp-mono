# courier-jp-mono

[Courier Prime](https://github.com/quoteunquoteapps/CourierPrime) に日本語グリフを合成した、ターミナル向けフォント。

Courier Prime の英字は背が低いため、日本語フォントをそのままフォールバックで並べると日本語が上にずれて見える。
このビルドでは日本語グリフを縮小して下にずらし、字形の中心を英字の中心 + 0.05em に合わせる
(既存の日本語フォントが、自分の英字に対して日本語を置いている位置とほぼ同じ)。

| ファミリー | 日本語の元フォント | 漢字数 |
|---|---|---|
| Courier JP Mono BIZ | BIZ UDGothic | 約 9,600 |
| Courier JP Mono MPlus | M PLUS 1 Code (半角カナなし) | 約 5,300 |

スタイルは Regular / Bold / Italic / Bold Italic。Italic の日本語は正体(傾けない)。

## ビルド

```sh
uv run build.py                 # dist/ に出力 (元フォントは sources/ に自動でダウンロード)
uv run build.py --install       # ~/.local/share/fonts/courier-jp-mono に入れて fc-cache
uv run build.py --variant BIZ --scale 0.88 --offset 0.04
```

- `--scale`: 日本語の縮小率 (既定 0.9)
- `--offset`: 日本語の中心を英字の中心より何 em 上に置くか (既定 0.05)。小さくすると日本語が下がる

取り込むのは East Asian Width が W/F (全角) と H (半角カナ) の文字だけ。
ターミナルが 1 マスとして扱う曖昧幅 (A) の文字は取り込まない。

## ライセンス

- フォント (`dist/*.ttf`): [SIL Open Font License 1.1](OFL.txt)。元にした 3 フォントがすべて OFL 1.1 のため、合成したフォントも OFL 1.1 になる。
- ビルドスクリプトなどフォント以外のファイル: [MIT License](LICENSE)

元フォントの予約フォント名 (Reserved Font Name):

| 元フォント | 予約フォント名 |
|---|---|
| Courier Prime (2015 年版) | なし |
| BIZ UDGothic | なし |
| M PLUS 1 Code | なし |

## Konsole の等幅フォント一覧に出す

全角グリフが半角2つ分の幅なので、fontconfig はこのフォントを `dual`(spacing=90)と判定し、
Konsole のフォント選択画面の等幅フォント一覧に出てこない(「すべてのフォントを表示」では選べる)。
同梱の fontconfig 設定で `mono` として扱わせると一覧に出る。

```sh
mkdir -p ~/.config/fontconfig/conf.d
cp 50-courier-jp-mono.conf ~/.config/fontconfig/conf.d/
fc-cache -f
```
