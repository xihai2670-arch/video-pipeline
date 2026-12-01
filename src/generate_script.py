"""文案生成模块 - 优先 SiliconFlow (Qwen2.5-72B)，回退 Gemini"""
import json
import logging
import random
import os
from pathlib import Path
from typing import Dict, List, Any, Optional
from utils import load_yaml, ROOT_DIR, CONFIG_DIR, retry_with_backoff
from compliance import ComplianceChecker

logger = logging.getLogger(__name__)

# --- SiliconFlow (优先，国内直连，OpenAI 兼容) ---
try:
    from openai import OpenAI
    SILICONFLOW_AVAILABLE = True
except ImportError:
    SILICONFLOW_AVAILABLE = False
    logger.warning("openai 未安装，将尝试 Gemini")

# --- Gemini (回退) ---
try:
    from google import genai
    GENAI_NEW = True
    genai_old = None
except ImportError:
    GENAI_NEW = False
    try:
        import google.generativeai as genai_old
    except ImportError:
        genai_old = None
    logger.warning("google-genai 未安装，尝试旧版 google-generativeai")


class ScriptGenerator:
    """脚本生成器：SiliconFlow 优先 → Gemini 回退"""

    def __init__(self, api_key: str, siliconflow_key: str = None):
        self.gemini_key = api_key
        self.siliconflow_key = siliconflow_key or os.getenv("SILICONFLOW_API_KEY")
        
        # 主备服务分别初始化；主服务运行时失败时才真正切换到 Gemini。
        self.use_siliconflow = SILICONFLOW_AVAILABLE and bool(self.siliconflow_key)
        self.gemini_available = bool(api_key) and (GENAI_NEW or genai_old is not None)

        if self.use_siliconflow:
            self.sf_client = OpenAI(
                api_key=self.siliconflow_key,
                base_url="https://api.siliconflow.cn/v1",
                timeout=60.0,
                max_retries=0,
            )
            self.sf_model = "Qwen/Qwen2.5-72B-Instruct"
            logger.info("已初始化 SiliconFlow (Qwen2.5-72B)")
        if self.gemini_available:
            if GENAI_NEW:
                self.gemini_client = genai.Client(api_key=api_key)
                self.model_names = [
                    "gemini-1.5-flash", "gemini-1.5-pro", "gemini-1.0-pro"
                ]
            else:
                genai_old.configure(api_key=api_key)
                self.gemini_model = genai_old.GenerativeModel("gemini-1.5-flash")
            logger.info("已初始化 Gemini 备用服务")
        if not self.use_siliconflow and not self.gemini_available:
            raise RuntimeError("至少配置 SILICONFLOW_API_KEY 或 GEMINI_API_KEY，且安装对应 SDK")
        
        self.templates = load_yaml(CONFIG_DIR / "prompt_templates.yaml")
        self.character_bible = load_yaml(CONFIG_DIR / "character_bible.yaml")["main_characters"]
        self.topics = self._load_topics()
        self.compliance = ComplianceChecker()

    def _load_topics(self) -> List[str]:
        default_topics = [
            "老伴离世半年，独自种下的桃树今年开花了",
            "退休教师捡到流浪猫，照顾过程治愈了自己",
            "孙子视频通话教奶奶用智能手机，闹出笑话却拉近了心",
            "女儿远嫁三年未归，母亲把院子种满女儿爱吃的草莓",
            "老父亲偷偷学做抖音，只为给孙女拍成长纪录片",
            "空巢老人收养流浪狗，原来安静的屋里有了脚步声",
            "七十岁大爷给病床前的老伴读半辈子写的日记",
            "儿子送的智能手环报警了，原来是老父亲独自爬山迷路",
            "奶奶把压箱底的旧照片洗成相册，每张背后都写着故事",
            "老两口吵架半世纪，却从未睡过分床",
            "六十岁学剪辑，把儿孙成长拼成《家族简史》发朋友圈",
            "退休医生在社区义诊十年，被邻居称为楼下的半个儿",
            "老奶奶用废纸箱折出孙子梦想的城堡，成了小区网红",
            "七十岁大妈考取心理咨询师证，专治年轻人的丧文化",
            "老爷爷坚持手写信给在外打工的儿子，一封信寄三十年",
            "退休工程师自制助听器，帮同龄人听清儿孙叫唤声",
            "老阿姨把阳台种成空中菜园，邻里共享成了社区食堂",
            "八十岁老人坚持每天游泳，只为不给子女添麻烦",
            "老教授退休后进小学当志愿者，教孩子们种树识鸟",
            "老两口攒十年旅行基金，说走就走走遍大江南北",
            "老裁缝用缝纫机修补孙女婚纱，针脚里藏着三代人的爱",
            "退休厂长带着旧工友修复废弃火车站，成了网红打卡地",
            "老唱片收藏家播放三十年前的方言童谣，唤醒巷子里的童年",
            "老木匠不用图纸凭手感做摇椅，孙子坐上秒睡着",
            "八十岁老中医坚持手写病历，字迹工整如印刷体",
            "老京剧票友在公园唱了一辈子戏，如今教孙辈念唱做打",
            "老照相馆师傅用大画幅相机给邻里拍全家福，免费三十年",
            "退休图书管理员把自家院子改成24小时微图书馆",
            "老船工讲三十年河上往事，录成有声书留给后人",
            "老茶农守着百年茶树，说慢工出细活日子也是熬出来的",
        ]
        topics_file = CONFIG_DIR / "topics.txt"
        if topics_file.exists():
            from utils import load_text_lines
            file_topics = load_text_lines(topics_file)
            if file_topics:
                return file_topics
        return default_topics

    def pick_topic(self, used_topics: Optional[List[str]] = None) -> str:
        used = set(used_topics or [])
        available = [t for t in self.topics if t not in used]
        if not available:
            available = self.topics
        return random.choice(available)

    @retry_with_backoff(max_attempts=3, base_delay=5.0)
    def generate_script(self, topic: str) -> Dict[str, Any]:
        system_prompt = self.templates["script_generation"]["system_prompt"]
        user_prompt = self.templates["script_generation"]["user_prompt"].replace("{{topic}}", topic)
        character = self.character_bible
        husband, wife = character["husband"], character["wife"]
        user_prompt += ("\n\n全片固定中国老夫妻角色圣经（必须逐场景严格一致）：\n"
            f"夫妻组合 ID：{character['couple_id']}\n关系：{character['relationship']}\n"
            f"丈夫 ID：{husband['id']}；外观：{husband['description']}；身份锁定：{husband['identity_lock']}\n"
            f"妻子 ID：{wife['id']}；外观：{wife['description']}；身份锁定：{wife['identity_lock']}\n"
            f"整体身份规则：{character['identity_lock']}\n视觉风格：{character['visual_style']}\n"
            "分镜可以根据剧情只出现丈夫、只出现妻子或两人同框，但不得创造第三位固定主角。"
            "每个 image_prompt/video_prompt 必须写明本镜头出现的角色 ID，并保持对应人物外貌、服装和身份连续。"
            "若两人同框，明确两人各自的位置和动作，避免面孔混合或身份互换。")
        logger.info(f"生成脚本: {topic[:30]}...")

        if self.use_siliconflow:
            try:
                return self._generate_with_siliconflow(system_prompt, user_prompt, topic)
            except Exception as exc:
                if not self.gemini_available:
                    raise
                logger.warning("SiliconFlow 文案生成失败，切换 Gemini：%s", exc)
        if self.gemini_available:
            return self._generate_with_gemini(system_prompt, user_prompt, topic)
        raise RuntimeError("没有可用的文案生成服务")

    def _generate_with_siliconflow(self, system_prompt: str, user_prompt: str, topic: str) -> Dict[str, Any]:
        """SiliconFlow 极速生成，原生 JSON 模式"""
        response = self.sf_client.chat.completions.create(
            model=self.sf_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.8,
            max_tokens=4096,
            response_format={"type": "json_object"}
        )
        script = json.loads(response.choices[0].message.content)
        script["topic"] = topic
        return self._validate_and_fix(script)

    def _generate_with_gemini(self, system_prompt: str, user_prompt: str, topic: str) -> Dict[str, Any]:
        """Gemini 回退：多模型名尝试"""
        if GENAI_NEW:
            from google.genai import types
            last_error = None
            for model_name in self.model_names:
                try:
                    logger.info(f"尝试 Gemini 模型: {model_name}")
                    response = self.gemini_client.models.generate_content(
                        model=model_name,
                        contents=[system_prompt, user_prompt],
                        config=types.GenerateContentConfig(
                            temperature=0.8, top_p=0.9, top_k=40,
                            max_output_tokens=4096, response_mime_type="application/json"
                        )
                    )
                    script = json.loads(response.text)
                    logger.info(f"Gemini 模型 {model_name} 成功")
                    break
                except Exception as e:
                    last_error = e
                    logger.warning(f"Gemini {model_name} 失败: {e}")
            else:
                raise last_error or RuntimeError("所有 Gemini 模型失败")
        else:
            response = self.gemini_model.generate_content(
                [system_prompt, user_prompt],
                generation_config=genai_old.GenerationConfig(
                    temperature=0.8, top_p=0.9, top_k=40,
                    max_output_tokens=4096, response_mime_type="application/json"
                )
            )
            script = json.loads(response.text)
        
        script["topic"] = topic
        return self._validate_and_fix(script)

    def _validate_and_fix(self, script: Dict[str, Any]) -> Dict[str, Any]:
        required = ["title", "cover_title", "cover_subtitle", "scenes", "bgm_mood", "tags"]
        for field in required:
            if field not in script:
                script[field] = "" if field != "scenes" else []
        scenes = script.get("scenes", [])
        if not isinstance(scenes, list) or len(scenes) != 6:
            raise ValueError(f"脚本必须包含恰好 6 个真实分镜，当前为 {len(scenes) if isinstance(scenes, list) else '非列表'}")
        for i, scene in enumerate(scenes):
            for field in ("narration", "image_prompt", "video_prompt", "subtitle"):
                if not isinstance(scene.get(field), str) or not scene[field].strip():
                    raise ValueError(f"第 {i+1} 个分镜缺少有效字段：{field}")
            scene["index"] = i + 1
            scene["duration"] = 5
            character = self.character_bible
            husband, wife = character["husband"], character["wife"]
            couple_lock = (
                f". Fixed Chinese elderly couple {character['couple_id']}. "
                f"HUSBAND {husband['id']}: {husband['description']}. {husband['identity_lock']}. "
                f"WIFE {wife['id']}: {wife['description']}. {wife['identity_lock']}. "
                f"Couple identity lock: {character['identity_lock']}. "
                f"Visual style: {character['visual_style']}. Negative: {character['negative_prompt']}"
            )
            scene["image_prompt"] += couple_lock
            scene["video_prompt"] += (
                f". Maintain fixed couple {character['couple_id']}; husband {husband['id']} "
                f"and wife {wife['id']} must retain their own distinct faces, ages, hair and clothes. "
                "Preserve identities during natural motion; no face morphing, identity swap or wardrobe drift."
            )
        return script

    def generate_with_compliance(self, topic: str, max_retries: int = 3) -> Dict[str, Any]:
        for attempt in range(max_retries):
            script = self.generate_script(topic)
            compliance_result = self.compliance.check_script(script)
            if compliance_result["passed"]:
                logger.info(f"脚本合规通过: {topic[:30]}")
                script["compliance"] = compliance_result
                return script
            else:
                logger.warning(
                    f"合规不通过 (尝试 {attempt+1}/{max_retries}): "
                    f"{compliance_result['high_count']} 高危 / "
                    f"{compliance_result['medium_count']} 中危"
                )
                for issue in compliance_result["issues"]:
                    if issue["severity"] in ("high", "medium"):
                        logger.warning(
                            "  - [%s] %s @ %s",
                            issue["severity"], issue["detail"], issue["location"]
                        )
                    else:
                        logger.debug(
                            "  - [%s] %s @ %s",
                            issue["severity"], issue["detail"], issue["location"]
                        )
                if attempt < max_retries - 1:
                    topic = self.pick_topic([topic])
        script["compliance"] = compliance_result
        script["compliance_warning"] = "合规检查未通过，请人工复核"
        return script


if __name__ == "__main__":
    import os
    from dotenv import load_dotenv
    load_dotenv()
    api_key = os.getenv("GEMINI_API_KEY")
    sf_key = os.getenv("SILICONFLOW_API_KEY")
    if not api_key and not sf_key:
        print("请设置 GEMINI_API_KEY 或 SILICONFLOW_API_KEY")
        exit(1)
    generator = ScriptGenerator(api_key or "", sf_key)
    topic = generator.pick_topic()
    script = generator.generate_with_compliance(topic)
    print(json.dumps(script, ensure_ascii=False, indent=2))