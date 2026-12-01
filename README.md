# 中国人物固定角色 · AI 图生视频自动化流水线（v4）

本版本将“真实 AI 图生视频”设为硬性要求：每个分镜必须由视频模型根据图像输入生成动态视频。模型不可用、输出无效或预算不足时，任务失败并保留错误报告；**绝不使用 FFmpeg 静态图片缩放动画冒充 AI 视频**。

## 核心改造

- **固定中国主角**：`config/character_bible.yaml` 定义唯一角色 ID、外貌、服装、身份锁定词和负面提示词；文案、首帧、视频提示词和封面共用该设定。
- **真实图生视频**：使用 Hugging Face Inference 的 `image_to_video`，默认模型 `Lightricks/LTX-Video`，可通过 `VIDEO_MODEL` 更换。
- **动作连续性**：首个分镜使用固定角色首帧；后续分镜提取上一段 AI 视频末帧作为下一段图生视频输入，形成连续视觉链。
- **拒绝静态降级**：缺少 `HF_TOKEN`、模型失败、输出不是可解析视频，均直接失败；不会生成伪装的静态视频。
- **失败重试和成本控制**：重试次数、重试间隔、单次运行 API 尝试秒数上限、美元预算上限均可配置；失败重试也计入保守预算。费用单价需按实际模型和账户计费规则配置。

## 必需配置

至少配置：

- `SILICONFLOW_API_KEY` 或 `GEMINI_API_KEY`（脚本生成）
- `SILICONFLOW_API_KEY` 或 `CF_ACCOUNT_ID` + `CF_API_TOKEN`（图片生成）
- `HF_TOKEN`（真实 AI 图生视频，必需）

建议在 GitHub Actions Variables 设置：

| 变量 | 默认值 | 说明 |
|---|---:|---|
| `VIDEO_MODEL` | `Lightricks/LTX-Video` | 视频模型 |
| `VIDEO_MAX_ATTEMPTS` | `2` | 每个分镜最多调用次数（含首次） |
| `VIDEO_RETRY_DELAY_SECONDS` | `8` | 重试退避基数 |
| `VIDEO_MAX_SECONDS_PER_RUN` | `40` | 每次运行累计 API 尝试时长上限，失败重试也计入 |
| `VIDEO_MAX_BUDGET_USD` | `2.00` | 单次运行预算上限 |
| `VIDEO_MAX_DAILY_BUDGET_USD` | `3.00` | 跨运行每日预算上限（工作流缓存持久化账本） |
| `VIDEO_COST_PER_SECOND_USD` | 必填正数 | 按当前账户真实单价折算；未配置时禁止调用视频 API |

**成本说明**：视频 API 的计费单位和价格因模型、分辨率、时长、账户套餐而异。本项目不写死未经确认的价格。若要启用美元预算硬限制，必须把 `VIDEO_COST_PER_SECOND_USD` 设置为服务商当前价格折算值；未配置正数单价或有效预算时，流水线会在调用视频 API 前失败关闭。失败请求可能计费，因此每次尝试均先占用预算额度。每日账本写入 `video_budget_ledger.json`；GitHub Actions 缓存该文件以跨手动/定时运行累计当天支出。

## 生成流程

1. 生成脚本并验证 6 个分镜及必需提示词；不再自动填充“待补充”占位分镜。
2. 读取固定角色圣经，生成唯一主角首帧参考图。
3. 首帧送入视频模型；后续分镜使用上一段视频末帧继续图生视频。
4. 对模型输出执行 ffprobe 视频流校验；无有效视频直接终止。
5. 生成旁白、封面并合成 30 秒竖屏视频。

## 本地运行

```bash
cp .env.example .env
# 编辑 .env，填入真实凭据和视频模型计费单价
pip install -r requirements.txt
python tests/validate_static.py
python -m compileall -q src tests
python -m src.main
```

## 输出与状态

产物位于 `output/YYYYMMDD_NNN/`，包括 `final_video.mp4`、`cover_with_title.jpg`、`script.json`、`summary.json` 和中间素材。`summary.json` 的 `video_generation` 字段记录模型、累计 API 尝试时长、预算和费用估算（单价未配置时为 `null`）。

图片/视频内容安全 API 尚未接入，发布前仍需人工审核。真实 AI 图生视频成功不代表人物身份在所有帧中绝对一致，仍应抽查关键帧；本项目通过固定角色提示词和末帧接续降低漂移，不能保证模型级完美一致。

## 固定人物设定（B 方案）

全片采用固定中国老夫妻：丈夫 `CN-HUSBAND-001`（约 72 岁）与妻子 `CN-WIFE-001`（约 68 岁），角色外貌、发型和服装定义在 `config/character_bible.yaml`。分镜允许按剧情单人或双人出镜，但角色 ID 与各自外观不得变化；首帧与封面默认双人同框。
