import asyncio
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import chatGPT
from config import ensure_runtime_directories, load_config
import tts
import voice_data as vd


REPO_DATA_DIR = Path(__file__).resolve().parent.parent / "Data"


class TestConfigAndRuntime(unittest.TestCase):
    def test_defaults_without_optional_tokens(self):
        with patch.dict(os.environ, {}, clear=True):
            cfg = load_config(env_file=Path("nonexistent.env"))
        self.assertEqual(cfg.bot_token, "")
        self.assertFalse(cfg.tts_enabled)
        self.assertFalse(cfg.is_tts_active)
        self.assertFalse(cfg.openai_enabled)
        self.assertFalse(cfg.is_openai_active)
        self.assertEqual(cfg.azure_tts_region, "japaneast")
        self.assertEqual(cfg.data_dir, Path("Data"))
        self.assertEqual(cfg.audio_dir, Path("AudioFile"))

        with self.assertRaises(ValueError):
            cfg.validate_for_bot()

    def test_explicit_disable_overrides_token(self):
        env = {
            "BOT_TOKEN": "discord-test-token",
            "AZURE_TTS_TOKEN": "azure-secret",
            "TTS_ENABLED": "false",
            "OPENAI_API_KEY": "openai-secret",
            "OPENAI_ENABLED": "0",
        }
        with patch.dict(os.environ, env, clear=True):
            cfg = load_config(env_file=Path("nonexistent.env"))
        cfg.validate_for_bot()
        self.assertFalse(cfg.tts_enabled)
        self.assertFalse(cfg.is_tts_active)
        self.assertFalse(cfg.openai_enabled)
        self.assertFalse(cfg.is_openai_active)

    def test_env_file_loaded_without_overriding_process_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / ".env"
            env_path.write_text(
                "BOT_TOKEN=from-dotenv\nAZURE_TTS_REGION=eastus\nLOG_LEVEL=DEBUG\n",
                encoding="utf-8",
            )
            with patch.dict(os.environ, {"BOT_TOKEN": "from-env"}, clear=True):
                cfg = load_config(env_file=env_path)
            self.assertEqual(cfg.bot_token, "from-env")
            self.assertEqual(cfg.azure_tts_region, "eastus")
            self.assertEqual(cfg.log_level, "DEBUG")

    def test_ensure_runtime_directories_seeds_missing_files_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "data"
            audio_dir = Path(tmp) / "audio"
            data_dir.mkdir(parents=True)
            custom_user_data = data_dir / "user_data.json"
            custom_user_data.write_text('{"custom": {}}', encoding="utf-8")

            env = {
                "DATA_DIR": str(data_dir),
                "AUDIO_DIR": str(audio_dir),
                "SEED_DATA_DIR": str(REPO_DATA_DIR),
            }
            with patch.dict(os.environ, env, clear=True):
                cfg = load_config(env_file=Path("nonexistent.env"))
                ensure_runtime_directories(cfg)

            self.assertTrue(audio_dir.is_dir())
            self.assertEqual(
                json.loads(custom_user_data.read_text(encoding="utf-8")),
                {"custom": {}},
            )
            self.assertTrue((data_dir / "voice_list_data.json").exists())
            self.assertTrue((data_dir / "ISO639-1_mapping_list.json").exists())

            module = vd.VoiceModule(data_dir=data_dir)
            self.assertGreater(len(module.voice_list), 0)
            self.assertIn("en", module.iso_mapping_list)

    def test_optional_tts_and_openai_graceful_fallback(self):
        self.assertIsNone(tts.azure_init(""))
        self.assertIsNone(tts.get_audio("en-US", "en-US-JennyNeural", "hi", None))

        chatGPT.openai_init("")
        reply = asyncio.run(chatGPT.request_chatgpt_v2("hello"))
        self.assertIn("not configured", reply.lower())


if __name__ == "__main__":
    unittest.main()
