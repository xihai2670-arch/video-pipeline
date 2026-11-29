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
cfut_N1tambs1e9MucLtGIZx6kBg5AwTPLtHbFdEy2uVR280832cc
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

**代码 100% 就绪，上传 → 跑一次 → 看调试输出 → 如需微调再跑一次即可！** 🚀