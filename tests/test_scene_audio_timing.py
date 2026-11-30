import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from compose_video import VideoComposer


class SceneAudioTimingTests(unittest.TestCase):
    def setUp(self):
        self.composer = VideoComposer()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.video = Path(self.tmp.name) / "in.mp4"
        self.audio = Path(self.tmp.name) / "in.mp3"
        self.output = Path(self.tmp.name) / "out.mp4"

    def test_665_seconds_is_accelerated_to_five_seconds(self):
        with patch.object(self.composer, "_probe_duration", return_value=6.65), \
             patch.object(self.composer, "_run_ffmpeg") as run:
            self.composer._process_scene(self.video, self.audio, "字幕", self.output, 4)
        cmd = run.call_args.args[0]
        af_index = cmd.index("-af")
        self.assertIn("atempo=1.33000", cmd[af_index + 1])
        self.assertEqual(cmd[cmd.index("-t") + 1], "5")

    def test_audio_over_seven_seconds_is_rejected(self):
        with patch.object(self.composer, "_probe_duration", return_value=7.01), \
             patch.object(self.composer, "_run_ffmpeg") as run:
            with self.assertRaisesRegex(RuntimeError, "超过 7.0s 上限"):
                self.composer._process_scene(self.video, self.audio, "字幕", self.output, 4)
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
