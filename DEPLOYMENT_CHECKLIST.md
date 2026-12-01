> **v4 策略覆盖说明**：本文早期记录中关于“HF 失败后使用 FFmpeg 图片动画”的说明已废止。v4 必须使用真实 AI 图生视频；失败即终止。部署时还必须设置 `VIDEO_COST_PER_SECOND_USD`、`VIDEO_MAX_BUDGET_USD`、`VIDEO_MAX_DAILY_BUDGET_USD`，每日账本由 Actions Cache 跨运行保存。

# 部署清单 - 视频号中老年短视频自动化流水线

## 📋 当前状态总结

| 组件 | 状态 | 说明 |
|------|------|------|
| **代码** | ✅ 完成 | 所有容错机制已实现 |
| **Git 仓库** | ⚠️ 本地已提交 | 需推送到 GitHub（网络问题） |
| **GitHub Secrets** | ⚠️ 部分配置 | 需确认 CF_API_TOKEN 已更新 |
| **GitHub Actions** | ⚠️ 待触发 | 代码推送后需手动重跑 |

---

## ✅ 已完成的核心功能

### 1. 文案生成
- **SiliconFlow Qwen2.5-72B** - 国内直连，稳定生成结构化脚本
- 合规检查：敏感词、版权、平台规则三重拦截

### 2. 图片生成 - 多层回退
```
SiliconFlow (Kolors → SDXL → SDXL-Turbo → FLUX.1-dev)
    ↓ 全部 403/400/401/429
Cloudflare (FLUX-Schnell → SDXL, 400重试+正方形尺寸+简化参数)
```

### 3. 视频生成 - 真实图生视频（v4，失败关闭）
```
HF LTX-Video (免费配额)
    ↓ 失败/不可用 (StopIteration 等)
本地 ffmpeg 合成：单图 → 缩放动画 + 淡入淡出 → 5秒视频
```

### 4. 完整容错机制
- **响应格式兼容**：SiliconFlow b64_json / url 双支持
- **Cloudflare 400 处理**：强制正方形尺寸(64对齐) + 简化参数重试
- **视频生成**：HF `image_to_video` 真实图生视频；失败即终止，禁止静态动画降级
- **任意错误自动回退**：任何错误自动尝试下一个模型/服务

---

## 🚀 剩余部署步骤（3步，5分钟）

### 步骤 1：更新 GitHub Secret
访问：https://github.com/xihai2670-arch/video-pipeline/settings/secrets/actions

| Secret 名称 | 值 |
|-------------|-----|
| `CF_API_TOKEN` | `[已删除的凭据：请撤销并重新生成]` |

### 步骤 2：网页上传代码（必须）
1. 打开：https://github.com/xihai2670-arch/video-pipeline
2. **Add file** → **Upload files**
3. 选择本地 `video-pipeline` 文件夹**所有内容**拖入：
   - `.github/` (含 workflows/daily.yml)
   - `src/` (含 generate_assets.py 最终版)
   - `config/`
   - `requirements.txt`
   - `README.md`
   - `.env.example`
4. **Commit changes**

> ⚠️ 注意：`.git` 文件夹不要上传

### 步骤 3：触发 Actions
1. 进入 **Actions** 标签页
2. 点击 **Daily Video Pipeline**
3. 点击 **Run workflow** → **Run workflow**

---

## 🎯 预期成功日志

```
Debug secrets: SILICONFLOW_API_KEY length: 52
生成脚本: 使用 SiliconFlow (Qwen2.5-72B) → 脚本合规通过
生成素材: 尝试 SiliconFlow 模型: Kwai-Kolors/Kolors → 生成成功 (url 下载)
生成视频片段: 使用本地 ffmpeg 合成视频... (或 HF 成功)
合成视频: final_video.mp4 (9:16, 30s)
生成封面: cover_with_title.jpg (3:4)
```

---

## 🔧 故障排查速查表

| 症状 | 排查方向 |
|------|----------|
| `SILICONFLOW_API_KEY length: 0` | Secret 名字/值/位置错误 |
| `403 Model disabled` | SiliconFlow 多模型回退会自动处理 |
| `400 Bad Request` | Cloudflare 会自动重试简化参数 |
| `StopIteration` 视频失败 | 自动触发本地 ffmpeg 合成 |
| `所有视频模型均尝试失败` | 检查 HF_TOKEN 是否有效/有配额 |

---

## 📊 监控指标

每日运行产出 `output/YYYYMMDD_XXX/summary.json`：
```json
{
  "status": "success",
  "duration_seconds": 180,
  "steps": {
    "script": {"status": "success", "topic": "..."},
    "assets": {"status": "success", "images": 6, "videos": 6, "voice": "zh-CN-Xiaoxiao"},
    "compose": {"status": "success", "final_video": "...", "size_mb": 15.2},
    "final_compliance": {"passed": true}
  }
}
```

---

## 📅 定期维护

| 频率 | 动作 |
|------|------|
| 每周 | 检查 `used_topics.json`，补充 `config/topics.txt` |
| 每月 | 更新 `config/sensitive_words.txt` |
| 季度 | 评估 API 配额，决定是否付费/自建 GPU |

---

## 📞 最后确认

部署完成后，请在 Actions 页面观察第一次运行：
1. ✅ Debug secrets 显示 Key 长度 > 0
2. ✅ 生成脚本显示 "使用 SiliconFlow" 并合规通过
3. ✅ 生成素材显示 "Kwai-Kolors/Kolors 生成成功"
4. ✅ 视频片段显示 "使用本地 ffmpeg 合成" 或 HF 成功
5. ✅ 最终产出 `final_video.mp4` + `cover_with_title.jpg`

**完成上述步骤，你的每日自动化视频流水线就正式上线了！** 🎬

## 源码审计新增检查项

- [ ] 已撤销曾出现在文档中的旧 Cloudflare Token，并更新 `CF_API_TOKEN`。
- [ ] GitHub Actions YAML 通过解析，工作流可手动触发。
- [ ] Artifact 路径为 `output/`，能下载到 `YYYYMMDD_NNN` 目录。
- [ ] 文案服务至少配置 SiliconFlow 或 Gemini 其中一个。
- [ ] 图片服务至少配置 SiliconFlow 或 Cloudflare 其中一个。
- [ ] 必须配置 `HF_TOKEN`；真实 AI 图生视频不可用时任务失败，不会静态降级。
- [ ] 配置 `VIDEO_MAX_ATTEMPTS`、`VIDEO_MAX_SECONDS_PER_RUN`、`VIDEO_MAX_BUDGET_USD`。
- [ ] 按实际模型/账户价格设置 `VIDEO_COST_PER_SECOND_USD`，否则美元费用仅显示未知。
- [ ] 旁白总长约 110-130 个汉字，并试听确认没有截断。
- [ ] 最终 MP4 通过 ffprobe：1080×1920、30 fps、约 30 秒、包含音轨。
- [ ] 视频与封面已人工审核；自动审核 API 尚未接入。
- [ ] 已知当前 BGM 为静音占位，替换授权音乐或确认无 BGM 发布。

## 固定人物设定（B 方案）

全片采用固定中国老夫妻：丈夫 `CN-HUSBAND-001`（约 72 岁）与妻子 `CN-WIFE-001`（约 68 岁），角色外貌、发型和服装定义在 `config/character_bible.yaml`。分镜允许按剧情单人或双人出镜，但角色 ID 与各自外观不得变化；首帧与封面默认双人同框。
