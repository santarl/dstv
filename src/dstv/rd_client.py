# src/dstv/rd_client.py
import requests
import json
import subprocess
import os
import sys
import time # For delays in one-by-one check
from typing import Any, Dict, List, Optional, Union
from datetime import date
from .config import get_rd_api_key, ConfigError

BASE_URL = "https://api.real-debrid.com/rest/1.0"

class DebridAPIError(Exception):
    """Custom exception for Debrid API errors."""
    pass

_VERBOSE_MODE: bool = False
_JQ_AVAILABLE: Optional[bool] = None

def _check_jq_available() -> bool:
    """Checks if 'jq' command is available in the system PATH."""
    global _JQ_AVAILABLE
    if _JQ_AVAILABLE is None:
        _JQ_AVAILABLE = False
        for path in os.environ["PATH"].split(os.pathsep):
            if os.path.exists(os.path.join(path, "jq")) or \
               os.path.exists(os.path.join(path, "jq.exe")):
                _JQ_AVAILABLE = True
                break
    return _JQ_AVAILABLE

def set_verbose_mode(enable: bool):
    """Sets the global verbose mode flag."""
    global _VERBOSE_MODE
    _VERBOSE_MODE = enable
    if _VERBOSE_MODE:
        print(f"Verbose mode enabled. JQ available: {_check_jq_available()}", file=sys.stderr)


def _get_headers(api_key: str) -> Dict[str, str]:
    """Constructs the authorization headers."""
    return {"Authorization": f"Bearer {api_key}"}

def _make_request(
    method: str,
    endpoint: str,
    api_key: Optional[str] = None,
    params: Optional[Dict[str, Any]] = None,
    data: Optional[Dict[str, Any]] = None,
    json_payload: Optional[Dict[str, Any]] = None,
    auth_required: bool = True
) -> Any:
    """Helper to make authenticated requests to the Debrid service API."""
    url = f"{BASE_URL}{endpoint}"
    headers = {}
    if auth_required:
        if not api_key:
            raise ConfigError(
                "RD API key is not configured or is a placeholder. "
                "This endpoint requires authentication. "
                "Please set it in ~/.config/dstv/dstv.toml"
            )
        headers = _get_headers(api_key)

    if _VERBOSE_MODE:
        print(f"\n--- API Request ---", file=sys.stderr)
        print(f"Method: {method}", file=sys.stderr)
        print(f"URL: {url}", file=sys.stderr)
        if headers: print(f"Headers: {{'Authorization': 'Bearer ...'}}", file=sys.stderr)
        if params: print(f"Params: {params}", file=sys.stderr)
        if data: print(f"Data: {data}", file=sys.stderr)
        if json_payload: print(f"JSON Payload: {json_payload}", file=sys.stderr)
        print(f"-------------------", file=sys.stderr)

    try:
        response = requests.request(method, url, headers=headers, params=params, data=data, json=json_payload)
        
        if _VERBOSE_MODE:
            print(f"\n--- API Response (Status: {response.status_code}) ---", file=sys.stderr)
            try:
                response_json = response.json()
                if _check_jq_available():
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
            except requests.exceptions.JSONDecodeError:
                print(f"Response not JSON. Raw text: {response.text}", file=sys.stderr)
            print(f"-------------------", file=sys.stderr)

        response.raise_for_status()

        if response.status_code == 204:
            return None
        return response.json()
    except requests.exceptions.HTTPError as http_err:
        try:
            error_data = response.json()
            error_message = error_data.get("error", "Unknown API error")
            error_code = error_data.get("error_code")
            msg = f"HTTP error {response.status_code}: {error_message}"
            if error_code:
                msg += f" (Code: {error_code})"
            raise DebridAPIError(msg) from http_err
        except requests.exceptions.JSONDecodeError:
            raise DebridAPIError(f"HTTP error {response.status_code}: {response.text}") from http_err
    except requests.exceptions.ConnectionError as conn_err:
        raise DebridAPIError(f"Connection error: {conn_err}") from conn_err
    except requests.exceptions.Timeout as timeout_err:
        raise DebridAPIError(f"Timeout error: {timeout_err}") from timeout_err
    except requests.exceptions.RequestException as req_err:
        raise DebridAPIError(f"An unexpected request error occurred: {req_err}") from req_err

def check_magnets_instant_availability(info_hashes: List[str]) -> Dict[str, Any]: # Re-added and corrected
    """
    Checks instant availability for a list of magnet info hashes.
    API Docs: https://api.real-debrid.com/rest/1.0/torrents/instantAvailability
    """
    api_key = get_rd_api_key()
    
    if not info_hashes:
        return {}

    # The endpoint structure is indeed `/torrents/instantAvailability/{hash1}/{hash2}/...`
    # and returns a JSON dict mapping each hash to its availability.
    # Max hashes per request isn't explicitly documented but often around 100.
    # We'll rely on the caller to manage batching if needed, or requests to handle URL length.

    # URL-encode each hash to be safe, then join.
    encoded_hashes = [requests.utils.quote(h) for h in info_hashes]
    hashes_string = "/".join(encoded_hashes)
    endpoint = f"/torrents/instantAvailability/{hashes_string}"
    
    return _make_request("GET", endpoint, api_key=api_key)

# New function for checking cached status one by one (add, check, delete)
def check_cached_magnet_status_one_by_one(info_hash: str, delay_seconds: float) -> bool:
    """
    Checks if a single magnet info hash is cached on Real-Debrid by adding it,
    checking its status, and then immediately deleting it.
    Includes a delay to prevent rate limiting.
    """
    api_key = get_rd_api_key()
    magnet_link = f"magnet:?xt=urn:btih:{info_hash}"
    
    try:
        # 1. Add magnet
        add_response = add_magnet_link(magnet_link)
        torrent_id = add_response.get("id")
        if not torrent_id:
            print(f"Warning: Failed to add magnet {info_hash} for cache check. Response: {add_response}", file=sys.stderr)
            return False
        
        # Add a small delay after adding, before checking info
        time.sleep(delay_seconds)

        # 2. Check info immediately
        torrent_info = get_torrent_info(torrent_id)
        is_cached = False
        if torrent_info:
            # If status is "downloaded" and it happened very quickly, it implies cached.
            # Or, if 'links' are immediately available, it's cached.
            # For simplicity, we check if 'links' are present right after adding.
            # A more robust check might involve parsing 'status'
            if torrent_info.get("status") == "downloaded" and torrent_info.get("links"):
                is_cached = True
            # Sometimes status is 'waiting_files_selection' even if cached, if multiple files.
            # But if 'links' exist immediately, it's cached.
            # The API response for instantAvailability usually includes the files that are cached.
            # For now, let's simplify and rely on 'downloaded' status + links.
            # Or, more directly, RD's addMagnet response itself can sometimes indicate
            # if it's immediately "instant". But that's not explicitly in the addMagnet response structure.
            # So we have to check torrent_info.
            
            # Torrentio/RD behavior: If it's cached, you'll see a quick "downloaded" status
            # or links immediately available in torrent_info.
            # A more precise check for "instant availability" (per what Real-Debrid does internally)
            # is if the `files` within the torrent_info are marked as `instant`.
            
            # Let's consider a file cached if its info is there and a reasonable time has passed.
            # A more direct cached check from torrent_info is if any of its files
            # (matching expected fileIdx) have direct links.
            
            # The simpler truth for `instantAvailability` endpoint is that if the hash is present in its response
            # and has `cached: 1`, then it's cached.
            # Since this function is one-by-one, it's about if the specific torrent `torrent_id` is cached.
            # The _make_request for torrent_info would indicate 'downloaded' status.
            if torrent_info.get("status") == "downloaded" and torrent_info.get("links"):
                is_cached = True
        
        # 3. Delete magnet
        delete_torrent(torrent_id)
        return is_cached

    except DebridAPIError as e:
        print(f"Warning: RD API error checking cache for {info_hash}: {e}", file=sys.stderr)
        return False
    except Exception as e:
        print(f"Warning: Unexpected error checking cache for {info_hash}: {e}", file=sys.stderr)
        return False

# ... (rest of the rd_client methods) ...
def disable_access_token() -> None:
    api_key = get_rd_api_key()
    return _make_request("GET", "/disable_access_token", api_key=api_key)

def get_server_time() -> str:
    return _make_request("GET", "/time", auth_required=False)

def get_server_time_iso() -> str:
    return _make_request("GET", "/time/iso", auth_required=False)

def get_user_info() -> Dict[str, Any]:
    api_key = get_rd_api_key()
    return _make_request("GET", "/user", api_key=api_key)

def check_link(link: str, password: Optional[str] = None) -> Dict[str, Any]:
    data = {"link": link}
    if password:
        data["password"] = password
    return _make_request("POST", "/unrestrict/check", data=data, auth_required=False)

def unrestrict_link(link: str, password: Optional[str] = None, remote: Optional[int] = None) -> Dict[str, Any]:
    api_key = get_rd_api_key()
    data = {"link": link}
    if password:
        data["password"] = password
    if remote is not None:
        data["remote"] = remote
    return _make_request("POST", "/unrestrict/link", api_key=api_key, data=data)

def unrestrict_folder(link: str) -> List[Dict[str, Any]]:
    api_key = get_rd_api_key()
    data = {"link": link}
    return _make_request("POST", "/unrestrict/folder", api_key=api_key, data=data)

def decrypt_container_file(file_content: bytes) -> List[Dict[str, Any]]:
    api_key = get_rd_api_key()
    return _make_request("PUT", "/unrestrict/containerFile", api_key=api_key, data=file_content,
                         headers={"Content-Type": "application/octet-stream"})

def decrypt_container_link(link: str) -> List[Dict[str, Any]]:
    api_key = get_rd_api_key()
    data = {"link": link}
    return _make_request("POST", "/unrestrict/containerLink", api_key=api_key, data=data)


def get_traffic_info() -> Dict[str, Any]:
    api_key = get_rd_api_key()
    return _make_request("GET", "/traffic", api_key=api_key)

def get_traffic_details(start_date: Optional[date] = None, end_date: Optional[date] = None) -> Dict[str, Any]:
    api_key = get_rd_api_key()
    params = {}
    if start_date:
        params["start"] = start_date.strftime("%Y-%m-%d")
    if end_date:
        params["end"] = end_date.strftime("%Y-%m-%d")
    return _make_request("GET", "/traffic/details", api_key=api_key, params=params)


def get_transcoding_links(file_id: str) -> Dict[str, Any]:
    api_key = get_rd_api_key()
    return _make_request("GET", f"/streaming/transcode/{file_id}", api_key=api_key)

def get_media_info(file_id: str) -> Dict[str, Any]:
    api_key = get_rd_api_key()
    return _make_request("GET", f"/streaming/mediaInfos/{file_id}", api_key=api_key)


def get_downloads_list(offset: Optional[int] = None, page: Optional[int] = None, limit: Optional[int] = None) -> List[Dict[str, Any]]:
    api_key = get_rd_api_key()
    params = {}
    if offset is not None:
        params["offset"] = offset
    if page is not None:
        params["page"] = page
    if limit is not None:
        params["limit"] = limit
    return _make_request("GET", "/downloads", api_key=api_key, params=params)

def delete_download(download_id: str) -> None:
    api_key = get_rd_api_key()
    return _make_request("DELETE", f"/downloads/delete/{download_id}", api_key=api_key)


def get_torrents_list(offset: Optional[int] = None, page: Optional[int] = None, limit: Optional[int] = None, filter_status: Optional[str] = None) -> List[Dict[str, Any]]:
    api_key = get_rd_api_key()
    params = {}
    if offset is not None:
        params["offset"] = offset
    if page is not None:
        params["page"] = page
    if limit is not None:
        params["limit"] = limit
    if filter_status:
        params["filter"] = filter_status
    return _make_request("GET", "/torrents", api_key=api_key, params=params)

def get_torrent_info(torrent_id: str) -> Dict[str, Any]:
    api_key = get_rd_api_key()
    return _make_request("GET", f"/torrents/info/{torrent_id}", api_key=api_key)

def get_active_torrents_count() -> Dict[str, int]:
    api_key = get_rd_api_key()
    return _make_request("GET", "/torrents/activeCount", api_key=api_key)

def get_available_hosts() -> List[Dict[str, Any]]:
    api_key = get_rd_api_key()
    return _make_request("GET", "/torrents/availableHosts", api_key=api_key)

def add_torrent_file(torrent_file_content: bytes, host: Optional[str] = None) -> Dict[str, str]:
    api_key = get_rd_api_key()
    params = {}
    if host:
        params["host"] = host
    return _make_request("PUT", "/torrents/addTorrent", api_key=api_key, params=params, data=torrent_file_content,
                         headers={"Content-Type": "application/x-bittorrent"})

def add_magnet_link(magnet_link: str, host: Optional[str] = None) -> Dict[str, str]:
    api_key = get_rd_api_key()
    data = {"magnet": magnet_link}
    if host:
        data["host"] = host
    return _make_request("POST", "/torrents/addMagnet", api_key=api_key, data=data)

def select_torrent_files(torrent_id: str, files: Union[str, List[int]]) -> None:
    api_key = get_rd_api_key()
    if isinstance(files, list):
        files_param = ",".join(map(str, files))
    else:
        files_param = files
    data = {"files": files_param}
    return _make_request("POST", f"/torrents/selectFiles/{torrent_id}", api_key=api_key, data=data)

def delete_torrent(torrent_id: str) -> None:
    api_key = get_rd_api_key()
    return _make_request("DELETE", f"/torrents/delete/{torrent_id}", api_key=api_key)


def get_supported_hosts() -> Dict[str, Any]:
    return _make_request("GET", "/hosts", auth_required=False)

def get_hosts_status() -> Dict[str, Any]:
    return _make_request("GET", "/hosts/status", auth_required=False)

def get_supported_regex() -> List[str]:
    return _make_request("GET", "/hosts/regex", auth_required=False)

def get_supported_folder_regex() -> List[str]:
    return _make_request("GET", "/hosts/regexFolder", auth_required=False)

def get_supported_domains() -> List[str]:
    return _make_request("GET", "/hosts/domains", auth_required=False)


def get_settings() -> Dict[str, Any]:
    api_key = get_rd_api_key()
    return _make_request("GET", "/settings", api_key=api_key)

def update_setting(setting_name: str, setting_value: str) -> None:
    api_key = get_rd_api_key()
    data = {"setting_name": setting_name, "setting_value": setting_value}
    return _make_request("POST", "/settings/update", api_key=api_key, data=data)

def convert_fidelity_points() -> None:
    api_key = get_rd_api_key()
    return _make_request("POST", "/settings/convertPoints", api_key=api_key)

def change_password_email() -> None:
    api_key = get_rd_api_key()
    return _make_request("POST", "/settings/changePassword", api_key=api_key)

def upload_avatar_image(image_file_content: bytes) -> None:
    api_key = get_rd_api_key()
    return _make_request("PUT", "/settings/avatarFile", api_key=api_key, data=image_file_content,
                         headers={"Content-Type": "image/*"})

def reset_user_avatar() -> None:
    api_key = get_rd_api_key()
    return _make_request("DELETE", "/settings/avatarDelete", api_key=api_key)