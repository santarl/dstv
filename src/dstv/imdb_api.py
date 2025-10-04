# src/dstv/imdb_api.py
import requests
import sys
import json
import subprocess
import time
import os
from typing import List, Dict, Any, Optional

from . import config
from .config import ConfigError
from . import rd_client # To re-use verbose mode and error handling concepts


class ImdbAPIError(Exception):
    """Custom exception for IMDB API errors."""
    pass

class ImdbCache:
    """Simple file-based cache for IMDB API responses."""
    def __init__(self):
        self.cache_file = config.get_imdb_api_cache_file_path()
        self.cache: Dict[str, Dict[str, Any]] = {} # {cache_key: {timestamp: float, data: List[Dict]}}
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

    def get(self, cache_key: str) -> Optional[List[Dict[str, Any]]]:
        entry = self.cache.get(cache_key)
        if entry:
            ttl = config.get_imdb_api_cache_ttl_seconds()
            if (time.time() - entry["timestamp"]) < ttl:
                print(f"Using cached IMDB API response for '{cache_key}'", file=sys.stderr)
                return entry["data"]
            else:
                print(f"Cached IMDB API response for '{cache_key}' expired.", file=sys.stderr)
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
                print("IMDB API cache cleared.", file=sys.stderr)
            except Exception as e:
                print(f"Error clearing IMDB API cache file: {e}", file=sys.stderr)
        else:
            print("IMDB API cache file does not exist, nothing to clear.", file=sys.stderr)

imdb_cache = ImdbCache() # Global cache instance


def search_titles(query: str, force_fetch: bool = False) -> List[Dict[str, Any]]:
    """
    Searches for titles using imdbapi.dev for a given query.
    Uses caching with a configurable TTL.
    """
    imdb_api_base_url = config.get_imdb_api_base_url()
    
    endpoint = f"/search/titles?query={requests.utils.quote(query)}" # URL-encode the query
    cache_key = query.lower() # Cache key is the lowercased query

    # Check cache first
    if not force_fetch:
        cached_titles = imdb_cache.get(cache_key)
        if cached_titles is not None:
            return cached_titles

    url = f"{imdb_api_base_url}{endpoint}"

    if rd_client._VERBOSE_MODE:
        print(f"\n--- IMDB API Request ---", file=sys.stderr)
        print(f"URL: {url}", file=sys.stderr)
        print(f"-------------------", file=sys.stderr)
    else:
        print(f"Fetching IMDB titles for '{query}' (force_fetch={force_fetch})...", file=sys.stderr)

    try:
        headers = {"accept": "application/json"} # Specify accept header as per example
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

        # imdbapi.dev returns a dictionary with a 'titles' key
        titles = response_json.get("titles", [])
        imdb_cache.set(cache_key, titles) # Cache the new response
        return titles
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