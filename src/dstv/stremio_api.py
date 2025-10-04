# src/dstv/stremio_api.py
import requests
import sys
import subprocess
import json

from typing import List, Dict, Any, Optional
from . import config
from .config import ConfigError
from . import rd_client # To re-use verbose mode and error handling concepts


class StremioAPIError(Exception):
    """Custom exception for Stremio/Torrentio API errors."""
    pass

def get_stremio_streams(media_type: str, imdb_id: str, season: Optional[int] = None, episode: Optional[int] = None) -> List[Dict[str, Any]]:
    """
    Fetches streams from Torrentio for a given IMDB ID, optionally with season/episode.
    API Docs: https://github.com/Stremio/stremio-addon-sdk/blob/master/docs/api/responses/stream.md
    """
    torrentio_base_url = config.get_torrentio_base_url()
    
    # Torrentio expects /stream/{type}/{id}.json
    # For series, it's /stream/series/{imdb_id}:{season}:{episode}.json
    # For movie, it's /stream/movie/{imdb_id}.json
    
    if media_type == "series" and season is not None and episode is not None:
        endpoint = f"/stream/{media_type}/{imdb_id}:{season}:{episode}.json"
    elif media_type == "movie":
        endpoint = f"/stream/{media_type}/{imdb_id}.json"
    else:
        raise StremioAPIError(f"Invalid media type '{media_type}' or missing season/episode for series.")

    url = f"{torrentio_base_url}{endpoint}"

    # Re-using _make_request logic concept from rd_client for verbose output,
    # but Torrentio doesn't require API key or special headers.
    if rd_client._VERBOSE_MODE:
        print(f"\n--- Stremio API Request ---", file=sys.stderr)
        print(f"URL: {url}", file=sys.stderr)
        print(f"-------------------", file=sys.stderr)

    try:
        # Torrentio sometimes requires a user-agent to avoid being blocked.
        # Use the one from the example.
        headers = {"user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/88.0.4324.182 Safari/537.36"}
        response = requests.get(url, headers=headers)
        response.raise_for_status() # Raise HTTPError for bad responses (4xx or 5xx)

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

        # Torrentio returns a dictionary with a 'streams' key
        streams = response_json.get("streams", [])
        return streams
    except requests.exceptions.HTTPError as http_err:
        try:
            # Torrentio might return plain text errors or different JSON structure
            error_data = response.json()
            error_message = error_data.get("error", "Unknown API error")
            raise StremioAPIError(f"HTTP error {response.status_code}: {error_message} (URL: {url})") from http_err
        except requests.exceptions.JSONDecodeError:
            raise StremioAPIError(f"HTTP error {response.status_code}: {response.text} (URL: {url})") from http_err
    except requests.exceptions.ConnectionError as conn_err:
        raise StremioAPIError(f"Connection error: {conn_err} (URL: {url})") from conn_err
    except requests.exceptions.Timeout as timeout_err:
        raise StremioAPIError(f"Timeout error: {timeout_err} (URL: {url})") from timeout_err
    except requests.exceptions.RequestException as req_err:
        raise StremioAPIError(f"An unexpected request error occurred: {req_err} (URL: {url})") from req_err