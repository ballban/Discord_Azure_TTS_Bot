from __future__ import annotations

import argparse
import asyncio
from hashlib import sha256
import json
import logging
from pathlib import Path
import random
import re
import sys

import discord
from discord import app_commands
from discord.ext import tasks

from chatGPT import openai_init, request_chatgpt_v1, request_chatgpt_v2
from config import AppConfig, configure_logging, ensure_runtime_directories, load_config
from tts import azure_init, get_audio, save_audio_result
import voice_data as vd

logger = logging.getLogger(__name__)


def load_language_cache(data_dir: Path) -> dict[str, str]:
    cache_path = data_dir / "dic_text_sha256_language_code.json"
    if cache_path.exists():
        try:
            with cache_path.open("r", encoding="utf-8") as file:
                data = json.load(file)
                if isinstance(data, dict):
                    return data
        except Exception as exc:
            logger.warning("Failed to load language cache %s: %s", cache_path, exc)
    return {}


def save_language_cache(data_dir: Path, cache: dict[str, str]) -> None:
    cache_path = data_dir / "dic_text_sha256_language_code.json"
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    with cache_path.open("w", encoding="utf-8") as file:
        json.dump(cache, file, indent=2, ensure_ascii=False)


def get_voice_name(
    voice_module: vd.VoiceModule, user_voice_data: vd.UserModel, language_code: str
) -> tuple[str, str]:
    # User profile override for auto-detected language
    auto_key = f"auto-{language_code}"
    if auto_key in user_voice_data.voice_setting:
        return (
            user_voice_data.voice_setting[auto_key].locale,
            user_voice_data.voice_setting[auto_key].short_name,
        )

    # ISO mapping fallback
    if language_code in voice_module.iso_mapping_list:
        entry = voice_module.iso_mapping_list[language_code]
        if isinstance(entry, dict) and "Locale" in entry and "ShortName" in entry:
            return entry["Locale"], entry["ShortName"]

    # User default profile fallback
    if "default" in user_voice_data.voice_setting:
        return (
            user_voice_data.voice_setting["default"].locale,
            user_voice_data.voice_setting["default"].short_name,
        )

    # Global English fallback
    if "en" in voice_module.iso_mapping_list:
        entry = voice_module.iso_mapping_list["en"]
        if isinstance(entry, dict) and "Locale" in entry and "ShortName" in entry:
            return entry["Locale"], entry["ShortName"]

    return "en-US", "en-US-JennyNeural"


def build_intents(config: AppConfig) -> discord.Intents:
    if config.discord_all_intents:
        return discord.Intents.all()
    intents = discord.Intents.default()
    intents.message_content = True
    intents.voice_states = True
    return intents


def create_bot(config: AppConfig) -> tuple[discord.Client, app_commands.CommandTree]:
    ensure_runtime_directories(config)

    speech_config = (
        azure_init(config.azure_tts_token, region=config.azure_tts_region)
        if config.is_tts_active
        else None
    )
    if config.tts_enabled and not config.azure_tts_token:
        logger.warning("TTS_ENABLED is true but AZURE_TTS_TOKEN is empty; TTS remains disabled.")

    if config.is_openai_active:
        openai_init(
            config.openai_api_key,
            base_url=config.openai_base_url,
            default_model=config.openai_model,
        )
    else:
        openai_init("", default_model=config.openai_model)

    voice_module = vd.VoiceModule(data_dir=config.data_dir)
    dic_text_sha256_language_code = load_language_cache(config.data_dir)

    intents = build_intents(config)
    client = discord.Client(intents=intents)
    tree = app_commands.CommandTree(client)

    async def join(ctx: discord.Message):
        """Connect or move to the voice channel of the message author."""
        if getattr(ctx.author, "voice", None):
            bot_voice_client = next(
                (
                    voice_client
                    for voice_client in client.voice_clients
                    if voice_client.guild == ctx.author.guild
                ),
                None,
            )
            user_voice = ctx.author.voice
            if bot_voice_client:
                if bot_voice_client.channel != user_voice.channel:
                    await bot_voice_client.move_to(user_voice.channel)
            else:
                bot_voice_client = await user_voice.channel.connect()
            return bot_voice_client

        await ctx.channel.send("You are not in a voice Channel!")
        return None

    @tasks.loop(seconds=config.voice_idle_timeout_seconds)
    async def background_task():
        """Disconnect from empty voice channels periodically."""
        for voice_client in list(client.voice_clients):
            if len(voice_client.channel.voice_states.keys()) < 2:
                await voice_client.disconnect()
                logger.info("Disconnected from empty voice channel: %s", voice_client.channel)

    @background_task.before_loop
    async def before_background_task():
        await client.wait_until_ready()

    @client.event
    async def on_ready():
        logger.info("Logged in as %s", client.user)
        if not background_task.is_running():
            background_task.start()
        if config.sync_commands:
            try:
                synced = await tree.sync()
                logger.info("Synced %d command(s)", len(synced))
            except Exception as exc:
                logger.exception("Failed to sync app commands: %s", exc)
        logger.info(
            "Bot ready! tts_active=%s openai_active=%s data_dir=%s audio_dir=%s",
            speech_config is not None,
            config.is_openai_active,
            config.data_dir,
            config.audio_dir,
        )

    @tree.command(name="miel_bot")
    @app_commands.describe(question="What would you want to ask Miel?")
    async def miel_bot(interaction: discord.Interaction, question: str):
        reply_list = ["草", "哈哈哈哈哈哈", "是的", "他妈的"]
        await interaction.response.send_message(
            f"Q: {question}\nMiel: {random.choice(reply_list)}"
        )

    @tree.command(name="chat")
    @app_commands.describe(
        prompt="Just ask anything!",
        model="Default or 0: configured chat model. 1: legacy compatibility mode",
        show_all_response="Default: False",
        temperature="Default: 0.5",
        max_tokens="Default: 1000",
    )
    async def chat(
        interaction: discord.Interaction,
        prompt: str,
        model: int = 0,
        temperature: float = 0.5,
        max_tokens: int = 1000,
        show_all_response: bool = False,
    ):
        await interaction.response.defer()
        if model == 1:
            response = await request_chatgpt_v1(
                prompt,
                config.openai_model,
                temperature,
                max_tokens,
                show_all_response,
            )
        else:
            response = await request_chatgpt_v2(
                prompt,
                config.openai_model,
                show_all_response,
            )

        max_len = 1950
        if len(response) < max_len:
            await interaction.followup.send(f"Q: {prompt}\nA: {response}")
        else:
            message = await interaction.followup.send(
                f"Q: {prompt}\nA: {response[: max_len - len(prompt)]}"
            )
            for i in range(max_len - len(prompt), len(response), max_len):
                message = await message.reply(response[i : i + max_len])

    @client.event
    async def on_message(message: discord.Message):
        if message.author == client.user:
            return

        # Text must start with ` or ｀ and contain non-backtick text
        if not re.search(r"^(`|｀)[^`｀]+$", message.content):
            return

        if speech_config is None:
            logger.info("Ignoring TTS message because Azure TTS is disabled.")
            await message.channel.send("TTS is currently disabled on this bot.")
            return

        bot_voice_client = await join(message)
        if not bot_voice_client:
            return

        text = message.content[1:].strip()
        if not text:
            return

        user_voice_data = voice_module.get_user_data(str(message.author.id))

        text_split_list = text.split()
        text_language_key = text_split_list[0]
        has_language_key = True
        language = ""
        voice_name = ""

        if len(text_split_list) > 1:
            if text_language_key in user_voice_data.voice_setting:
                language = user_voice_data.voice_setting[text_language_key].locale
                voice_name = user_voice_data.voice_setting[text_language_key].short_name
                text = " ".join(text_split_list[1:])
            elif text_language_key in voice_module.iso_mapping_list:
                entry = voice_module.iso_mapping_list[text_language_key]
                language = entry["Locale"]
                voice_name = entry["ShortName"]
                text = " ".join(text_split_list[1:])
            else:
                has_language_key = False

        text_sha256 = sha256(text.encode("utf-8")).hexdigest()

        if not has_language_key or len(text_split_list) <= 1:
            language_code = dic_text_sha256_language_code.get(text_sha256, "en")
            language, voice_name = get_voice_name(voice_module, user_voice_data, language_code)
            logger.info("Resolved language=%s voice_name=%s", language_code, voice_name)
        else:
            logger.info("Language key=%s voice_name=%s", text_language_key, voice_name)

        audio_file_path = config.audio_dir / voice_name / f"{text_sha256}.ogg"
        if text == "test_music":
            audio_file_path = config.audio_dir / "1.m4a"

        if not audio_file_path.exists():
            result = get_audio(language, voice_name, text, speech_config)
            if result is None or len(getattr(result, "audio_data", b"")) < 1:
                mention = f" <@{config.admin_user_id}>" if config.admin_user_id else ""
                await message.channel.send(f"Failed to synthesize audio.{mention}")
                return

            if not save_audio_result(result, audio_file_path):
                await message.channel.send("Failed to save synthesized audio.")
                return
            dic_text_sha256_language_code[text_sha256] = language.split("-")[0]
            save_language_cache(config.data_dir, dic_text_sha256_language_code)

        audio_source = discord.FFmpegOpusAudio(source=str(audio_file_path))
        while bot_voice_client.is_playing():
            await asyncio.sleep(0.5)
        bot_voice_client.play(audio_source)

    @client.event
    async def on_message_edit(before, after):
        await on_message(after)

    @client.event
    async def on_error(event_name, *args, **kwargs):
        logger.exception("Discord event error in %s: args=%s kwargs=%s", event_name, args, kwargs)

    return client, tree


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Discord Azure TTS Bot")
    parser.add_argument(
        "--check-config",
        action="store_true",
        help="Validate configuration and initialize runtime paths without connecting to Discord.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    config = load_config()
    configure_logging(config.log_level)

    if args.check_config:
        ensure_runtime_directories(config)
        logger.info(
            "Config check passed: tts_active=%s openai_active=%s data_dir=%s audio_dir=%s bot_token_set=%s",
            config.is_tts_active,
            config.is_openai_active,
            config.data_dir,
            config.audio_dir,
            bool(config.bot_token),
        )
        return 0

    try:
        config.validate_for_bot()
    except ValueError as exc:
        logger.error("%s", exc)
        return 1

    client, _ = create_bot(config)
    client.run(config.bot_token, log_handler=None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
