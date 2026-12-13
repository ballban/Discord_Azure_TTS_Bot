import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

try:
    import discord  # noqa: F401
    import main as bot_main

    DISCORD_AVAILABLE = True
except ImportError:
    bot_main = None
    DISCORD_AVAILABLE = False

from config import load_config


REPO_DATA_DIR = Path(__file__).resolve().parent.parent / "Data"


@unittest.skipUnless(DISCORD_AVAILABLE, "discord.py is not installed in this Python environment")
class TestMainBot(unittest.TestCase):
    def test_check_config_returns_zero_without_bot_token(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = {
                "DATA_DIR": str(Path(tmp) / "data"),
                "AUDIO_DIR": str(Path(tmp) / "audio"),
                "SEED_DATA_DIR": str(REPO_DATA_DIR),
            }
            with patch.dict(os.environ, env, clear=True):
                exit_code = bot_main.main(["--check-config"])
            self.assertEqual(exit_code, 0)
            self.assertTrue((Path(tmp) / "data" / "user_data.json").exists())

    def test_main_returns_nonzero_when_bot_token_missing(self):
        with patch.dict(os.environ, {}, clear=True):
            exit_code = bot_main.main([])
        self.assertEqual(exit_code, 1)

    def test_create_bot_without_tts_or_openai(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = {
                "BOT_TOKEN": "dummy-token",
                "DATA_DIR": str(Path(tmp) / "data"),
                "AUDIO_DIR": str(Path(tmp) / "audio"),
                "SEED_DATA_DIR": str(REPO_DATA_DIR),
            }
            with patch.dict(os.environ, env, clear=True):
                cfg = load_config(env_file=Path("nonexistent.env"))
                client, tree = bot_main.create_bot(cfg)
            self.assertIsNotNone(client)
            command_names = {cmd.name for cmd in tree.get_commands()}
            self.assertIn("miel_bot", command_names)
            self.assertIn("chat", command_names)


if __name__ == "__main__":
    unittest.main()
