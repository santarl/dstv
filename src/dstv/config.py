# src/dstv/config.py
import os
import toml
from pathlib import Path
from typing import Dict, Any, Tuple

CONFIG_FILE_NAME = "dstv.toml"
CONFIG_DIR_NAME = "dstv"

class ConfigError(Exception):
    """Custom exception for configuration related errors."""
    pass

def get_config_path() -> Path:
    """
    Determines the path to the configuration file, consistently using ~/.config.
    """
    return Path.home() / ".config" / CONFIG_DIR_NAME / CONFIG_FILE_NAME

def _ensure_config_file_exists() -> Tuple[Path, Path]:
    """
    Ensures the config directory and file exist, creating them with a placeholder
    if they don't. Returns (config_path, config_dir).
    """
    config_path = get_config_path()
    config_dir = config_path.parent

    if not config_dir.exists():
        print(f"Creating configuration directory: {config_dir}")
        config_dir.mkdir(parents=True, exist_ok=True)

    if not config_path.exists():
        print(f"Creating empty configuration file: {config_path}")
        initial_config = {
            "rd": {
                "api_key": "YOUR_RD_API_KEY_HERE"
            },
            "general": {
                "default_action": "ask" # Options: "play", "download", "ask"
            },
            "player": {
                "default": "mpv",
                "mpv_path": "mpv", # Or full path, e.g., "C:\\Program Files\\mpv\\mpv.exe"
                "mpv_args": "--fs --force-window=immediate --no-border" # Example arguments
            },
            "downloader": {
                "default": "aria2c", # Options: "aria2c", "curl"
                "aria2c_path": "aria2c",
                "aria2c_args": "-x 16 -s 16 -k 1M", # Example arguments for aria2c
                "curl_path": "curl",
                "curl_args": "-L -o" # Example arguments for curl. Needs output filename.
            }
        }
        with open(config_path, "w") as f:
            toml.dump(initial_config, f)
    return config_path, config_dir


def load_config() -> Dict[str, Any]:
    """
    Loads the configuration from dstv.toml.
    Ensures the configuration directory and an empty config file with a placeholder
    exist if they don't.
    """
    config_path, _ = _ensure_config_file_exists()
    config_data: Dict[str, Any] = {}

    try:
        with open(config_path, "r") as f:
            config_data = toml.load(f)
    except Exception as e:
        raise ConfigError(f"Error loading configuration from {config_path}: {e}\n"
                          "Please ensure the TOML file is correctly formatted.") from e

    # Ensure top-level sections exist with default empty dicts if not present
    if "rd" not in config_data: config_data["rd"] = {}
    if "general" not in config_data: config_data["general"] = {}
    if "player" not in config_data: config_data["player"] = {}
    if "downloader" not in config_data: config_data["downloader"] = {}

    # Add default values for new settings if they are missing
    if "api_key" not in config_data["rd"]:
        config_data["rd"]["api_key"] = "YOUR_RD_API_KEY_HERE"
    
    if "default_action" not in config_data["general"]:
        config_data["general"]["default_action"] = "ask"

    if "default" not in config_data["player"]:
        config_data["player"]["default"] = "mpv"
    if "mpv_path" not in config_data["player"]:
        config_data["player"]["mpv_path"] = "mpv"
    if "mpv_args" not in config_data["player"]:
        config_data["player"]["mpv_args"] = "--fs --force-window=immediate --no-border"

    if "default" not in config_data["downloader"]:
        config_data["downloader"]["default"] = "aria2c"
    if "aria2c_path" not in config_data["downloader"]:
        config_data["downloader"]["aria2c_path"] = "aria2c"
    if "aria2c_args" not in config_data["downloader"]:
        config_data["downloader"]["aria2c_args"] = "-x 16 -s 16 -k 1M"
    if "curl_path" not in config_data["downloader"]:
        config_data["downloader"]["curl_path"] = "curl"
    if "curl_args" not in config_data["downloader"]:
        config_data["downloader"]["curl_args"] = "-L -o"

    return config_data

def save_rd_api_key(api_key: str) -> None:
    """
    Saves the provided API key to the dstv.toml configuration file.
    """
    config_path, _ = _ensure_config_file_exists()
    config_data = load_config()
    config_data["rd"]["api_key"] = api_key

    try:
        with open(config_path, "w") as f:
            toml.dump(config_data, f)
        print(f"API key saved to {config_path}")
    except Exception as e:
        raise ConfigError(f"Error saving API key to {config_path}: {e}") from e

def get_rd_api_key() -> str:
    """
    Retrieves the 'api_key' from the loaded configuration under the '[rd]' section.
    Raises ConfigError if not found or is a placeholder.
    """
    config = load_config()
    key = config.get("rd", {}).get("api_key")
    config_path = get_config_path()

    if not key or key == "YOUR_RD_API_KEY_HERE":
        raise ConfigError(
            f"Debrid service API key is not configured or is a placeholder.\n"
            f"Please obtain your API key (e.g., from https://real-debrid.com/apitoken)."
        )
    return key

def get_default_action() -> str:
    """Retrieves the default action ('play', 'download', 'ask')."""
    return load_config().get("general", {}).get("default_action", "ask")

def get_player_settings() -> Dict[str, str]:
    """Retrieves player configuration."""
    config_data = load_config()
    player_config = config_data.get("player", {})
    default_player = player_config.get("default", "mpv")
    
    path_key = f"{default_player}_path"
    args_key = f"{default_player}_args"

    return {
        "default": default_player,
        "path": player_config.get(path_key, default_player), # Fallback to just "mpv" if path isn't explicit
        "args": player_config.get(args_key, "") # Default to empty string if no args
    }

def get_downloader_settings() -> Dict[str, str]:
    """Retrieves downloader configuration."""
    config_data = load_config()
    downloader_config = config_data.get("downloader", {})
    default_downloader = downloader_config.get("default", "aria2c")

    path_key = f"{default_downloader}_path"
    args_key = f"{default_downloader}_args"

    return {
        "default": default_downloader,
        "path": downloader_config.get(path_key, default_downloader), # Fallback to just "aria2c" or "curl"
        "args": downloader_config.get(args_key, "") # Default to empty string if no args
    }

if __name__ == "__main__":
    print(f"Expected config path: {get_config_path()}")
    try:
        _config = load_config()
        print(f"Loaded config: {_config}")
        key = get_rd_api_key()
        print(f"RD API Key: {'(Set)' if key else '(Error: should have raised)'}")

        print(f"\nDefault Action: {get_default_action()}")
        player_settings = get_player_settings()
        print(f"Player: {player_settings['default']}, Path: {player_settings['path']}, Args: '{player_settings['args']}'")
        downloader_settings = get_downloader_settings()
        print(f"Downloader: {downloader_settings['default']}, Path: {downloader_settings['path']}, Args: '{downloader_settings['args']}'")

    except ConfigError as e:
        print(f"Config Error: {e}")