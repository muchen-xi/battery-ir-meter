# 视频生成工程

两版 1080p 短片都由同一套管线生成：HTML 里写 `renderAt(t)` 纯确定性动画 →
Playwright 无头浏览器逐帧截图 → ffmpeg 编码，配乐用 numpy 合成。

| 成片 | 源页面 | 编码脚本 | 时长 |
|---|---|---|---|
| 电池内阻实验（物理讲解版） | `scene.html` | `make_video.py` | 70 s |
| 电池内阻程序演示（录视频用） | `scene_promo.html` | `make_promo.py`（帧由 `render.js --page scene_promo.html` 生成） | 72 s |

mp4 成品和封面图在 GitHub Release 里，不入库。

## 依赖

- Node.js + Playwright：`npm i playwright && npx playwright install chromium`
- Python：`numpy`、`ffmpeg`（在 PATH 里）

## 用法

```bash
# 物理讲解版：渲染 + 配乐 + 编码一条龙
python make_video.py

# 程序演示版：先逐帧渲染，再合成配乐并编码
node render.js --page scene_promo.html --outdir frames_promo --dur 72
python make_promo.py
```

可用参数（`render.js`）：`--page --outdir --fps --dur --start --stills`。
中途崩溃可以从 `--start N` 续跑；只想看几个时间点的画面用
`--stills 3,12,28 --stillsdir stills`。

若 Playwright 是从 npx 缓存里用的，设置环境变量指过去即可：

```bash
PLAYWRIGHT_MODULE=/path/to/node_modules/playwright \
CHROME_PATH=/path/to/chrome-headless-shell \
node render.js --page scene_promo.html
```

## 注意

- 逐帧 PNG 很占空间（一版约 1 GB），编码完记得清 `frames*/`、`stills*/`。
- 页面里所有数字都来自仓库 `data/` 的真实测量结果。
