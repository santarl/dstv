# src/dstv/config.py
import os
import toml
from pathlib import Path
from typing import Dict, Any, Tuple, List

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
                "curl_args": "-L" # Example arguments for curl. Needs output filename.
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
        config_data["downloader"]["curl_args"] = "-L"

    return config_data

def save_config_value(section: str, key: str, value: str) -> None:
    """
    Saves a specific configuration value to the dstv.toml file.
    Creates sections if they don't exist.
    """
    config_path, _ = _ensure_config_file_exists()
    config_data = load_config() # Load current config to merge

    if section not in config_data:
        config_data[section] = {}
    config_data[section][key] = value

    try:
        with open(config_path, "w") as f:
            toml.dump(config_data, f)
        print(f"Configuration saved to {config_path}")
    except Exception as e:
        raise ConfigError(f"Error saving configuration to {config_path}: {e}") from e


def save_rd_api_key(api_key: str) -> None:
    """
    Saves the provided API key to the dstv.toml configuration file.
    """
    # Delegating to save_config_value
    save_config_value("rd", "api_key", api_key)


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
        "path": player_config.get(path_key, default_player),
        "args": player_config.get(args_key, "")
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
        "path": downloader_config.get(path_key, default_downloader),
        "args": downloader_config.get(args_key, "")
    }

# New function to get a list of all configurable items for the menu
def get_configurable_items() -> List[Dict[str, Any]]:
    """
    Returns a structured list of configurable items with their current values
    and types for interactive editing.
    """
    current_config = load_config()
    
    # Define the structure of configurable items
    # 'path' indicates the TOML path (section, key)
    # 'description' for user-facing text
    # 'type' can be 'text' or 'select' for questionary, 'password' for API key
    # 'options' for 'select' type
    return [
        # General
        {"section": "general", "key": "default_action", "description": "Default Action (single/multiple links)", "type": "select", "options": ["ask", "play", "download"], "current": current_config.get("general", {}).get("default_action")},
        
        # Player (MPV)
        {"section": "player", "key": "mpv_path", "description": "MPV Player Path", "type": "text", "current": current_config.get("player", {}).get("mpv_path")},
        {"section": "player", "key": "mpv_args", "description": "MPV Player Arguments", "type": "text", "current": current_config.get("player", {}).get("mpv_args")},
        
        # Downloader (aria2c)
        {"section": "downloader", "key": "aria2c_path", "description": "aria2c Downloader Path", "type": "text", "current": current_config.get("downloader", {}).get("aria2c_path")},
        {"section": "downloader", "key": "aria2c_args", "description": "aria2c Downloader Arguments", "type": "text", "current": current_config.get("downloader", {}).get("aria2c_args")},
        
        # Downloader (curl)
        {"section": "downloader", "key": "curl_path", "description": "curl Downloader Path", "type": "text", "current": current_config.get("downloader", {}).get("curl_path")},
        {"section": "downloader", "key": "curl_args", "description": "curl Downloader Arguments", "type": "text", "current": current_config.get("downloader", {}).get("curl_args")},

        # Real-Debrid API Key (Special handling for password)
        {"section": "rd", "key": "api_key", "description": "Real-Debrid API Key", "type": "password", "current": "(set)" if current_config.get("rd", {}).get("api_key") and current_config.get("rd", {}).get("api_key") != "YOUR_RD_API_KEY_HERE" else "(not set)"},
    ]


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

        # Test save_config_value
        print("\nTesting save_config_value...")
        old_action = get_default_action()
        print(f"Old default_action: {old_action}")
        save_config_value("general", "default_action", "download")
        print(f"New default_action: {get_default_action()}")
        save_config_value("general", "default_action", old_action) # Restore old
        print(f"Restored default_action: {get_default_action()}")

        print("\nConfigurable Items:")
        for item in get_configurable_items():
            print(f"  {item['description']}: {item['current']} (Type: {item['type']})")

    except ConfigError as e:
        print(f"Config Error: {e}")