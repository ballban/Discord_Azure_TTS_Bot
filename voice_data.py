from __future__ import annotations

import json
import logging
import os
from pathlib import Path
import requests

logger = logging.getLogger(__name__)

VOICE_LIST_DATA_PATH = "Data/voice_list_data.json"
USER_DATA_PATH = "Data/user_data.json"
ISO639_MAPPING_LIST = "Data/ISO639-1_mapping_list.json"


class VoiceModel:
    """Voice model for voice list."""

    def __init__(self, voice: dict):
        self.data_raw = voice
        self.name = voice["Name"]
        self.display_name = voice["DisplayName"]
        self.local_name = voice["LocalName"]
        self.short_name = voice["ShortName"]
        self.gender = voice["Gender"]
        self.locale = voice["Locale"]
        self.locale_name = voice["LocaleName"]
        self.sample_rate_hertz = voice["SampleRateHertz"]
        self.voice_type = voice["VoiceType"]
        self.status = voice["Status"]
        self.style_list = voice["StyleList"] if "StyleList" in voice else None
        self.role_play_list = voice["RolePlayList"] if "RolePlayList" in voice else None

    def to_json(self):
        dic = {
            "Name": self.name,
            "DisplayName": self.display_name,
            "LocalName": self.local_name,
            "ShortName": self.short_name,
            "Gender": self.gender,
            "Locale": self.locale,
            "LocaleName": self.locale_name,
            "SampleRateHertz": self.sample_rate_hertz,
            "VoiceType": self.voice_type,
            "Status": self.status,
        }
        if self.style_list:
            dic["StyleList"] = self.style_list
        if self.role_play_list:
            dic["RolePlayList"] = self.role_play_list
        return dic


class UserModel:
    """Model for user."""

    def __init__(self, user_data):
        if user_data:
            self.data_raw = user_data
            self.user_id = user_data["UserId"]
            self.user_name = user_data.get("UserName")
            self.voice_setting = {
                key: VoiceModel(value)
                for key, value in user_data.get("VoiceSetting", {}).items()
            }
        else:
            self.data_raw = None
            self.user_id = None
            self.user_name = None
            self.voice_setting = {}

    def to_json(self):
        return {
            "UserId": self.user_id,
            "UserName": self.user_name,
            "VoiceSetting": {
                key: value.to_json() for key, value in self.voice_setting.items()
            },
        }


def __get_access_token(subscription_key: str, region: str = "japaneast") -> str:
    """Send request to get Azure access token."""
    fetch_token_url = f"https://{region}.api.cognitive.microsoft.com/sts/v1.0/issueToken"
    headers = {"Ocp-Apim-Subscription-Key": subscription_key}
    response = requests.post(fetch_token_url, headers=headers, timeout=15)
    response.raise_for_status()
    return str(response.text)


def __get_voice_list(subscription_key: str, access_token: str, region: str = "japaneast"):
    """Send request to get Azure voice list."""
    url = f"https://{region}.tts.speech.microsoft.com/cognitiveservices/voices/list"
    headers = {
        "Ocp-Apim-Subscription-Key": subscription_key,
        "Authorization": f"Bearer {access_token}",
    }
    response = requests.get(url, headers=headers, timeout=30)
    response.raise_for_status()
    return response.json()


def get_user_data_list(path: str | Path = USER_DATA_PATH) -> dict:
    """Get user data list from user_data.json."""
    target = Path(path)
    if not target.exists():
        logger.warning("User data file not found at %s; initializing empty dict.", target)
        return {}
    with target.open("r", encoding="utf-8") as file:
        return json.load(file)


def get_voice_list_from_local(path: str | Path = VOICE_LIST_DATA_PATH) -> list:
    """Get voice list from voice_list_data.json."""
    target = Path(path)
    if not target.exists():
        logger.warning("Voice list file not found at %s; initializing empty list.", target)
        return []
    with target.open("r", encoding="utf-8") as file:
        return json.load(file)


def get_voice_list_from_microsoft(
    path: str | Path = VOICE_LIST_DATA_PATH,
    subscription_key: str | None = None,
    region: str = "japaneast",
):
    """Get voice list from Azure and persist it locally."""
    key = (subscription_key if subscription_key is not None else os.getenv("AZURE_TTS_TOKEN", "")).strip()
    if not key:
        logger.warning("AZURE_TTS_TOKEN is not set; skipping remote voice list update.")
        return get_voice_list_from_local(path)

    access_token = __get_access_token(key, region=region)
    voice_list = __get_voice_list(key, access_token, region=region)
    if voice_list:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8") as file:
            json.dump(voice_list, file, indent=4, ensure_ascii=False)
        return voice_list

    logger.warning("Empty voice_list returned from Azure: %s", voice_list)
    return []


def get_iso_mapping_list(path: str | Path = ISO639_MAPPING_LIST) -> dict:
    target = Path(path)
    if not target.exists():
        logger.warning("ISO mapping file not found at %s; initializing empty dict.", target)
        return {}
    with target.open("r", encoding="utf-8") as file:
        return json.load(file)


class VoiceModule:
    def __init__(self, data_dir: str | Path = "Data"):
        self.data_dir = Path(data_dir)
        self.voice_list_path = self.data_dir / "voice_list_data.json"
        self.user_data_path = self.data_dir / "user_data.json"
        self.iso_mapping_path = self.data_dir / "ISO639-1_mapping_list.json"

        self.voice_list = get_voice_list_from_local(self.voice_list_path)
        self.user_data_list = get_user_data_list(self.user_data_path)
        self.iso_mapping_list = get_iso_mapping_list(self.iso_mapping_path)

    def save_user_data(self, user_model: UserModel):
        """Save user data setting to local file."""
        if str(user_model.user_id) in self.user_data_list:
            self.user_data_list[str(user_model.user_id)].update(user_model.to_json())
        else:
            self.user_data_list[str(user_model.user_id)] = user_model.to_json()
        self.user_data_path.parent.mkdir(parents=True, exist_ok=True)
        with self.user_data_path.open("w", encoding="utf-8") as file:
            json.dump(self.user_data_list, file, indent=4, ensure_ascii=False)

    def delete_user_data(self, user_model: UserModel):
        """Delete user data setting."""
        self.user_data_list.pop(str(user_model.user_id), None)
        self.user_data_path.parent.mkdir(parents=True, exist_ok=True)
        with self.user_data_path.open("w", encoding="utf-8") as file:
            json.dump(self.user_data_list, file, indent=4, ensure_ascii=False)

    def get_user_data(self, user_id: str, default: bool = True) -> UserModel:
        """Get user data by user id."""
        if user_id in self.user_data_list:
            user_data = self.user_data_list[user_id]
        elif default and "default" in self.user_data_list:
            user_data = self.user_data_list["default"]
        else:
            user_data = None
        return UserModel(user_data)

    def search(self, search_key1: str, search_key2: str = ""):
        """Search and return every voice data which contains search_key1 and search_key2."""
        result = [
            VoiceModel(voice)
            for voice in self.voice_list
            if len(
                {
                    value
                    for value in voice.values()
                    if isinstance(value, str) and search_key1.lower() in value.lower()
                }
            )
            > 0
        ]
        if search_key2:
            result = [
                item
                for item in result
                if len(
                    {
                        value
                        for value in item.data_raw.values()
                        if isinstance(value, str) and search_key2.lower() in value.lower()
                    }
                )
                > 0
            ]
        return result

    def set_iso_mapping_data(self, key: str, voice_name: str, set_first: bool = False):
        """Set iso mapping data."""
        search_list = self.search(voice_name)
        if len(search_list) > 0:
            if len(search_list) == 1 or set_first:
                self.iso_mapping_list[key] = search_list[0].to_json()
                self.iso_mapping_path.parent.mkdir(parents=True, exist_ok=True)
                with self.iso_mapping_path.open("w", encoding="utf-8") as file:
                    json.dump(self.iso_mapping_list, file, indent=4, ensure_ascii=False)
                return "Voice set"
            return "Wrong voice name"
        return "Wrong voice name"
