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
        initial_config = {"rd": {"api_key": "YOUR_RD_API_KEY_HERE"}}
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

    # Ensure the 'rd' section exists to prevent KeyError later
    if "rd" not in config_data:
        config_data["rd"] = {}
    # Ensure the 'api_key' exists, even if empty, for consistent access
    if "api_key" not in config_data["rd"]:
        config_data["rd"]["api_key"] = "YOUR_RD_API_KEY_HERE" # Add placeholder if missing

    return config_data

def save_rd_api_key(api_key: str) -> None:
    """
    Saves the provided API key to the dstv.toml configuration file.
    """
    config_path, _ = _ensure_config_file_exists()
    config_data = load_config() # Load current config to merge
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

if __name__ == "__main__":
    print(f"Expected config path: {get_config_path()}")
    try:
        _config = load_config()
        print(f"Loaded config: {_config}")
        key = get_rd_api_key()
        print(f"RD API Key: {'(Set)' if key else '(Error: should have raised)'}")

        # Test saving a key
        test_key = "test_12345"
        print(f"\nAttempting to save test key: {test_key}")
        save_rd_api_key(test_key)
        print(f"Key after save: {get_rd_api_key()}")

        # Reset to placeholder for further testing
        save_rd_api_key("YOUR_RD_API_KEY_HERE")
        print("\nKey reset to placeholder.")
    except ConfigError as e:
        print(f"Config Error: {e}")