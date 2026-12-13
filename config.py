from __future__ import annotations

import logging
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - optional in minimal test environments
    load_dotenv = None


TRUE_VALUES = {"1", "true", "yes", "on"}
FALSE_VALUES = {"0", "false", "no", "off"}


def _parse_bool(value: str | None, default: bool) -> bool:
    if value is None or value.strip() == "":
        return default
    normalized = value.strip().lower()
    if normalized in TRUE_VALUES:
        return True
    if normalized in FALSE_VALUES:
        return False
    return default


def _parse_int(value: str | None, default: int) -> int:
    if value is None or value.strip() == "":
        return default
    try:
        return int(value.strip())
    except ValueError:
        return default


@dataclass(frozen=True)
class AppConfig:
    bot_token: str
    tts_enabled: bool
    azure_tts_token: str
    azure_tts_region: str
    openai_enabled: bool
    openai_api_key: str
    openai_base_url: str
    openai_model: str
    data_dir: Path
    seed_data_dir: Path
    audio_dir: Path
    command_prefix: str
    discord_all_intents: bool
    sync_commands: bool
    voice_idle_timeout_seconds: int
    log_level: str
    admin_user_id: str

    @property
    def is_tts_active(self) -> bool:
        return self.tts_enabled and bool(self.azure_tts_token)

    @property
    def is_openai_active(self) -> bool:
        return self.openai_enabled and bool(self.openai_api_key)

    def validate_for_bot(self) -> None:
        if not self.bot_token:
            raise ValueError(
                "BOT_TOKEN is required to start the Discord bot. "
                "Set BOT_TOKEN in your environment or .env file."
            )


def load_config(env_file: str | Path | None = None) -> AppConfig:
    """Load application configuration from environment variables (and optional .env file)."""
    if load_dotenv is not None:
        dotenv_path = Path(env_file) if env_file is not None else Path(".env")
        if dotenv_path.exists():
            load_dotenv(dotenv_path=dotenv_path, override=False)

    bot_token = os.getenv("BOT_TOKEN", "").strip()
    azure_tts_token = os.getenv("AZURE_TTS_TOKEN", "").strip()
    azure_tts_region = os.getenv("AZURE_TTS_REGION", "japaneast").strip() or "japaneast"

    # TTS is disabled by default unless AZURE_TTS_TOKEN is set or TTS_ENABLED is explicitly enabled.
    tts_enabled = _parse_bool(os.getenv("TTS_ENABLED"), default=bool(azure_tts_token))

    openai_api_key = os.getenv("OPENAI_API_KEY", "").strip()
    openai_base_url = os.getenv("OPENAI_BASE_URL", "").strip()
    openai_model = os.getenv("OPENAI_MODEL", "gpt-3.5-turbo").strip() or "gpt-3.5-turbo"
    openai_enabled = _parse_bool(os.getenv("OPENAI_ENABLED"), default=bool(openai_api_key))

    data_dir = Path(os.getenv("DATA_DIR", "Data").strip() or "Data")
    seed_data_dir = Path(os.getenv("SEED_DATA_DIR", "Data").strip() or "Data")
    audio_dir = Path(os.getenv("AUDIO_DIR", "AudioFile").strip() or "AudioFile")

    command_prefix = os.getenv("COMMAND_PREFIX", "!").strip() or "!"
    discord_all_intents = _parse_bool(os.getenv("DISCORD_ALL_INTENTS"), default=False)
    sync_commands = _parse_bool(os.getenv("SYNC_COMMANDS"), default=True)
    voice_idle_timeout_seconds = max(
        30, _parse_int(os.getenv("VOICE_IDLE_TIMEOUT_SECONDS"), default=300)
    )
    log_level = os.getenv("LOG_LEVEL", "INFO").strip().upper() or "INFO"
    admin_user_id = os.getenv("ADMIN_USER_ID", "").strip()

    return AppConfig(
        bot_token=bot_token,
        tts_enabled=tts_enabled,
        azure_tts_token=azure_tts_token,
        azure_tts_region=azure_tts_region,
        openai_enabled=openai_enabled,
        openai_api_key=openai_api_key,
        openai_base_url=openai_base_url,
        openai_model=openai_model,
        data_dir=data_dir,
        seed_data_dir=seed_data_dir,
        audio_dir=audio_dir,
        command_prefix=command_prefix,
        discord_all_intents=discord_all_intents,
        sync_commands=sync_commands,
        voice_idle_timeout_seconds=voice_idle_timeout_seconds,
        log_level=log_level,
        admin_user_id=admin_user_id,
    )


def ensure_runtime_directories(config: AppConfig) -> None:
    """Create runtime data/audio directories and seed missing default data files."""
    config.data_dir.mkdir(parents=True, exist_ok=True)
    config.audio_dir.mkdir(parents=True, exist_ok=True)

    seed_files = (
        "ISO639-1_codes_list.json",
        "ISO639-1_mapping_list.json",
        "user_data.json",
        "voice_list_data.json",
    )

    if config.seed_data_dir.resolve() == config.data_dir.resolve():
        return

    for filename in seed_files:
        src = config.seed_data_dir / filename
        dst = config.data_dir / filename
        if src.exists() and not dst.exists():
            shutil.copy2(src, dst)


def configure_logging(level: str = "INFO") -> None:
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    logging.basicConfig(
        level=numeric_level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
