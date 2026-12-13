from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

try:
    import azure.cognitiveservices.speech as speech_sdk
    from azure.cognitiveservices.speech import (
        AudioDataStream,
        SpeechSynthesisOutputFormat,
    )

    AZURE_SDK_AVAILABLE = True
except ImportError:
    speech_sdk = None
    AudioDataStream = None
    SpeechSynthesisOutputFormat = None
    AZURE_SDK_AVAILABLE = False


def azure_init(key: str, region: str = "japaneast") -> Any | None:
    """Create an Azure SpeechConfig instance, or return None if unavailable/unconfigured."""
    if not key:
        logger.info("Azure TTS token not configured; TTS synthesis is disabled.")
        return None
    if not AZURE_SDK_AVAILABLE:
        logger.warning(
            "azure-cognitiveservices-speech package is not installed; TTS synthesis is disabled."
        )
        return None
    return speech_sdk.SpeechConfig(subscription=key, region=region)


def get_audio(language: str, voice_name: str, text: str, speech_config: Any):
    """Synthesize speech audio using Azure Speech SDK."""
    if speech_config is None or not AZURE_SDK_AVAILABLE:
        logger.warning("get_audio called while Azure TTS is disabled or unavailable.")
        return None

    speech_config.speech_synthesis_language = language
    speech_config.speech_synthesis_voice_name = voice_name
    speech_config.set_speech_synthesis_output_format(
        SpeechSynthesisOutputFormat["Ogg16Khz16BitMonoOpus"]
    )

    speech_synthesizer = speech_sdk.SpeechSynthesizer(speech_config=speech_config)
    result = speech_synthesizer.speak_text_async(text).get()

    if result.reason == speech_sdk.ResultReason.SynthesizingAudioCompleted:
        logger.info("Speech synthesized for text length=%d", len(text))
        return result

    if result.reason == speech_sdk.ResultReason.Canceled:
        cancellation_details = result.cancellation_details
        logger.warning("Speech synthesis canceled: %s", cancellation_details.reason)
        if (
            cancellation_details.reason == speech_sdk.CancellationReason.Error
            and cancellation_details.error_details
        ):
            logger.error("Azure TTS error details: %s", cancellation_details.error_details)
        return None

    return result


def save_audio_result(result: Any, output_path: str | Path) -> bool:
    """Persist synthesized Azure AudioDataStream result to disk."""
    if result is None or AudioDataStream is None:
        return False

    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    stream = AudioDataStream(result)
    stream.save_to_wav_file(str(target))
    return True
