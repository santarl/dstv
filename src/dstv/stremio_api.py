# src/dstv/stremio_api.py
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


class StremioAPIError(Exception):
    """Custom exception for Stremio/Torrentio API errors."""
    pass

class StremioCache:
    """Simple file-based cache for Stremio API responses."""
    def __init__(self):
        self.cache_file = config.get_stremio_cache_file_path()
        self.cache: Dict[str, Dict[str, Any]] = {}
        self._load_cache()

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
                print(f"Error reading Stremio cache file {self.cache_file}: {e}. Cache might be corrupted.", file=sys.stderr)
                self.cache = {}
            except Exception as e:
                print(f"An unexpected error occurred loading Stremio cache: {e}", file=sys.stderr)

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
            print(f"Error saving Stremio cache file {self.cache_file}: {e}", file=sys.stderr)

    def get(self, cache_key: str) -> Optional[List[Dict[str, Any]]]:
        entry = self.cache.get(cache_key)
        if entry:
            ttl = config.get_stremio_cache_ttl_seconds()
            if (time.time() - entry["timestamp"]) < ttl:
                print(f"Using cached Stremio response for '{cache_key}' from {self.cache_file.name}", file=sys.stderr)
                return entry["data"]
            else:
                print(f"Cached Stremio response for '{cache_key}' from {self.cache_file.name} expired.", file=sys.stderr)
                del self.cache[cache_key]
                self._save_cache()
        return None

    def set(self, cache_key: str, data: List[Dict[str, Any]]):
        self.cache[cache_key] = {"timestamp": time.time(), "data": data}
        self._save_cache()

    def clear(self):
        self.cache = {}
        if self.cache_file.exists():
            try:
                os.remove(self.cache_file)
                print(f"Stremio cache cleared: {self.cache_file.name}", file=sys.stderr)
            except Exception as e:
                print(f"Error clearing Stremio cache file: {e}", file=sys.stderr)
        else:
            print(f"Stremio cache file {self.cache_file.name} does not exist, nothing to clear.", file=sys.stderr)

stremio_cache = StremioCache()

# Define retry parameters
MAX_RETRIES = 3
RETRY_DELAY_SECONDS = 2 # Initial delay


def get_stremio_streams(media_type: str, imdb_id: str, season: Optional[int] = None, episode: Optional[int] = None, force_fetch: bool = False) -> List[Dict[str, Any]]:
    """
    Fetches streams from Torrentio for a given IMDB ID, optionally with season/episode.
    Uses caching with a configurable TTL and includes a retry mechanism.
    """
    torrentio_base_url = config.get_torrentio_base_url()
    
    if media_type == "series" and season is not None and episode is not None:
        endpoint = f"/stream/{media_type}/{imdb_id}:{season}:{episode}.json"
        cache_key = f"{imdb_id}:{season}:{episode}"
    elif media_type == "movie":
        endpoint = f"/stream/{media_type}/{imdb_id}.json"
        cache_key = imdb_id
    elif media_type == "series" and season is not None:
        endpoint = f"/stream/{media_type}/{imdb_id}:{season}.json"
        cache_key = f"{imdb_id}:{season}"
    elif media_type == "series":
         endpoint = f"/stream/{media_type}/{imdb_id}.json"
         cache_key = imdb_id
    else:
        raise StremioAPIError(f"Invalid media type '{media_type}' or missing season/episode for series.")

    if not force_fetch:
        cached_streams = stremio_cache.get(cache_key)
        if cached_streams is not None:
            return cached_streams

    url = f"{torrentio_base_url}{endpoint}"
    headers = {"user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/88.0.4324.182 Safari/537.36"}

    # --- RETRY MECHANISM START ---
    retries = 0
    while retries < MAX_RETRIES:
        try:
            if rd_client._VERBOSE_MODE:
                print(f"\n--- Stremio API Request (Attempt {retries + 1}/{MAX_RETRIES}) ---", file=sys.stderr)
                print(f"URL: {url}", file=sys.stderr)
                print(f"Headers: {headers}", file=sys.stderr)
                print(f"-------------------", file=sys.stderr)
            else:
                print(f"Fetching Stremio streams for {cache_key} (force_fetch={force_fetch}, attempt {retries + 1}/{MAX_RETRIES})...", file=sys.stderr)

            response = requests.get(url, headers=headers, timeout=10) # Added timeout
            response.raise_for_status() # This will raise HTTPError for 4xx/5xx responses

            response_json = response.json()

            if rd_client._VERBOSE_MODE:
                print(f"\n--- Stremio API Response (Status: {response.status_code}) ---", file=sys.stderr)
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

            streams = response_json.get("streams", [])
            stremio_cache.set(cache_key, streams)
            return streams

        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as e:
            retries += 1
            print(f"Connection error/timeout (attempt {retries}/{MAX_RETRIES}): {e}", file=sys.stderr)
            if retries < MAX_RETRIES:
                delay = RETRY_DELAY_SECONDS * (2 ** (retries - 1)) # Exponential backoff
                print(f"Retrying in {delay} seconds...", file=sys.stderr)
                time.sleep(delay)
            else:
                raise StremioAPIError(f"Failed to connect to Stremio API after {MAX_RETRIES} attempts. Last error: {e}") from e
        
        except requests.exceptions.HTTPError as http_err:
            # For HTTP errors (4xx/5xx), usually retrying isn't helpful unless it's a transient 5xx
            # For Torrentio, 404 might mean no streams, not a transient error.
            # If a specific HTTP error (e.g., 429 Too Many Requests) warrants retry, add specific logic.
            # For now, treat all HTTP errors as non-retryable for Stremio streams.
            try:
                error_data = response.json()
                error_message = error_data.get("error", "Unknown API error")
                raise StremioAPIError(f"HTTP error {response.status_code}: {error_message} (URL: {url})") from http_err
            except requests.exceptions.JSONDecodeError:
                raise StremioAPIError(f"HTTP error {response.status_code}: {response.text} (URL: {url})") from http_err
        
        except requests.exceptions.RequestException as req_err:
            raise StremioAPIError(f"An unexpected request error occurred: {req_err} (URL: {url})") from req_err
    # --- RETRY MECHANISM END ---
    return [] # Should not be reached if exceptions are raised correctly