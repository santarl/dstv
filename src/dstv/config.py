# src/dstv/config.py
import os
import toml
from pathlib import Path
from typing import Dict, Any, Tuple, List

CONFIG_FILE_NAME = "dstv.toml"
CONFIG_DIR_NAME = "dstv"
HISTORY_FILE_NAME = "history.jsonl"
STREMIO_CACHE_FILE_NAME = "stremio_cache.jsonl"
IMDB_API_CACHE_FILE_NAME = "imdb_api_cache.jsonl"


class ConfigError(Exception):
    """Custom exception for configuration related errors."""
    pass

def get_config_path() -> Path:
    """
    Determines the path to the main configuration file, consistently using ~/.config.
    """
    return Path.home() / ".config" / CONFIG_DIR_NAME / CONFIG_FILE_NAME

def get_cache_dir_path() -> Path:
    """
    Determines the path to the general cache directory within the config directory.
    """
    cache_dir = Path.home() / ".config" / CONFIG_DIR_NAME / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir

def get_history_file_path() -> Path:
    """
    Determines the path to the history file.
    """
    config_dir = Path.home() / ".config" / CONFIG_DIR_NAME
    config_dir.mkdir(parents=True, exist_ok=True)
    return config_dir / HISTORY_FILE_NAME

def get_stremio_cache_file_path() -> Path:
    """
    Determines the path to the Stremio cache file.
    """
    return get_cache_dir_path() / STREMIO_CACHE_FILE_NAME

def get_imdb_api_cache_file_path() -> Path:
    """
    Determines the path to the IMDB API cache file (for titles search).
    """
    return get_cache_dir_path() / IMDB_API_CACHE_FILE_NAME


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
                "default_action": "ask",
                "enable_strm_options": False,
                "history_limit": 100
            },
            "player": {
                "default": "mpv",
                "mpv_path": "mpv",
                "mpv_args": "--fs --force-window=immediate --no-border"
            },
            "downloader": {
                "default": "aria2c",
                "aria2c_path": "aria2c",
                "aria2c_args": "-x 16 -s 16 -k 1M",
                "curl_path": "curl",
                "curl_args": "-L"
            },
            "strm": {
                "strm_output_path": "./strm_files",
                "download_path_for_strm_creation": "./downloads_for_strm"
            },
            "stremio": {
                "torrentio_base_url": "https://torrentio.strem.fun",
                "results_per_page": 25,
                "stremio_cache_ttl_seconds": 3600,
                "enable_cached_filter": False, # Re-added
                "stremio_cached_filter_delay_seconds": 0.5 # New: Delay between checks
            },
            "imdb_api": {
                "base_url": "https://api.imdbapi.dev",
                "results_per_page": 10,
                "imdb_search_cache_ttl_seconds": 86400,
                "imdb_seasons_cache_ttl_seconds": 2592000,
                "imdb_episodes_cache_ttl_seconds": 86400
            }
        }
        with open(config_path, "w", encoding="utf-8") as f:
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
        with open(config_path, "r", encoding="utf-8") as f:
            config_data = toml.load(f)
    except Exception as e:
        raise ConfigError(f"Error loading configuration from {config_path}: {e}\n"
                          "Please ensure the TOML file is correctly formatted.") from e

    # Ensure top-level sections exist with default empty dicts if not present
    if "rd" not in config_data: config_data["rd"] = {}
    if "general" not in config_data: config_data["general"] = {}
    if "player" not in config_data: config_data["player"] = {}
    if "downloader" not in config_data: config_data["downloader"] = {}
    if "strm" not in config_data: config_data["strm"] = {}
    if "stremio" not in config_data: config_data["stremio"] = {}
    if "imdb_api" not in config_data: config_data["imdb_api"] = {}

    # Add default values for new settings if they are missing
    if "api_key" not in config_data["rd"]:
        config_data["rd"]["api_key"] = "YOUR_RD_API_KEY_HERE"
    
    if "default_action" not in config_data["general"]:
        config_data["general"]["default_action"] = "ask"
    if "enable_strm_options" not in config_data["general"]:
        config_data["general"]["enable_strm_options"] = False
    if "history_limit" not in config_data["general"]:
        config_data["general"]["history_limit"] = 100

    if "default" not in config_data["player"]:
        config_data["player"]["default"] = "mpv"
    if "mpv_path" not in config_data["player"]:
        config_data["player"]["mpv_path"] = "mpv"
    if "mpv_args" not in config_data["player"]:
        config_data["player"]["mpv_args"] = "--fs --force-window=immediate --no-border"

    if "default" not in config_data["downloader"]:
        config_data["downloader"]["default"] = "aria2c"
    if "aria2c_path" not in config_data["downloader"]:
        config_data["aria2c_path"] = "aria2c"
    if "aria2c_args" not in config_data["downloader"]:
        config_data["aria2c_args"] = "-x 16 -s 16 -k 1M"
    if "curl_path" not in config_data["downloader"]:
        config_data["downloader"]["curl_path"] = "curl"
    if "curl_args" not in config_data["downloader"]:
        config_data["curl_args"] = "-L"

    if "strm_output_path" not in config_data["strm"]:
        config_data["strm"]["strm_output_path"] = "./strm_files"
    if "download_path_for_strm_creation" not in config_data["strm"]:
        config_data["strm"]["download_path_for_strm_creation"] = "./downloads_for_strm"

    if "torrentio_base_url" not in config_data["stremio"]:
        config_data["stremio"]["torrentio_base_url"] = "https://torrentio.strem.fun"
    if "results_per_page" not in config_data["stremio"]:
        config_data["stremio"]["results_per_page"] = 25
    if "stremio_cache_ttl_seconds" not in config_data["stremio"]:
        config_data["stremio"]["stremio_cache_ttl_seconds"] = 3600
    if "enable_cached_filter" not in config_data["stremio"]:
        config_data["stremio"]["enable_cached_filter"] = False
    if "stremio_cached_filter_delay_seconds" not in config_data["stremio"]: # New delay setting
        config_data["stremio"]["stremio_cached_filter_delay_seconds"] = 0.5


    if "base_url" not in config_data["imdb_api"]:
        config_data["imdb_api"]["base_url"] = "https://api.imdbapi.dev"
    if "results_per_page" not in config_data["imdb_api"]:
        config_data["imdb_api"]["results_per_page"] = 10
    if "imdb_search_cache_ttl_seconds" not in config_data["imdb_api"]:
        config_data["imdb_api"]["imdb_search_cache_ttl_seconds"] = 86400
    if "imdb_seasons_cache_ttl_seconds" not in config_data["imdb_api"]:
        config_data["imdb_api"]["imdb_seasons_cache_ttl_seconds"] = 2592000
    if "imdb_episodes_cache_ttl_seconds" not in config_data["imdb_api"]:
        config_data["imdb_api"]["imdb_episodes_cache_ttl_seconds"] = 86400


    return config_data

def save_config_value(section: str, key: str, value: Any) -> None:
    """
    Saves a specific configuration value to the dstv.toml file.
    Creates sections if they don't exist.
    """
    config_path, _ = _ensure_config_file_exists()
    config_data = load_config()

    if section not in config_data:
        config_data[section] = {}
    config_data[section][key] = value

    try:
        with open(config_path, "w", encoding="utf-8") as f:
            toml.dump(config_data, f)
        print(f"Configuration saved to {config_path}")
    except Exception as e:
        raise ConfigError(f"Error saving configuration to {config_path}: {e}") from e


def save_rd_api_key(api_key: str) -> None:
    """
    Saves the provided API key to the dstv.toml configuration file.
    """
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

def get_enable_strm_options() -> bool:
    """Retrieves whether .strm file options are enabled."""
    return load_config().get("general", {}).get("enable_strm_options", False)

def get_history_limit() -> int:
    """Retrieves the history limit."""
    return load_config().get("general", {}).get("history_limit", 100)

def get_torrentio_base_url() -> str:
    """Retrieves the Torrentio base URL."""
    return load_config().get("stremio", {}).get("torrentio_base_url", "https://torrentio.strem.fun")

def get_stremio_results_per_page() -> int:
    """Retrieves the number of Stremio results to display per page."""
    return load_config().get("stremio", {}).get("results_per_page", 25)

def get_stremio_cache_ttl_seconds() -> int:
    """Retrieves the Stremio API cache TTL in seconds."""
    return load_config().get("stremio", {}).get("stremio_cache_ttl_seconds", 3600)

def get_enable_stremio_cached_filter() -> bool: # Re-added getter
    """Retrieves whether filtering Stremio streams by Real-Debrid cache status is enabled."""
    return load_config().get("stremio", {}).get("enable_cached_filter", False)

def get_stremio_cached_filter_delay_seconds() -> float: # New getter
    """Retrieves the delay between individual magnet checks for the cached filter."""
    return float(load_config().get("stremio", {}).get("stremio_cached_filter_delay_seconds", 0.5))


def get_imdb_api_base_url() -> str:
    """Retrieves the IMDB API base URL."""
    return load_config().get("imdb_api", {}).get("base_url", "https://api.imdbapi.dev")

def get_imdb_api_results_per_page() -> int:
    """Retrieves the number of IMDB API search results to display per page."""
    return load_config().get("imdb_api", {}).get("results_per_page", 10)

def get_imdb_search_cache_ttl_seconds() -> int:
    """Retrieves the IMDB API cache TTL for title searches in seconds."""
    return load_config().get("imdb_api", {}).get("imdb_search_cache_ttl_seconds", 86400)

def get_imdb_seasons_cache_ttl_seconds() -> int:
    """Retrieves the IMDB API cache TTL for seasons in seconds."""
    return load_config().get("imdb_api", {}).get("imdb_seasons_cache_ttl_seconds", 2592000)

def get_imdb_episodes_cache_ttl_seconds() -> int:
    """Retrieves the IMDB API cache TTL for episodes in seconds."""
    return load_config().get("imdb_api", {}).get("imdb_episodes_cache_ttl_seconds", 86400)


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

def get_strm_settings() -> Dict[str, str]:
    """Retrieves .strm file configuration."""
    config_data = load_config()
    strm_config = config_data.get("strm", {})
    return {
        "strm_output_path": strm_config.get("strm_output_path", "./strm_files"),
        "download_path_for_strm_creation": strm_config.get("download_path_for_strm_creation", "./downloads_for_strm")
    }


def get_configurable_items() -> List[Dict[str, Any]]:
    """
    Returns a structured list of configurable items with their current values
    and types for interactive editing.
    """
    current_config = load_config()
    
    return [
        {"section": "general", "key": "default_action", "description": "Default Action (single/multiple links)", "type": "select", "options": ["ask", "play", "download"], "current": current_config.get("general", {}).get("default_action")},
        {"section": "general", "key": "enable_strm_options", "description": "Enable .strm File Operations", "type": "confirm", "current": current_config.get("general", {}).get("enable_strm_options")},
        {"section": "general", "key": "history_limit", "description": "History Limit (number of entries)", "type": "text", "current": current_config.get("general", {}).get("history_limit"), "value_type": "int"},
        
        {"section": "player", "key": "mpv_path", "description": "MPV Player Path", "type": "text", "current": current_config.get("player", {}).get("mpv_path")},
        {"section": "player", "key": "mpv_args", "description": "MPV Player Arguments", "type": "text", "current": current_config.get("player", {}).get("mpv_args")},
        
        {"section": "downloader", "key": "aria2c_path", "description": "aria2c Downloader Path", "type": "text", "current": current_config.get("downloader", {}).get("aria2c_path")},
        {"section": "downloader", "key": "aria2c_args", "description": "aria2c Downloader Arguments", "type": "text", "current": current_config.get("downloader", {}).get("aria2c_args")},
        
        {"section": "downloader", "key": "curl_path", "description": "curl Downloader Path", "type": "text", "current": current_config.get("downloader", {}).get("curl_path")},
        {"section": "downloader", "key": "curl_args", "description": "curl Downloader Arguments", "type": "text", "current": current_config.get("downloader", {}).get("curl_args")},

        {"section": "strm", "key": "strm_output_path", "description": ".strm File Output Path", "type": "text", "current": current_config.get("strm", {}).get("strm_output_path")},
        {"section": "strm", "key": "download_path_for_strm_creation", "description": "Download Path for .strm Creation", "type": "text", "current": current_config.get("strm", {}).get("download_path_for_strm_creation")},

        {"section": "stremio", "key": "torrentio_base_url", "description": "Torrentio Base URL", "type": "text", "current": current_config.get("stremio", {}).get("torrentio_base_url")},
        {"section": "stremio", "key": "results_per_page", "description": "Stremio Results Per Page", "type": "text", "current": current_config.get("stremio", {}).get("results_per_page"), "value_type": "int"},
        {"section": "stremio", "key": "stremio_cache_ttl_seconds", "description": "Stremio Cache TTL (seconds)", "type": "text", "current": current_config.get("stremio", {}).get("stremio_cache_ttl_seconds"), "value_type": "int"},
        {"section": "stremio", "key": "enable_cached_filter", "description": "Enable Real-Debrid Cached Filter for Streams", "type": "confirm", "current": current_config.get("stremio", {}).get("enable_cached_filter")},
        {"section": "stremio", "key": "stremio_cached_filter_delay_seconds", "description": "Cached Filter Delay (seconds)", "type": "text", "current": current_config.get("stremio", {}).get("stremio_cached_filter_delay_seconds"), "value_type": "float"},

        {"section": "imdb_api", "key": "base_url", "description": "IMDB API Base URL", "type": "text", "current": current_config.get("imdb_api", {}).get("base_url")},
        {"section": "imdb_api", "key": "results_per_page", "description": "IMDB Search Results Per Page", "type": "text", "current": current_config.get("imdb_api", {}).get("results_per_page"), "value_type": "int"},
        {"section": "imdb_api", "key": "imdb_search_cache_ttl_seconds", "description": "IMDB Search Cache TTL (seconds)", "type": "text", "current": current_config.get("imdb_api", {}).get("imdb_search_cache_ttl_seconds"), "value_type": "int"},
        {"section": "imdb_api", "key": "imdb_seasons_cache_ttl_seconds", "description": "IMDB Seasons Cache TTL (seconds)", "type": "text", "current": current_config.get("imdb_api", {}).get("imdb_seasons_cache_ttl_seconds"), "value_type": "int"},
        {"section": "imdb_api", "key": "imdb_episodes_cache_ttl_seconds", "description": "IMDB Episodes Cache TTL (seconds)", "type": "text", "current": current_config.get("imdb_api", {}).get("imdb_episodes_cache_ttl_seconds"), "value_type": "int"},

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
        print(f"Enable STRM: {get_enable_strm_options()}")
        print(f"History Limit: {get_history_limit()}")
        print(f"Torrentio URL: {get_torrentio_base_url()}")
        print(f"Stremio Results Per Page: {get_stremio_results_per_page()}")
        print(f"Stremio Cache TTL: {get_stremio_cache_ttl_seconds()}")
        print(f"Enable Stremio Cached Filter: {get_enable_stremio_cached_filter()}")
        print(f"Stremio Cached Filter Delay: {get_stremio_cached_filter_delay_seconds()}")
        print(f"IMDB API URL: {get_imdb_api_base_url()}")
        print(f"IMDB Results Per Page: {get_imdb_api_results_per_page()}")
        print(f"IMDB Search Cache TTL: {get_imdb_search_cache_ttl_seconds()}")
        print(f"IMDB Seasons Cache TTL: {get_imdb_seasons_cache_ttl_seconds()}")
        print(f"IMDB Episodes Cache TTL: {get_imdb_episodes_cache_ttl_seconds()}")

        player_settings = get_player_settings()
        print(f"Player: {player_settings['default']}, Path: {player_settings['path']}, Args: '{player_settings['args']}'")
        downloader_settings = get_downloader_settings()
        print(f"Downloader: {downloader_settings['default']}, Path: {downloader_settings['path']}, Args: '{downloader_settings['args']}'")
        strm_settings = get_strm_settings()
        print(f"STRM Output Path: {strm_settings['strm_output_path']}")
        print(f"Download Path for STRM Creation: {strm_settings['download_path_for_strm_creation']}")

        print("\nConfigurable Items:")
        for item in get_configurable_items():
            print(f"  {item['description']}: {item['current']} (Type: {item['type']})")

    except ConfigError as e:
        print(f"Config Error: {e}")