"""素材生成模块 - 图片、视频、音频并发生成 (最终版：全容错+视频生成兜底)"""
import os
import json
import logging
import asyncio
import base64
import subprocess
import time
import yaml
from pathlib import Path
from typing import Dict, List, Any, Optional
from dataclasses import dataclass
from utils import ROOT_DIR, CONFIG_DIR
from compliance import check_image_compliance, check_video_compliance

logger = logging.getLogger(__name__)

try:
    import requests
    from huggingface_hub import InferenceClient
    import edge_tts
    from openai import OpenAI
except ImportError as e:
    logger.warning(f"依赖缺失: {e}")

@dataclass
class AssetPaths:
    run_dir: Path
    script: Dict[str, Any]

    @property
    def images_dir(self) -> Path:
        p = self.run_dir / "images"
        p.mkdir(exist_ok=True)
        return p

    @property
    def videos_dir(self) -> Path:
        p = self.run_dir / "videos"
        p.mkdir(exist_ok=True)
        return p

    @property
    def audio_dir(self) -> Path:
        p = self.run_dir / "audio"
        p.mkdir(exist_ok=True)
        return p

    def image_path(self, scene_idx: int) -> Path:
        return self.images_dir / f"scene_{scene_idx:02d}.png"

    def video_path(self, scene_idx: int) -> Path:
        return self.videos_dir / f"scene_{scene_idx:02d}.mp4"

    def audio_path(self, scene_idx: int) -> Path:
        return self.audio_dir / f"scene_{scene_idx:02d}.mp3"

    def cover_path(self) -> Path:
        return self.run_dir / "cover.jpg"

    def final_video_path(self) -> Path:
        return self.run_dir / "final_video.mp4"

    def bgm_path(self) -> Path:
        return self.run_dir / "bgm.mp3"


class SiliconFlowImageGenerator:
    """SiliconFlow 文生图 - 多模型回退 + 响应格式兼容 + 403自动跳过"""

    def __init__(self, api_key: str):
        self.client = OpenAI(
            api_key=api_key,
            base_url="https://api.siliconflow.cn/v1",
            timeout=60.0,
            max_retries=0
        )
        # 按可用性排序：Kolors(中文友好) > SDXL > SDXL-Turbo > FLUX.1-dev
        self.models = [
            "Kwai-Kolors/Kolors",
            "stabilityai/stable-diffusion-xl-base-1.0",
            "stabilityai/sdxl-turbo",
            "black-forest-labs/FLUX.1-dev",
        ]

    def generate(self, prompt: str, width: int = 1024, height: int = 1820) -> bytes:
        last_error = None
        
        for model in self.models:
            try:
                logger.info(f"尝试 SiliconFlow 模型: {model}")
                response = self.client.images.generate(
                    model=model,
                    prompt=prompt,
                    size=f"{width}x{height}",
                    response_format="b64_json",
                    n=1
                )
                
                image_b64 = None
                image_url = None
                
                if response.data and len(response.data) > 0:
                    data = response.data[0]
                    
                    if hasattr(data, 'b64_json') and data.b64_json:
                        image_b64 = data.b64_json
                    elif hasattr(data, 'url') and data.url:
                        image_url = data.url
                
                if image_b64:
                    logger.info(f"SiliconFlow 模型 {model} 生成成功 (b64_json)")
                    return base64.b64decode(image_b64)
                elif image_url:
                    logger.info(f"SiliconFlow 模型 {model} 生成成功 (url 下载)")
                    import requests
                    resp = requests.get(image_url, timeout=30)
                    resp.raise_for_status()
                    return resp.content
                else:
                    logger.warning(f"SiliconFlow 模型 {model} 响应无图片数据: {response}")
                    continue
                    
            except Exception as e:
                error_str = str(e)
                logger.warning(f"SiliconFlow 模型 {model} 失败: {e}")
                if "403" in error_str or "Model disabled" in error_str or "disabled" in error_str.lower() \
                   or "400" in error_str or "401" in error_str or "429" in error_str:
                    continue
                continue
                
        raise RuntimeError(f"所有 SiliconFlow 模型均失败，最后错误: {last_error}")


class CloudflareImageGenerator:
    """Cloudflare Workers AI 文生图 - 多模型 + 参数自适应 + 400重试"""

    def __init__(self, account_id: str, api_token: str):
        self.account_id = account_id
        self.api_token = api_token
        self.base_url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run"
        self.headers = {
            "Authorization": f"Bearer {api_token}",
            "Content-Type": "application/json"
        }
        self.models = [
            "@cf/black-forest-labs/flux-1-schnell",
            "@cf/stabilityai/stable-diffusion-xl-base-1.0",
        ]

    def generate(self, prompt: str, width: int = 1024, height: int = 1820) -> bytes:
        last_error = None
        
        for model in self.models:
            try:
                logger.info(f"尝试 Cloudflare 模型: {model}")
                url = f"{self.base_url}/{model}"
                
                cf_size = min(max(width, height), 1024)
                cf_size = max(cf_size, 512)
                cf_size = (cf_size // 64) * 64
                
                payload = {
                    "prompt": prompt,
                    "width": cf_size,
                    "height": cf_size,
                    "num_inference_steps": 4,
                    "guidance_scale": 3.5
                }
                
                response = requests.post(url, headers=self.headers, json=payload, timeout=60)
                
                if response.status_code == 400:
                    logger.warning(f"Cloudflare 400: {response.text[:200]}")
                    simple_payload = {"prompt": prompt}
                    response = requests.post(url, headers=self.headers, json=simple_payload, timeout=60)
                
                response.raise_for_status()
                result = response.json()
                
                if not result.get("success"):
                    raise RuntimeError(f"Cloudflare AI 返回错误: {result}")
                
                image_b64 = result.get("result", {}).get("image")
                if not image_b64:
                    raise RuntimeError(f"Cloudflare 无图片数据: {result}")
                
                logger.info(f"Cloudflare 模型 {model} 生成成功")
                return base64.b64decode(image_b64)
                
            except Exception as e:
                logger.warning(f"Cloudflare 模型 {model} 失败: {e}")
                continue
                
        raise RuntimeError("所有 Cloudflare 模型均失败")


class ImageGenerator:
    """图片生成器：SiliconFlow 优先，Cloudflare 备选"""

    def __init__(self, siliconflow_key: str = None, cf_account_id: str = None, cf_api_token: str = None):
        self.generators = []
        
        if siliconflow_key:
            self.generators.append(("SiliconFlow", SiliconFlowImageGenerator(siliconflow_key)))
        
        if cf_account_id and cf_api_token:
            self.generators.append(("Cloudflare", CloudflareImageGenerator(cf_account_id, cf_api_token)))
        
        if not self.generators:
            raise RuntimeError("至少需要配置 SiliconFlow 或 Cloudflare 其中一个")

    def generate(self, prompt: str, width: int = 1024, height: int = 1820) -> bytes:
        last_error = None
        for name, gen in self.generators:
            try:
                logger.info(f"尝试 {name} 生成图片...")
                return gen.generate(prompt, width, height)
            except Exception as e:
                last_error = e
                logger.warning(f"{name} 生成失败: {e}")
                continue
        raise last_error or RuntimeError("所有图片生成器均失败")


class VideoGenerator:
    """严格图生视频：只接受真实视频模型输出，禁止静态图片/FFmpeg 动画降级。"""
    def __init__(self, hf_token: str = None):
        self.client = InferenceClient(token=hf_token, timeout=300) if hf_token else None
        self.model = os.getenv("VIDEO_MODEL", "Lightricks/LTX-Video")
        self.max_attempts = max(1, int(os.getenv("VIDEO_MAX_ATTEMPTS", "2")))
        self.retry_delay = max(0, float(os.getenv("VIDEO_RETRY_DELAY_SECONDS", "8")))
        self.max_video_seconds = max(5, int(os.getenv("VIDEO_MAX_SECONDS_PER_RUN", "40")))
        self.cost_per_second = max(0.0, float(os.getenv("VIDEO_COST_PER_SECOND_USD", "0")))
        self.max_budget = max(0.0, float(os.getenv("VIDEO_MAX_BUDGET_USD", "2.00")))
        self.max_daily_budget = max(0.0, float(os.getenv("VIDEO_MAX_DAILY_BUDGET_USD", "3.00")))
        self.budget_ledger_path = ROOT_DIR / "video_budget_ledger.json"
        self.generated_seconds = 0
        self.estimated_cost = 0.0
        if not self.client:
            raise RuntimeError("缺少 HF_TOKEN：真实 AI 图生视频为必需项，已阻止静态降级。")
        if self.cost_per_second <= 0:
            raise RuntimeError("必须设置 VIDEO_COST_PER_SECOND_USD 为当前模型/账户的有效单价；未配置费用上限前禁止自动调用视频 API。")
        if self.max_budget <= 0:
            raise RuntimeError("VIDEO_MAX_BUDGET_USD 必须大于 0；未设置单次运行费用上限前禁止调用视频 API。")
        if self.max_daily_budget <= 0:
            raise RuntimeError("VIDEO_MAX_DAILY_BUDGET_USD 必须大于 0；未设置每日费用上限前禁止调用视频 API。")

    def _read_daily_ledger(self):
        from datetime import date
        today = date.today().isoformat()
        try:
            ledger = json.loads(self.budget_ledger_path.read_text(encoding="utf-8"))
            if ledger.get("date") != today:
                return {"date": today, "spent_usd": 0.0, "attempts": 0}
            return ledger
        except (OSError, ValueError, TypeError):
            return {"date": today, "spent_usd": 0.0, "attempts": 0}

    def _reserve_budget(self, seconds: int):
        # 每次 API 尝试（包括可能计费的失败重试）都先占用单次和每日预算。
        next_seconds = self.generated_seconds + seconds
        next_cost = next_seconds * self.cost_per_second
        if next_seconds > self.max_video_seconds:
            raise RuntimeError(f"视频 API 调用时长预算超限：{next_seconds}s > {self.max_video_seconds}s")
        if next_cost > self.max_budget:
            raise RuntimeError(f"预计视频费用 ${next_cost:.4f} 超过单次运行预算 ${self.max_budget:.2f}")
        ledger = self._read_daily_ledger()
        next_daily_spend = float(ledger.get("spent_usd", 0.0)) + seconds * self.cost_per_second
        if next_daily_spend > self.max_daily_budget:
            raise RuntimeError(
                f"预计今日视频费用 ${next_daily_spend:.4f} 超过每日预算 ${self.max_daily_budget:.2f}"
            )
        ledger["spent_usd"] = round(next_daily_spend, 6)
        ledger["attempts"] = int(ledger.get("attempts", 0)) + 1
        self.budget_ledger_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self.budget_ledger_path.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp_path.replace(self.budget_ledger_path)
        self.generated_seconds = next_seconds
        self.estimated_cost = next_cost
        self.daily_spend_usd = next_daily_spend

    def generate_i2v(self, image_bytes: bytes, prompt: str, duration_seconds: int = 5) -> bytes:
        if not self.client:
            raise RuntimeError("真实图生视频客户端未初始化")
        last_error = None
        for attempt in range(1, self.max_attempts + 1):
            try:
                self._reserve_budget(duration_seconds)
                logger.info("真实 AI 图生视频：%s，%ss，尝试 %s/%s", self.model, duration_seconds, attempt, self.max_attempts)
                result = self.client.image_to_video(image=image_bytes, prompt=prompt, model=self.model,
                    num_frames=25, fps=5, width=512, height=512, num_inference_steps=25, guidance_scale=6.0)
                if not isinstance(result, (bytes, bytearray)) or len(result) < 1024:
                    raise RuntimeError("视频模型未返回有效视频字节")
                return bytes(result)
            except Exception as exc:
                last_error = exc
                logger.warning("图生视频失败 (%s/%s): %s", attempt, self.max_attempts, exc)
                if attempt < self.max_attempts:
                    time.sleep(self.retry_delay * attempt)
        raise RuntimeError(f"真实 AI 图生视频失败；禁止静态降级。最后错误：{last_error}")


class TTSGenerator:
    """TTS 语音合成 - Edge TTS 在线服务优先，gTTS 在线服务兜底"""

    def __init__(self):
        self.voices_config = self._load_voices()
        # Edge TTS 备选音色（根据调试输出动态调整 - 仅 Neural 后缀可用）
        self.edge_fallback_voices = [
            "zh-CN-XiaoxiaoNeural",
            "zh-CN-XiaoyiNeural",
            "zh-CN-YunxiNeural",
            "zh-CN-YunjianNeural",
            "zh-CN-YunxiaNeural",
            "zh-CN-YunyangNeural",
            "zh-CN-liaoning-XiaobeiNeural",
            "zh-CN-shaanxi-XiaoniNeural",
        ]
        self.edge_tts_available = True
        self.edge_disabled = False
        self.working_voice = None

    def _load_voices(self) -> Dict:
        import yaml
        with open(CONFIG_DIR / "tts_voices.yaml", 'r', encoding='utf-8') as f:
            return yaml.safe_load(f)

    def pick_voice(self, topic_category: str = "default") -> Dict:
        strategy = self.voices_config.get("default_strategy", {})
        preferred_name = strategy.get(topic_category, strategy.get("default", "zh-CN-Xiaoxiao"))
        
        # 先尝试首选音色
        for category in ["warm_male", "warm_female", "dialect"]:
            for v in self.voices_config["voices"][category]:
                if v["name"] == preferred_name:
                    logger.info(f"使用首选音色: {preferred_name}")
                    return v
        
        # 首选不可用，尝试备选
        logger.warning(f"首选音色 {preferred_name} 不可用，尝试备选...")
        for fallback_name in self.edge_fallback_voices:
            for category in ["warm_male", "warm_female", "dialect"]:
                for v in self.voices_config["voices"][category]:
                    if v["name"] == fallback_name:
                        logger.info(f"使用备选音色: {fallback_name}")
                        return v
        
        # 兜底：返回第一个可用的
        return self.voices_config["voices"]["warm_female"][0]

    async def _synthesize_with_fallback(self, text: str, voice_config: Dict, output_path: Path) -> None:
        """尝试多个音色合成，直到成功"""
        # 确保音色列表非空
        primary_name = self.working_voice or voice_config.get("name", "zh-CN-Xiaoxiao")
        voice_names = [] if self.edge_disabled else (
            [primary_name] + [v for v in self.edge_fallback_voices if v != primary_name]
        )
        
        # Edge TTS 一旦确认不可用，后续分镜直接走 gTTS，不重复尝试失效音色。
        last_error = RuntimeError("Edge TTS 已禁用或未找到可用音色")
        
        # 1. 先尝试 Edge TTS
        for voice_name in voice_names:
            try:
                logger.info(f"尝试 Edge TTS 音色: {voice_name}")
                output_path.parent.mkdir(parents=True, exist_ok=True)
                output_path.unlink(missing_ok=True)
                communicate = edge_tts.Communicate(
                    text=text,
                    voice=voice_name,
                    rate=voice_config.get("rate", "+0%"),
                    volume=voice_config.get("volume", "+0%"),
                    pitch=voice_config.get("pitch", "+0Hz")
                )
                await communicate.save(str(output_path))
                if not output_path.exists() or output_path.stat().st_size < 128:
                    raise RuntimeError("Edge TTS 输出文件缺失或过小")
                self.working_voice = voice_name
                logger.info(f"Edge TTS 音色 {voice_name} 合成成功")
                return
            except Exception as e:
                last_error = e
                logger.warning(f"Edge TTS 音色 {voice_name} 失败: {e}")
                continue
        
        # 2. Edge TTS 全部失败后记住服务状态，后续分镜直接使用 gTTS。
        if voice_names:
            self.edge_disabled = True
        logger.warning("Edge TTS 不可用，尝试 gTTS 兜底...")
        try:
            from gtts import gTTS
            # gTTS 不支持 rate/volume/pitch，使用默认值
            output_path.unlink(missing_ok=True)
            tts = gTTS(text=text, lang='zh-cn', slow=False)
            tts.save(str(output_path))
            if not output_path.exists() or output_path.stat().st_size < 128:
                raise RuntimeError("gTTS 输出文件缺失或过小")
            self.working_voice = "gTTS"
            logger.info("gTTS 合成成功（兜底）")
            return
        except Exception as e:
            last_error = e
            logger.error(f"gTTS 兜底也失败: {e}")
        
        raise RuntimeError(f"所有 TTS 方案均失败: {last_error}")

    def synthesize_sync(self, text: str, voice_config: Dict, output_path: Path) -> None:
        asyncio.run(self._synthesize_with_fallback(text, voice_config, output_path))


class AssetGenerator:
    """素材生成总调度"""

    def __init__(self, cf_account_id: str, cf_api_token: str, hf_token: str, siliconflow_key: str = None):
        self.image_gen = ImageGenerator(
            siliconflow_key=siliconflow_key,
            cf_account_id=cf_account_id,
            cf_api_token=cf_api_token
        )
        self.video_gen = VideoGenerator(hf_token)
        self.tts_gen = TTSGenerator()
        with open(CONFIG_DIR / "character_bible.yaml", "r", encoding="utf-8") as f:
            self.character_bible = yaml.safe_load(f)["main_characters"]

    def generate_all(self, script: Dict[str, Any], run_dir: Path) -> Dict[str, Any]:
        assets = AssetPaths(run_dir, script)
        scenes = script["scenes"]

        # 1. 只生成首帧角色参考图；后续分镜以上一段 AI 视频末帧接续，减少重复图片费用
        logger.info("生成固定主角首帧参考图...")
        first_scene = scenes[0]
        first_img_path = assets.image_path(1)
        if not first_img_path.exists():
            character = self.character_bible
            husband, wife = character["husband"], character["wife"]
            locked_prompt = first_scene["image_prompt"] + (
                f". Establish the same elderly Chinese married couple {character['couple_id']} together in frame. "
                f"HUSBAND {husband['id']}: {husband['description']}. {husband['identity_lock']}. "
                f"WIFE {wife['id']}: {wife['description']}. {wife['identity_lock']}. "
                f"Couple lock: {character['identity_lock']}. Style: {character['visual_style']}. "
                f"Negative: {character['negative_prompt']}."
            )
            first_img_path.write_bytes(self.image_gen.generate(locked_prompt))
            check_result = check_image_compliance(first_img_path)
            if check_result.get("passed") is False:
                raise RuntimeError(f"首帧角色参考图合规检查失败：{check_result.get('issues', [])}")
        image_paths = [str(first_img_path)]

        # 2. 真实 AI 图生视频；失败即终止，禁止静态动画冒充
        logger.info("生成真实 AI 图生视频片段（失败即终止，不做静态降级）...")
        video_paths = []
        continuity_frame = None
        for i, scene in enumerate(scenes):
            vid_path = assets.video_path(i + 1)
            if vid_path.exists() and self._is_valid_video(vid_path):
                logger.info("复用已验证视频片段：%s", vid_path)
                continuity_frame = self._extract_last_frame(vid_path)
            else:
                source_bytes = continuity_frame or Path(image_paths[0]).read_bytes()
                character = self.character_bible
                husband, wife = character["husband"], character["wife"]
                locked_prompt = scene["video_prompt"] + (
                    f". Fixed married Chinese couple {character['couple_id']}. "
                    f"HUSBAND {husband['id']}: {husband['description']}; lock: {husband['identity_lock']}. "
                    f"WIFE {wife['id']}: {wife['description']}; lock: {wife['identity_lock']}. "
                    f"Couple lock: {character['identity_lock']}. "
                    "Preserve each person's distinct facial identity, age, hairstyle, clothing and body proportions. "
                    "Continue motion naturally from the supplied preceding frame; no face morphing, identity swap, "
                    "cloning, wardrobe changes or extra elderly lead characters."
                )
                video_bytes = self.video_gen.generate_i2v(source_bytes, locked_prompt, duration_seconds=5)
                vid_path.write_bytes(video_bytes)
                if not self._is_valid_video(vid_path):
                    vid_path.unlink(missing_ok=True)
                    raise RuntimeError(f"场景 {i+1} 模型输出不是有效视频，拒绝静态降级")
                continuity_frame = self._extract_last_frame(vid_path)
                check_result = check_video_compliance(vid_path)
                if check_result.get("passed") is False:
                    raise RuntimeError(f"场景 {i+1} 视频合规检查失败：{check_result.get('issues', [])}")
                elif check_result.get("passed") is None:
                    logger.warning("场景 %s 视频尚未接入自动审核，需人工审核", i + 1)
            video_paths.append(str(vid_path))

        # 3. 生成旁白音频
        logger.info("生成旁白音频...")
        voice = self.tts_gen.pick_voice(self._infer_category(script))
        audio_paths = []
        for i, scene in enumerate(scenes):
            aud_path = assets.audio_path(i + 1)
            if not aud_path.exists():
                self.tts_gen.synthesize_sync(scene["narration"], voice, aud_path)
            audio_paths.append(str(aud_path))

        # 4. 生成封面图
        logger.info("生成封面图...")
        cover_path = assets.cover_path()
        if not cover_path.exists():
            cover_prompt = self._build_cover_prompt(script)
            cover_bytes = self.image_gen.generate(cover_prompt, width=1080, height=1440)
            cover_path.write_bytes(cover_bytes)

        # 5. 准备 BGM
        bgm_path = assets.bgm_path()
        if not bgm_path.exists():
            self._prepare_bgm(script["bgm_mood"], bgm_path)

        return {
            "images": image_paths,
            "videos": video_paths,
            "audios": audio_paths,
            "cover": str(cover_path),
            "bgm": str(bgm_path),
            "voice_used": self.tts_gen.working_voice or ("gTTS" if self.tts_gen.edge_disabled else voice["name"]),
            "video_generation": {"provider": "Hugging Face Inference", "model": self.video_gen.model,
                "api_attempt_seconds_including_retries": self.video_gen.generated_seconds,
                "estimated_cost_usd": round(self.video_gen.estimated_cost, 4),
                "cost_rate_configured": True,
                "max_attempt_seconds": self.video_gen.max_video_seconds,
                "run_budget_usd": self.video_gen.max_budget,
                "daily_budget_usd": self.video_gen.max_daily_budget,
                "daily_spend_usd": round(getattr(self.video_gen, "daily_spend_usd", 0.0), 4)},
            "final_video": str(assets.final_video_path())
        }

    def _is_valid_video(self, path: Path) -> bool:
        if not path.exists() or path.stat().st_size < 1024:
            return False
        try:
            result = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(path)],
                capture_output=True, text=True, timeout=30)
            return result.returncode == 0 and "video" in result.stdout
        except Exception:
            return False

    def _extract_last_frame(self, video_path: Path) -> bytes:
        frame_path = video_path.with_suffix(".continuity.jpg")
        try:
            subprocess.run(["ffmpeg", "-y", "-sseof", "-0.2", "-i", str(video_path),
                "-frames:v", "1", "-q:v", "2", str(frame_path)], check=True,
                capture_output=True, timeout=30)
            if not frame_path.exists() or frame_path.stat().st_size < 512:
                raise RuntimeError("无法提取上一分镜末帧")
            return frame_path.read_bytes()
        finally:
            frame_path.unlink(missing_ok=True)

    def _infer_category(self, script: Dict[str, Any]) -> str:
        text = script.get("title", "") + " " + " ".join(script.get("tags", []))
        if any(kw in text for kw in ["亲", "爱", "情", "孙", "子", "女", "夫", "妻", "伴"]):
            return "亲情温情"
        if any(kw in text for kw in ["智慧", "学", "技", "艺", "医", "工", "教", "书"]):
            return "生活智慧"
        return "时代记忆"

    def _build_cover_prompt(self, script: Dict[str, Any]) -> str:
        character = self.character_bible
        husband, wife = character["husband"], character["wife"]
        return (f"{script['cover_title']}, {script['cover_subtitle']}, {script['title']}, "
            f"the same fixed elderly Chinese married couple {character['couple_id']} together: "
            f"husband {husband['description']}; wife {wife['description']}. "
            f"Preserve both distinct identities: {character['identity_lock']}. "
            f"Style: {character['visual_style']}. Warm nostalgic cinematic lighting, "
            "3:4 aspect ratio, space for text overlay")

    def _prepare_bgm(self, mood: str, output_path: Path) -> None:
        subprocess.run([
            "ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
            "-t", "30", "-c:a", "libmp3lame", "-b:a", "128k", str(output_path)
        ], check=False, capture_output=True)
        logger.info("BGM 占位文件已生成（静音），建议替换为版权清晰的音乐")


@dataclass
class AssetPaths:
    run_dir: Path
    script: Dict[str, Any]

    @property
    def images_dir(self) -> Path:
        p = self.run_dir / "images"
        p.mkdir(exist_ok=True)
        return p

    @property
    def videos_dir(self) -> Path:
        p = self.run_dir / "videos"
        p.mkdir(exist_ok=True)
        return p

    @property
    def audio_dir(self) -> Path:
        p = self.run_dir / "audio"
        p.mkdir(exist_ok=True)
        return p

    def image_path(self, scene_idx: int) -> Path:
        return self.images_dir / f"scene_{scene_idx:02d}.png"

    def video_path(self, scene_idx: int) -> Path:
        return self.videos_dir / f"scene_{scene_idx:02d}.mp4"

    def audio_path(self, scene_idx: int) -> Path:
        return self.audio_dir / f"scene_{scene_idx:02d}.mp3"

    def cover_path(self) -> Path:
        return self.run_dir / "cover.jpg"

    def final_video_path(self) -> Path:
        return self.run_dir / "final_video.mp4"

    def bgm_path(self) -> Path:
        return self.run_dir / "bgm.mp3"


if __name__ == "__main__":
    import os
    from dotenv import load_dotenv
    load_dotenv()

    cf_id = os.getenv("CF_ACCOUNT_ID")
    cf_token = os.getenv("CF_API_TOKEN")
    hf_token = os.getenv("HF_TOKEN")
    sf_key = os.getenv("SILICONFLOW_API_KEY")

    if not any([sf_key, cf_id and cf_token]):
        print("请设置 SILICONFLOW_API_KEY 或 CF_ACCOUNT_ID+CF_API_TOKEN")
        exit(1)

    # 测试配图
    img_gen = ImageGenerator(siliconflow_key=sf_key, cf_account_id=cf_id, cf_api_token=cf_token)
    img = img_gen.generate("elderly couple drinking tea in garden, warm sunset, cinematic")
    Path("test_image.png").write_bytes(img)
    print("测试图片已生成: test_image.png")