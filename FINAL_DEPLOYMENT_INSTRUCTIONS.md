# 最终部署指南 - 视频流水线 (v3.0 - TTS 双引擎版)

## 当前状态 (2026-11-28 22:20 更新)
- ✅ 所有代码已在本地完成
- ✅ **TTS 双引擎方案**：Edge TTS (含 Neural 后缀尝试) + gTTS 兜底
- ✅ edge-tts 7.0.0 + gTTS 2.4.0
- ✅ 详细调试输出：显示所有中文音色名称
- ❌ Git push 失败（网络连接重置）

---

## 🚀 最后 3 步（5分钟完成部署）

### 1️⃣ 更新 GitHub Secret（1分钟）
访问：https://github.com/xihai2670-arch/video-pipeline/settings/secrets/actions

更新 **CF_API_TOKEN**：
```
[已删除的凭据：请撤销并重新生成]
```

---

### 2️⃣ 网页上传代码（2分钟）

**本地文件夹路径：**
```
C:\Users\Administrator\Documents\deepseek-harness\default-workspace\video-pipeline
```

**操作步骤：**
1. 打开浏览器：https://github.com/xihai2670-arch/video-pipeline
2. 点击 **Add file** → **Upload files**
3. 在文件资源管理器中：
   - 进入 `video-pipeline` 文件夹**内部**
   - `Ctrl + A` 全选所有内容
   - 拖拽到 GitHub 网页上传区域
4. 确认包含以下内容（覆盖现有文件）：
   ```
   .github/
   src/
   config/
   requirements.txt
   README.md
   .env.example
   DEPLOYMENT_CHECKLIST.md
   FINAL_DEPLOYMENT_INSTRUCTIONS.md
   TTS_DEBUG_GUIDE.md
   ```
5. 点击 **Commit changes**

> ⚠️ 不要上传 `.git` 文件夹、临时文件

---

### 3️⃣ 运行 Actions 验证（2分钟）

1. 进入 **Actions** 标签页
2. 点击 **Daily Video Pipeline**
3. 点击 **Run workflow** → **Run workflow**
4. 重点关注这两步输出：

**关键日志 1 - Debug edge-tts voices：**
```
Total voices: XXX
Chinese voices: XX
  zh-CN-XiaoxiaoNeural - Female - zh-CN
  zh-CN-XiaoyiNeural - Female - zh-CN
  ...
```

**关键日志 2 - 主流程：**
```
Debug secrets: SILICONFLOW_API_KEY length: 52
生成脚本: SiliconFlow Qwen2.5-72B → 合规通过
生成图片: SiliconFlow Kwai-Kolors/Kolors 成功 (url 下载)
生成视频: 本地 ffmpeg 合成 (5秒/段) 成功
TTS: 尝试 Edge TTS 音色: zh-CN-XiaoxiaoNeural → 合成成功
合成视频: final_video.mp4 (9:16, 30s)
生成封面: cover_with_title.jpg (3:4)
```

---

## 关键文件变更记录 (v3.0)

| 文件 | 关键变更 |
|------|----------|
| `src/generate_assets.py` | **TTS 双引擎**：Edge TTS (6个音色含Neural后缀) → 失败自动 gTTS 兜底 |
| `requirements.txt` | 新增 `gtts>=2.4.0`，edge-tts 7.0.0 |
| `.github/workflows/daily.yml` | 详细调试：显示所有中文音色 ShortName/Locale/Gender |
| `config/tts_voices.yaml` | 策略保持：Xiaoxiao/Xiaoyi/Xiaohan (兼容 Neural 后缀) |

---

## TTS 双引擎工作原理

```
Edge TTS 尝试顺序:
1. 首选音色 (如 zh-CN-Xiaoxiao)
2. fallback_voices 列表 (含 Neural 后缀变体)
   - zh-CN-Xiaoxiao / zh-CN-XiaoxiaoNeural
   - zh-CN-Xiaoyi / zh-CN-XiaoyiNeural
   - zh-CN-Xiaohan / zh-CN-XiaohanNeural
3. 全部失败 → 自动切换 gTTS (Google TTS, 无需 API Key)
   - lang='zh-cn', slow=False
```

---

## 如果仍需调整

查看 **Debug edge-tts voices** 完整输出，根据实际可用音色名称微调 `src/generate_assets.py` 的 `edge_fallback_voices` 列表。

---

**完成本手册中的部署前检查和一次端到端验收后，才可投入定时生产。**

## 源码审计后的部署前必做事项

1. 旧版部署/调试文档曾包含疑似 Cloudflare 凭据。请在 Cloudflare 控制台撤销旧 Token，重新创建最小权限 Token，并更新 GitHub Secret `CF_API_TOKEN`。不要复用已暴露的值。
2. 新版工作流修复了 YAML 缩进，并将 Artifact 上传路径统一为 `output/`；程序实际输出目录格式为 `output/YYYYMMDD_NNN/`，不再使用 GitHub `run_number` 拼接目录。
3. `HF_TOKEN` 为必需项；未配置或模型失败时流水线会失败关闭，绝不使用 FFmpeg 静态动画冒充 AI 视频。配置 `VIDEO_MAX_ATTEMPTS`、`VIDEO_MAX_SECONDS_PER_RUN`、`VIDEO_MAX_BUDGET_USD`；必须按实际账户价格设置正数 `VIDEO_COST_PER_SECOND_USD`，并配置 `VIDEO_MAX_BUDGET_USD` 与 `VIDEO_MAX_DAILY_BUDGET_USD`；未设置有效费用单价/预算时，视频 API 调用会被阻止。每日账本通过 Actions Cache 跨运行累计。
4. 当前视频/封面自动内容安全 API 尚未接入。生成报告会标记 `review_required`，发布前必须人工审核。
5. 当前 BGM 仍是 30 秒静音占位文件，不是实际背景音乐。上线前应替换为有明确授权的音乐，或在发布版本中明确采用无 BGM 音轨。
6. 30 秒旁白目标约 110-130 个汉字；每个分镜 TTS 音频超过 6 秒会被拦截，不会静默截断。请试听确认口播完整。

## 固定人物设定（B 方案）

全片采用固定中国老夫妻：丈夫 `CN-HUSBAND-001`（约 72 岁）与妻子 `CN-WIFE-001`（约 68 岁），角色外貌、发型和服装定义在 `config/character_bible.yaml`。分镜允许按剧情单人或双人出镜，但角色 ID 与各自外观不得变化；首帧与封面默认双人同框。
