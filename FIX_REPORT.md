> **历史记录（v3）**：本文提及的 HF_TOKEN 可选和 FFmpeg 视频兜底策略已在 v4 废止。v4 必须使用真实 AI 图生视频，失败即终止。

# Video Pipeline 修复记录

## 已完成的修改

1. **GitHub Actions**：重写 Edge TTS 调试步骤，避免多行 Python 嵌套引号造成 YAML 解析问题；Artifact 上传目录统一为 `output/`；缺少文件时给出 warning；Secrets 检查只显示 configured / not configured，不打印密钥值；安装 FFmpeg 和 Noto CJK 字体。
2. **旁白长度**：提示词由 450-550 字修正为约 110-130 个汉字；每场景目标约 18-22 字；合规检查允许 100-150 字，但高危和中等级问题都会阻止脚本通过并触发重试。
3. **音频时长保护**：合成前使用 ffprobe 检查每段旁白时长；超过 6 秒直接报错，不再被 `-t 5` 静默截断；5-6 秒范围内轻微加速，较短音频补齐至 5 秒。
4. **视频合成**：每段视频不足 5 秒时用最后一帧补齐；背景音乐循环输入，混音时以旁白音轨时长为准；最终视频通过 ffprobe 校验分辨率、帧率、时长、像素格式和音轨。
5. **TTS 回退**：Edge TTS 所有音色失败后记住服务不可用，后续分镜直接走 gTTS；报告实际使用的音色/服务。Edge TTS 与 gTTS 都需要网络连接。
6. **HF 回退**：`HF_TOKEN` 改为可选；未配置或模型失败时使用 FFmpeg 图片动画。
7. **合规状态**：图片/视频内容审核 API 尚未实现，不再伪装成自动通过；结果标记 `review_required`，必须人工审核后发布。脚本未通过自动检查时阻断素材生成。
8. **凭据清理**：从文档中移除曾经明文出现的 Cloudflare Token，并从交付包中排除 `.git` 历史。旧 Token 仍须在 Cloudflare 控制台撤销/轮换，删除文本或 Git 历史不等于凭据失效。
9. **项目卫生**：新增 `.gitignore` 和 `tests/validate_static.py`；交付包不包含运行日志、缓存字节码和临时合成文件。

## 已执行的验证

- `python tests/validate_static.py`：通过。
- `python -m compileall -q src tests`：通过。
- PyYAML 解析 GitHub Actions 与项目 YAML：通过。
- FFmpeg 合成冒烟测试：通过，产物为 1080×1920、30 FPS、yuv420p、30.000 秒，并包含音轨。
- 超长旁白保护测试：6.53 秒音频被明确拦截，未进入合成。

## 尚未完成 / 需要真实环境验证

- 未调用 SiliconFlow、Gemini、Cloudflare、Hugging Face、Edge TTS 或 gTTS 的真实在线 API；需在 GitHub Secrets 配置完成后执行一次真实 Actions 运行。
- 图片/视频内容安全 API 尚未接入，成品发布前必须人工审核。
- 当前 BGM 仍是静音占位文件，需要替换为拥有明确授权的音乐，或明确选择无 BGM。
- 旁白总字数是生成目标；最终仍须试听，若任一场景音频超过 6 秒，需缩短该场景文案后重新运行。
- 曾在旧文档中暴露的 Cloudflare Token 必须撤销并重新生成；本交付包不会、也不能替用户在 Cloudflare 上撤销凭据。

## 本地检查命令

```bash
python tests/validate_static.py
python -m compileall -q src tests
```


## 追加修复：2026-11-29 旁白超时回归

根据实际 GitHub Actions 日志，第 4 场景旁白时长为 6.65 秒，原合成器硬性限制 6 秒导致退出。现调整为：
- 5 秒以内正常播放/补静音；
- 5～7 秒范围按实际时长比例加速到 5 秒，最大 1.4x，并记录警告；
- 超过 7 秒仍然拒绝合成，要求缩短文案，避免过度加速；
- 修正图片/视频审核占位结果 `passed=None` 被误记为“审核不通过”的日志判断，改为明确标记“需人工审核”。
- 新增 `tests/test_scene_audio_timing.py`，覆盖 6.65 秒成功处理和超过 7 秒拒绝处理。

该修复不代表真实图片/视频审核已接入；`review_required` 仍需人工复核。


## 追加修复：2026-11-30 敏感词上下文误报

根据 GitHub Actions 日志，脚本生成阶段连续三次被敏感词规则误拦截：个人故事中的“抖音”、叙事序数“第一”和情绪表达“治愈了自己”被当作高危词。

本次修改：
- `src/compliance.py` 增加有限的上下文豁免：平台名称在非导流语境中允许；“第一场/第一次/第一眼”等序数表达允许；“治愈了自己/很治愈/治愈系”等情绪表达允许。
- 医疗疗效承诺（如“治愈糖尿病”）、绝对化宣传（如“行业第一”）以及平台导流（如“私信领取”）仍然拦截。
- `src/generate_script.py` 现在同时输出高危和中危问题详情，便于下一次 Actions 日志定位具体规则。
- 新增 `tests/test_compliance_context.py`，覆盖误报豁免与真实风险仍被拦截的回归测试。

验证：`python -m unittest discover -s tests -v` 共 8 项通过（含上一版的 2 项音频时长测试）。

注意：敏感词过滤属于规则型预筛查，不等同于平台官方审核；生成内容仍应人工复核。
