# src/dstv/imdb_api.py
import requests
import sys
import json
import subprocess
import time
import os
import shutil
from pathlib import Path
from typing import List, Dict, Any, Optional, Callable

from . import config
from .config import ConfigError
from . import rd_client


class ImdbAPIError(Exception):
    """Custom exception for IMDB API errors."""
    pass

class ImdbCacheBase:
    """Base class for IMDB API caches."""
    def __init__(self, cache_file_name: str, ttl_seconds_getter: Callable[[], int]):
        self._cache_file_name = cache_file_name
        self._ttl_seconds_getter = ttl_seconds_getter
        self.cache: Dict[str, Dict[str, Any]] = {}
        if self._cache_file_name:
            self._load_cache()

    @property
    def cache_file(self) -> Path:
        return config.get_cache_dir_path() / self._cache_file_name

    def _load_cache(self):
        self.cache = {}
        if self.cache_file.exists():
            try:
                with open(self.cache_file, "r", encoding="utf-8") as f:
                    for line in f:
                        data = json.loads(line)
                        cache_key = data.pop("cache_key")
                        self.cache[cache_key] = data
            except json.JSONDecodeError as e:
                print(f"Error reading IMDB cache file {self.cache_file}: {e}. Cache might be corrupted.", file=sys.stderr)
                self.cache = {}
            except Exception as e:
                print(f"An unexpected error occurred loading IMDB cache: {e}", file=sys.stderr)

    def _save_cache(self):
        try:
            self.cache_file.parent.mkdir(parents=True, exist_ok=True)
            temp_file = self.cache_file.with_suffix(".jsonl.tmp")
            
            with open(temp_file, "w", encoding="utf-8") as f:
                for cache_key, entry in self.cache.items():
                    entry_to_save = {"cache_key": cache_key, **entry}
                    f.write(json.dumps(entry_to_save) + "\n")
            
            os.replace(temp_file, self.cache_file)
        except Exception as e:
            print(f"Error saving IMDB cache file {self.cache_file}: {e}", file=sys.stderr)

    def get(self, cache_key: str) -> Optional[Any]:
        entry = self.cache.get(cache_key)
        if entry:
            ttl = self._ttl_seconds_getter()
            if (time.time() - entry["timestamp"]) < ttl:
                print(f"Using cached IMDB API response for '{cache_key}' from {self.cache_file.name}", file=sys.stderr)
                return entry["data"]
            else:
                print(f"Cached IMDB API response for '{cache_key}' from {self.cache_file.name} expired.", file=sys.stderr)
                del self.cache[cache_key]
                self._save_cache()
        return None

    def set(self, cache_key: str, data: Any):
        self.cache[cache_key] = {"timestamp": time.time(), "data": data}
        self._save_cache()

    def clear(self):
        self.cache = {}
        if self.cache_file.exists():
            try:
                os.remove(self.cache_file)
                print(f"IMDB API cache cleared: {self.cache_file.name}", file=sys.stderr)
            except Exception as e:
                print(f"Error clearing IMDB API cache file {self.cache_file.name}: {e}", file=sys.stderr)
        else:
            print(f"IMDB API cache file {self.cache_file.name} does not exist, nothing to clear.", file=sys.stderr)


class ImdbSearchCache(ImdbCacheBase):
    def __init__(self):
        super().__init__(config.IMDB_API_CACHE_FILE_NAME, config.get_imdb_search_cache_ttl_seconds)


class ImdbShowSpecificCache(ImdbCacheBase):
    """Cache for IMDB data that is specific to an IMDB ID (e.g., seasons, episodes)."""
    def __init__(self, ttl_seconds_getter: Callable[[], int]):
        super().__init__(cache_file_name="", ttl_seconds_getter=ttl_seconds_getter)

    def _get_show_cache_file_path(self, imdb_id: str, suffix: str) -> Path:
        """Generates a cache file path for a specific show and data type."""
        return config.get_cache_dir_path() / f"{imdb_id}_{suffix}.jsonl"

    def _load_show_cache(self, imdb_id: str, suffix: str):
        """Loads cache for a specific show/suffix into self.cache."""
        self.cache = {}
        cache_file = self._get_show_cache_file_path(imdb_id, suffix)
        if cache_file.exists():
            try:
                with open(cache_file, "r", encoding="utf-8") as f:
                    for line in f:
                        data = json.loads(line)
                        cache_key = data.pop("cache_key")
                        self.cache[cache_key] = data
            except json.JSONDecodeError as e:
                print(f"Error reading IMDB cache file {cache_file}: {e}. Cache might be corrupted.", file=sys.stderr)
            except Exception as e:
                print(f"An unexpected error occurred loading IMDB cache: {e}", file=sys.stderr)

    def _save_show_cache(self, imdb_id: str, suffix: str):
        """Saves cache for a specific show/suffix from self.cache."""
        cache_file = self._get_show_cache_file_path(imdb_id, suffix)
        try:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            temp_file = cache_file.with_suffix(".jsonl.tmp")
            
            with open(temp_file, "w", encoding="utf-8") as f:
                for cache_key, entry in self.cache.items():
                    entry_to_save = {"cache_key": cache_key, **entry}
                    f.write(json.dumps(entry_to_save) + "\n")
            
            os.replace(temp_file, cache_file)
        except Exception as e:
            print(f"Error saving IMDB cache file {cache_file}: {e}", file=sys.stderr)

    def get_for_show(self, imdb_id: str, cache_key: str, suffix: str) -> Optional[Any]:
        """Gets a cached entry for a specific show and cache key."""
        self._load_show_cache(imdb_id, suffix)
        entry = self.cache.get(cache_key)
        if entry:
            ttl = self._ttl_seconds_getter()
            if (time.time() - entry["timestamp"]) < ttl:
                print(f"Using cached IMDB API response for '{cache_key}' from {imdb_id}_{suffix}.jsonl", file=sys.stderr)
                return entry["data"]
            else:
                print(f"Cached IMDB API response for '{cache_key}' from {imdb_id}_{suffix}.jsonl expired.", file=sys.stderr)
                del self.cache[cache_key]
                self._save_show_cache(imdb_id, suffix)
        return None

    def set_for_show(self, imdb_id: str, cache_key: str, suffix: str, data: Any):
        """Sets a cached entry for a specific show and cache key."""
        self._load_show_cache(imdb_id, suffix)
        self.cache[cache_key] = {"timestamp": time.time(), "data": data}
        self._save_show_cache(imdb_id, suffix)

    def clear_for_show(self, imdb_id: str, suffix: str):
        """Clears cache for a specific show and data type."""
        cache_file = self._get_show_cache_file_path(imdb_id, suffix)
        if cache_file.exists():
            try:
                os.remove(cache_file)
                print(f"IMDB API cache cleared for {imdb_id}_{suffix}.jsonl", file=sys.stderr)
            except Exception as e:
                print(f"Error clearing IMDB API cache file {imdb_id}_{suffix}.jsonl: {e}", file=sys.stderr)
        else:
            print(f"IMDB API cache file {imdb_id}_{suffix}.jsonl does not exist, nothing to clear.", file=sys.stderr)
    
    def clear_all(self):
        """Clears all show-specific cache files handled by this instance."""
        cache_dir = config.get_cache_dir_path()
        for f in cache_dir.iterdir():
            if f.name.startswith("tt") and (f.name.endswith("_seasons.jsonl") or f.name.endswith("_episodes.jsonl")):
                try:
                    os.remove(f)
                    print(f"Cleared IMDB show-specific cache file: {f.name}", file=sys.stderr)
                except Exception as e:
                    print(f"Error clearing IMDB show-specific cache file {f.name}: {e}", file=sys.stderr)


imdb_search_cache = ImdbSearchCache()
imdb_seasons_cache = ImdbShowSpecificCache(config.get_imdb_seasons_cache_ttl_seconds)
imdb_episodes_cache = ImdbShowSpecificCache(config.get_imdb_episodes_cache_ttl_seconds)


def _make_imdb_api_request(endpoint: str, cache_instance: ImdbCacheBase, cache_key: str, force_fetch: bool = False, imdb_id_for_show_cache: Optional[str] = None, cache_suffix: Optional[str] = None) -> Any:
    """Helper to make authenticated requests to the IMDB API with caching."""
    
    if imdb_id_for_show_cache and cache_suffix:
        if not force_fetch:
            cached_data = cache_instance.get_for_show(imdb_id_for_show_cache, cache_key, cache_suffix)
            if cached_data is not None:
                return cached_data
    else:
        if not force_fetch:
            cached_data = cache_instance.get(cache_key)
            if cached_data is not None:
                return cached_data

    imdb_api_base_url = config.get_imdb_api_base_url()
    url = f"{imdb_api_base_url}{endpoint}"

    if rd_client._VERBOSE_MODE:
        print(f"\n--- IMDB API Request ---", file=sys.stderr)
        print(f"URL: {url}", file=sys.stderr)
        print(f"-------------------", file=sys.stderr)
    else:
        print(f"Fetching IMDB API data for '{cache_key}' (force_fetch={force_fetch})...", file=sys.stderr)

    try:
        headers = {"accept": "application/json"}
        response = requests.get(url, headers=headers)
        response.raise_for_status()

        response_json = response.json()

        if rd_client._VERBOSE_MODE:
            print(f"\n--- IMDB API Response (Status: {response.status_code}) ---", file=sys.stderr)
            if rd_client._check_jq_available():
                try:
                    jq_process = subprocess.run(
                        ["jq", "."],
                        input=json.dumps(response_json).encode('utf-8'),
                        capture_output=True,
                        check=True
                    )
                    print(jq_process.stdout.decode('utf-8'), file=sys.stderr)
                except (subprocess.CalledProcessError, FileNotFoundError) as jq_err:
                    print(f"Error calling jq, printing raw JSON: {jq_err}", file=sys.stderr)
                    print(json.dumps(response_json, indent=2), file=sys.stderr)
            else:
                print(json.dumps(response_json, indent=2), file=sys.stderr)
            print(f"-------------------", file=sys.stderr)

        if imdb_id_for_show_cache and cache_suffix:
            cache_instance.set_for_show(imdb_id_for_show_cache, cache_key, cache_suffix, response_json)
        else:
            cache_instance.set(cache_key, response_json)
        return response_json
    except requests.exceptions.HTTPError as http_err:
        try:
            error_data = response.json()
            error_message = error_data.get("error", "Unknown API error")
            raise ImdbAPIError(f"HTTP error {response.status_code}: {error_message} (URL: {url})") from http_err
        except requests.exceptions.JSONDecodeError:
            raise ImdbAPIError(f"HTTP error {response.status_code}: {response.text} (URL: {url})") from http_err
    except requests.exceptions.ConnectionError as conn_err:
        raise ImdbAPIError(f"Connection error: {conn_err} (URL: {url})") from conn_err
    except requests.exceptions.Timeout as timeout_err:
        raise ImdbAPIError(f"Timeout error: {timeout_err} (URL: {url})") from timeout_err
    except requests.exceptions.RequestException as req_err:
        raise ImdbAPIError(f"An unexpected request error occurred: {req_err} (URL: {url})") from req_err


def search_titles(query: str, force_fetch: bool = False) -> List[Dict[str, Any]]:
    """
    Searches for titles using imdbapi.dev for a given query.
    """
    endpoint = f"/search/titles?query={requests.utils.quote(query)}"
    cache_key = query.lower()
    response_data = _make_imdb_api_request(endpoint, imdb_search_cache, cache_key, force_fetch)
    return response_data.get("titles", [])

def get_title_details(imdb_id: str, force_fetch: bool = False) -> Optional[Dict[str, Any]]:
    """
    Fetches full title details for a given IMDB ID.
    """
    endpoint = f"/titles/{imdb_id}"
    cache_key = f"details_{imdb_id}"
    response_data = _make_imdb_api_request(endpoint, imdb_search_cache, cache_key, force_fetch)
    return response_data.get("title", None)

def get_title_seasons(imdb_id: str, force_fetch: bool = False) -> Dict[str, Any]: # Return Dict[str, Any] as it has "seasons" key
    """
    Lists seasons for a given IMDB title ID.
    """
    endpoint = f"/titles/{imdb_id}/seasons"
    cache_key = f"seasons"
    response_data = _make_imdb_api_request(endpoint, imdb_seasons_cache, cache_key, force_fetch,
                                            imdb_id_for_show_cache=imdb_id, cache_suffix="seasons")
    return response_data # Return raw response, which contains "seasons" key

def get_season_episodes(imdb_id: str, season_number: int, force_fetch: bool = False) -> Dict[str, Any]: # Return Dict[str, Any] as it has "episodes" key
    """
    Lists episodes for a specific season of an IMDB title ID.
    """
    endpoint = f"/titles/{imdb_id}/episodes?season={season_number}"
    cache_key = f"s{season_number}_episodes"
    response_data = _make_imdb_api_request(endpoint, imdb_episodes_cache, cache_key, force_fetch,
                                            imdb_id_for_show_cache=imdb_id, cache_suffix=f"s{season_number}_episodes")
    return response_data # Return raw response, which contains "episodes" key