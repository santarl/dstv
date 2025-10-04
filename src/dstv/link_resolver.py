# src/dstv/link_resolver.py
import time
import re
import questionary
import sys
import json
import os
from typing import List, Dict, Any, Optional, Tuple

from . import config
from .config import ConfigError
from . import cli_utils
from . import link_actions_ui
from . import history_db
from . import rd_client
from . import stremio_api
from . import imdb_api
from . import theme # New import for CUSTOM_STYLE


# Regex patterns for identifying input types
MAGNET_PATTERN = re.compile(r"^magnet:\?xt=urn:btih:[a-zA-Z0-9]{40,}.*$")
URL_PATTERN = re.compile(r"^https?://.*$")
IMDB_ID_PATTERN = re.compile(r"^tt\d{7,8}$")
IMDB_SERIES_PATTERN = re.compile(r"^(tt\d{7,8})(?::(\d+))?(?::(\d+))?$")
GENERAL_TEXT_QUERY_PATTERN = re.compile(r"^[a-zA-Z0-9\s.-]+$")


def _handle_resolved_links(original_content: str, entry_type: str, final_direct_links: List[str]):
    """Handles the resolved direct links based on config or user interaction, and records history."""
    
    history_db.history_db.add_entry(entry_type, original_content, final_direct_links)

    if not final_direct_links:
        print(cli_utils.colorize_text("No final direct links found to process.", color='yellow'))
        return

    default_action = config.get_default_action()

    if default_action == "play":
        if len(final_direct_links) == 1:
            cli_utils.play_link(final_direct_links[0], blocking=True)
        else:
            cli_utils.play_all_links_as_playlist(final_direct_links)
    elif default_action == "download":
        if len(final_direct_links) == 1:
            cli_utils.download_link(final_direct_links[0])
        else:
            print(cli_utils.colorize_text("Default action 'download' for multiple links: Downloading all at once with multiple links as arguments.", color='blue'))
            cli_utils.download_all_links(final_direct_links)
    else:
        link_actions_ui.show_link_actions_menu(final_direct_links)


def _resolve_stremio_stream_to_direct_link(info_hash: str, file_idx: Optional[int] = None, expected_filename: Optional[str] = None) -> List[str]:
    """
    Resolves a Torrentio stream (infoHash + fileIdx) into a Real-Debrid direct download link.
    This involves adding the magnet, selecting the file, and then getting the direct link.
    """
    api_key = config.get_rd_api_key()

    magnet_link = f"magnet:?xt=urn:btih:{info_hash}"
    
    print(cli_utils.colorize_text("Adding magnet to Real-Debrid...", color='cyan'))
    try:
        torrent_add_response = rd_client.add_magnet_link(magnet_link)
        torrent_id = torrent_add_response.get("id")
        if not torrent_id:
            print(cli_utils.colorize_text(f"Failed to add magnet {info_hash}. Response: {torrent_add_response}", color='red', style='bright'), file=sys.stderr)
            return []
        
        print(cli_utils.colorize_text(f"Magnet added. Torrent ID: {torrent_id}. Waiting for files to be ready...", color='blue'))
        
        status = ""
        torrent_info: Optional[Dict[str, Any]] = None
        for _ in range(30):
            time.sleep(1)
            torrent_info = rd_client.get_torrent_info(torrent_id)
            status = torrent_info.get("status", "")
            sys.stderr.write(cli_utils.colorize_text(f"\rCurrent torrent status: {status} ", color='blue'))
            sys.stderr.flush()
            if status in ["waiting_files_selection", "downloaded", "error", "magnet_error", "too_small"]:
                sys.stderr.write("\r" + " " * 30 + "\r")
                sys.stderr.flush()
                break
        else:
            print(cli_utils.colorize_text(f"Torrent {torrent_id} did not reach ready status in time.", color='red', style='bright'), file=sys.stderr)
            return []

        if not torrent_info:
            print(cli_utils.colorize_text("Could not retrieve torrent info.", color='red', style='bright'), file=sys.stderr)
            return []
        
        if status == "error" or status == "magnet_error" or status == "too_small":
            print(cli_utils.colorize_text(f"Torrent processing failed on Real-Debrid with status: {status}. Details: {torrent_info.get('hash')}", color='red', style='bright'), file=sys.stderr)
            return []

        torrent_files = torrent_info.get("files", [])
        selected_rd_file_id: Optional[int] = None
        
        if not torrent_files:
            print(cli_utils.colorize_text(f"No files found for torrent {torrent_id}.", color='red', style='bright'), file=sys.stderr)
            rd_client.delete_torrent(torrent_id)
            return []

        if len(torrent_files) == 1:
            selected_rd_file_id = torrent_files[0]['id']
            print(cli_utils.colorize_text(f"Only one file available. Automatically selected ID {selected_rd_file_id}.", color='blue'))
        else:
            if expected_filename:
                normalized_expected_filename = cli_utils._get_filename_from_url(expected_filename)
                filename_matches = [f for f in torrent_files if cli_utils._get_filename_from_url(f.get('path', '')) == normalized_expected_filename]
                if len(filename_matches) == 1:
                    selected_rd_file_id = filename_matches[0]['id']
                    print(cli_utils.colorize_text(f"Matched by filename: '{normalized_expected_filename}'. Selected ID {selected_rd_file_id}.", color='blue'))
                elif len(filename_matches) > 1:
                    print(cli_utils.colorize_text(f"Warning: Multiple files match expected filename '{normalized_expected_filename}'. Prompting user.", color='yellow', style='bright'), file=sys.stderr)
                else:
                    print(cli_utils.colorize_text(f"Warning: No exact filename match found for '{normalized_expected_filename}'. Falling back to fileIdx or prompting.", color='yellow', style='bright'), file=sys.stderr)
            
            if selected_rd_file_id is None and file_idx is not None:
                matching_by_id_exact = [f for f in torrent_files if f.get('id') == file_idx]
                if len(matching_by_id_exact) == 1:
                    selected_rd_file_id = matching_by_id_exact[0]['id']
                    print(cli_utils.colorize_text(f"Matched by exact fileIdx {file_idx}. Selected ID {selected_rd_file_id}.", color='blue'))
                elif len(matching_by_id_exact) > 1:
                     print(cli_utils.colorize_text(f"Warning: Multiple files have ID {file_idx}. This is unusual. Prompting user.", color='yellow', style='bright'), file=sys.stderr)
                else:
                    if 0 <= file_idx < len(torrent_files):
                        selected_rd_file_id = torrent_files[file_idx]['id']
                        print(cli_utils.colorize_text(f"Matched by fileIdx {file_idx} as list index. Selected ID {selected_rd_file_id}.", color='blue'))
                    else:
                        print(cli_utils.colorize_text(f"Warning: fileIdx {file_idx} out of bounds for torrent files list. Prompting user.", color='yellow', style='bright'), file=sys.stderr)

            if selected_rd_file_id is None:
                print(cli_utils.colorize_text(f"Cannot automatically select the correct file for torrent {torrent_id}. Please select manually:", color='yellow', style='bright'), file=sys.stderr)
                file_choices = [
                    {"name": f"{f.get('path', 'Unknown Path')} ({f.get('bytes', 0)} bytes)", "value": f['id']}
                    for f in torrent_files
                ]
                selected_file_id_str = questionary.select(
                    "Select the correct file from the torrent:", # Removed colorize_text
                    choices=file_choices,
                    style=theme.CUSTOM_STYLE
                ).ask()
                if selected_file_id_str is None:
                    print(cli_utils.colorize_text("File selection cancelled. Deleting torrent.", color='yellow', style='bright'), file=sys.stderr)
                    rd_client.delete_torrent(torrent_id)
                    return []
                selected_rd_file_id = int(selected_file_id_str)


        if selected_rd_file_id is not None:
            print(cli_utils.colorize_text(f"Selecting Real-Debrid file ID {selected_rd_file_id} for torrent {torrent_id}...", color='blue'))
            rd_client.select_torrent_files(torrent_id, [selected_rd_file_id])
        else:
            print(cli_utils.colorize_text("Error: Failed to determine which file to select from Real-Debrid. Deleting torrent.", color='red', style='bright'), file=sys.stderr)
            rd_client.delete_torrent(torrent_id)
            return []
        
        print(cli_utils.colorize_text(f"Files selected (or default assumed). Waiting for torrent {torrent_id} to be downloaded/cached...", color='blue'))
        for _ in range(60):
            time.sleep(2)
            torrent_info = rd_client.get_torrent_info(torrent_id)
            status = torrent_info.get("status", "")
            sys.stderr.write(cli_utils.colorize_text(f"\rCurrent torrent status: {status} ", color='blue'))
            sys.stderr.flush()
            if status in ["downloaded"]:
                sys.stderr.write("\r" + " " * 30 + "\r")
                sys.stderr.flush()
                break
        else:
            print(cli_utils.colorize_text(f"Torrent {torrent_id} did not reach 'downloaded' status in time.", color='red', style='bright'), file=sys.stderr)
            print(cli_utils.colorize_text(f"Warning: Torrent status was '{status}' after polling, expected 'downloaded'. Attempting to fetch links anyway.", color='yellow', style='bright'), file=sys.stderr)
        
        intermediate_links = torrent_info.get("links", [])
        if not intermediate_links:
            print(cli_utils.colorize_text(f"Torrent {torrent_id} processed, but no intermediate links found.", color='red', style='bright'), file=sys.stderr)
            return []
        
        final_direct_links = []
        print(cli_utils.colorize_text("Fetching final direct download links from Real-Debrid...", color='cyan'))
        for i, link in enumerate(intermediate_links):
            sys.stdout.write(cli_utils.colorize_text(f"\r  Processing link {i+1}/{len(intermediate_links)}...", color='blue'))
            sys.stdout.flush()
            try:
                unrestrict_response = rd_client.unrestrict_link(link)
                direct_link = unrestrict_response.get("download")
                if direct_link:
                    final_direct_links.append(direct_link)
                else:
                    print(cli_utils.colorize_text(f"\nWarning: Failed to unrestrict link {link}. Response: {unrestrict_response}", color='yellow', style='bright'), file=sys.stderr)
            except rd_client.DebridAPIError as e:
                print(cli_utils.colorize_text(f"\nWarning: Error unrestricting link {link}: {e}", color='red', style='bright'), file=sys.stderr)
            except Exception as e:
                print(cli_utils.colorize_text(f"\nWarning: Unexpected error unrestricting link {link}: {e}", color='red', style='bright'), file=sys.stderr)
        sys.stdout.write("\r" + " " * 60 + "\r")
        sys.stdout.flush()
        print(cli_utils.colorize_text("Final direct link fetching complete.", color='green'))
        
        return final_direct_links

    except rd_client.DebridAPIError as e:
        print(cli_utils.colorize_text(f"Real-Debrid API error during stream resolution: {e}", color='red', style='bright'), file=sys.stderr)
        return []
    except Exception as e:
        print(cli_utils.colorize_text(f"An unexpected error occurred during stream resolution: {e}", color='red', style='bright'), file=sys.stderr)
        return []


def handle_stremio_search(imdb_id_for_history: str, selected_imdb_id: Optional[str] = None, selected_season: Optional[int] = None, selected_episode: Optional[int] = None):
    """
    Handles searching for streams via Torrentio for an IMDB ID,
    and presents them for unrestriction using interactive filtering.
    """
    imdb_id = selected_imdb_id
    season = selected_season
    episode = selected_episode

    if not imdb_id:
        match = IMDB_SERIES_PATTERN.match(imdb_id_for_history)
        if not match:
            print(cli_utils.colorize_text(f"Invalid IMDB ID format: {imdb_id_for_history}. Expected ttXXXXXXX or ttXXXXXXX:S:E.", color='red', style='bright'), file=sys.stderr)
            return
        
        imdb_id = match.group(1)
        season_str = match.group(2)
        episode_str = match.group(3)

        if season_str:
            season = int(season_str)
            if episode_str:
                episode = int(episode_str)

    media_type = "movie"
    if season is not None or episode is not None:
        media_type = "series"

    print(cli_utils.colorize_text(f"\n--- Searching Stremio/Torrentio for IMDB ID: {imdb_id} (Type: {media_type}"
          + (f", S:{season}" if season is not None else "")
          + (f", E:{episode}" if episode is not None else "") + ") ---", color='cyan'))
    try:
        while True:
            streams = stremio_api.get_stremio_streams(media_type, imdb_id, season, episode, force_fetch=False)

            if not streams:
                print(cli_utils.colorize_text("No streams found for this IMDB ID on Torrentio.", color='yellow'))
                _handle_resolved_links(imdb_id_for_history, "stremio", [])
                return

            # Sort streams by seeders (descending)
            streams.sort(key=lambda s: int(re.search(r'👤 (\d+)', s.get("title", "")).group(1)) if re.search(r'👤 (\d+)', s.get("title", "")) else 0, reverse=True)

            print(cli_utils.colorize_text(f"Found {len(streams)} streams. Use interactive filter to narrow down.", color='blue'))
            
            def stream_display_func(stream_item: Dict[str, Any]) -> str:
                title_lines = stream_item.get("title", "").split('\n')
                stream_name = stream_item.get("name", "Unknown").replace('Torrentio\n', '').replace('Torrentio ', '')
                main_title = title_lines[0].strip() if title_lines else ""
                filename_hint = stream_item.get("behaviorHints", {}).get("filename", "N/A")
                size_match = re.search(r'💾 ([\d\.]+\s*GB)', stream_item.get("title", ""))
                size = size_match.group(1) if size_match else "N/A"
                seeders_match = re.search(r'👤 (\d+)', stream_item.get("title", ""))
                seeders = seeders_match.group(1) if seeders_match else "N/A"
                    
                return f"[{stream_name}] {main_title} ({filename_hint}) [Size: {size}, Seeders: {seeders}]"
            
            special_controls = [
                {"name": "Force Fetch (Bypass Cache)", "value": "force_fetch_stremio"},
            ]

            if config.get_enable_stremio_cached_filter():
                special_controls.append({"name": "Filter by Real-Debrid Cached Status", "value": "filter_rd_cached"})


            selected_choice_value, current_filtered_streams_from_util = cli_utils._filter_and_select_items(
                streams,
                stream_display_func,
                "Select a stream:", # Removed colorize_text
                "stremio_results_per_page",
                "Stremio streams",
                additional_controls=special_controls,
                item_value_extractor=lambda s: s
            )

            if selected_choice_value == "back_control" or selected_choice_value is None:
                _handle_resolved_links(imdb_id_for_history, "stremio", [])
                return
            elif selected_choice_value == "force_fetch_stremio":
                print(cli_utils.colorize_text("Forcing fresh fetch from Torrentio...", color='yellow'), file=sys.stderr)
                streams = stremio_api.get_stremio_streams(media_type, imdb_id, season, episode, force_fetch=True)
                continue
            elif selected_choice_value == "filter_rd_cached":
                print(cli_utils.colorize_text(f"Checking Real-Debrid cache status for streams...", color='cyan'), file=sys.stderr)
                cached_streams_found = []
                streams_to_check = [s for s in current_filtered_streams_from_util if s.get("infoHash")]
                delay_seconds = config.get_stremio_cached_filter_delay_seconds()
                
                try:
                    total_hashes = len(streams_to_check)
                    for i, stream_item in enumerate(streams_to_check):
                        info_hash = stream_item.get("infoHash")
                        if not info_hash:
                            continue

                        sys.stderr.write(cli_utils.colorize_text(f"\r  Checking {i+1}/{total_hashes} ({total_hashes - (i+1)} left) - Found {len(cached_streams_found)} cached...", color='blue'))
                        sys.stderr.flush()

                        if rd_client.check_cached_magnet_status_one_by_one(info_hash, delay_seconds):
                            cached_streams_found.append(stream_item)
                        
                except KeyboardInterrupt:
                    print(cli_utils.colorize_text("\nCache check interrupted by user.", color='yellow', style='bright'), file=sys.stderr)
                    if cached_streams_found:
                        print(cli_utils.colorize_text(f"{len(cached_streams_found)} cached streams found so far.", color='yellow'), file=sys.stderr)
                    else:
                        print(cli_utils.colorize_text("No cached streams found before interruption.", color='yellow'), file=sys.stderr)
                finally:
                    sys.stderr.write("\r" + " " * 80 + "\r")
                    sys.stderr.flush()
                
                if not cached_streams_found:
                    print(cli_utils.colorize_text("No Real-Debrid cached streams found matching your criteria after check.", color='yellow'), file=sys.stderr)
                    if questionary.confirm("No cached streams found. Do you want to see all streams again?", style=theme.CUSTOM_STYLE).ask():
                        continue
                    else:
                        _handle_resolved_links(imdb_id_for_history, "stremio", [])
                        return

                print(cli_utils.colorize_text(f"Displaying {len(cached_streams_found)} cached streams.", color='blue'))
                selected_from_cached, _ = cli_utils._filter_and_select_items(
                    cached_streams_found,
                    stream_display_func,
                    "Select a CACHED stream:", # Removed colorize_text
                    "stremio_results_per_page",
                    "Cached Stremio streams",
                    additional_controls=special_controls
                )
                
                if selected_from_cached == "back_control" or selected_from_cached is None:
                    continue
                elif selected_from_cached == "force_fetch_stremio":
                    print(cli_utils.colorize_text("Forcing fresh fetch from Torrentio...", color='yellow'), file=sys.stderr)
                    streams = stremio_api.get_stremio_streams(media_type, imdb_id, season, episode, force_fetch=True)
                    continue
                elif isinstance(selected_from_cached, dict):
                    selected_stream = selected_from_cached
                    info_hash = selected_stream.get("infoHash")
                    file_idx = selected_stream.get("fileIdx")
                    stream_title_for_history = selected_stream.get("title", "").split('\n')[0].strip()
                    expected_filename = selected_stream.get("behaviorHints", {}).get("filename")
                    
                    if not info_hash:
                        print(cli_utils.colorize_text("Error: Selected stream is missing 'infoHash'. Cannot unrestrict.", color='red', style='bright'), file=sys.stderr)
                        _handle_resolved_links(imdb_id_for_history, "stremio", [])
                        return
                    
                    print(cli_utils.colorize_text(f"\nAttempting to resolve stream: {stream_title_for_history} (InfoHash: {info_hash[:10]}...)", color='cyan'))
                    resolved_links = _resolve_stremio_stream_to_direct_link(info_hash, file_idx, expected_filename)
                    _handle_resolved_links(f"Stremio: {imdb_id_for_history} -> {stream_title_for_history}", "stremio", resolved_links)
                    return
                else:
                    print(cli_utils.colorize_text(f"Unexpected selection from cached filter: {selected_from_cached}", color='red', style='bright'), file=sys.stderr)
                    continue

            elif isinstance(selected_choice_value, dict):
                selected_stream = selected_choice_value
                info_hash = selected_stream.get("infoHash")
                file_idx = selected_stream.get("fileIdx")
                stream_title_for_history = selected_stream.get("title", "").split('\n')[0].strip()
                expected_filename = selected_stream.get("behaviorHints", {}).get("filename")
                
                if not info_hash:
                    print(cli_utils.colorize_text("Error: Selected stream is missing 'infoHash'. Cannot unrestrict.", color='red', style='bright'), file=sys.stderr)
                    _handle_resolved_links(imdb_id_for_history, "stremio", [])
                    return
                
                print(cli_utils.colorize_text(f"\nAttempting to resolve stream: {stream_title_for_history} (InfoHash: {info_hash[:10]}...)", color='cyan'))
                resolved_links = _resolve_stremio_stream_to_direct_link(info_hash, file_idx, expected_filename)
                _handle_resolved_links(f"Stremio: {imdb_id_for_history} -> {stream_title_for_history}", "stremio", resolved_links)
                return
            else:
                print(cli_utils.colorize_text(f"Unexpected selection from filter: {selected_choice_value}", color='red', style='bright'), file=sys.stderr)
                continue


    except stremio_api.StremioAPIError as e:
        print(cli_utils.colorize_text(f"\nError fetching Stremio streams: {e}", color='red', style='bright'), file=sys.stderr)
        _handle_resolved_links(imdb_id_for_history, "stremio", [])
    except ConfigError as e:
        print(cli_utils.colorize_text(f"\nConfiguration error: {e}", color='red', style='bright'), file=sys.stderr)
        print(cli_utils.colorize_text("Please ensure your API key is correctly set before using search.", color='yellow', style='bright'), file=sys.stderr)
        _handle_resolved_links(imdb_id_for_history, "stremio", [])
    except Exception as e:
        print(cli_utils.colorize_text(f"\nAn unexpected error occurred during Stremio search: {e}", color='red', style='bright'), file=sys.stderr)
        _handle_resolved_links(imdb_id_for_history, "stremio", [])


def handle_magnet_link(magnet_link: str):
    """Processes a magnet link, including file selection for torrents."""
    print(cli_utils.colorize_text("Adding magnet to Real-Debrid...", color='cyan'))
    torrent_add_response = rd_client.add_magnet_link(magnet_link)
    torrent_id = torrent_add_response.get("id")
    if not torrent_id:
        print(cli_utils.colorize_text(f"Failed to add magnet link. Response:", color='red', style='bright'), torrent_add_response, file=sys.stderr)
        _handle_resolved_links(magnet_link, "magnet", [])
        return

    print(cli_utils.colorize_text(f"Magnet added. Torrent ID: {torrent_id}. Waiting for files to be ready...", color='blue'))

    status = ""
    torrent_info: Optional[Dict[str, Any]] = None
    for _ in range(30):
        time.sleep(1)
        try:
            torrent_info = rd_client.get_torrent_info(torrent_id)
            status = torrent_info.get("status", "")
            sys.stderr.write(cli_utils.colorize_text(f"\rCurrent torrent status: {status} ", color='blue'))
            sys.stderr.flush()
            if status in ["waiting_files_selection", "downloaded", "error", "magnet_error", "too_small"]:
                sys.stderr.write("\r" + " " * 30 + "\r")
                sys.stderr.flush()
                break
        except rd_client.DebridAPIError as e:
            print(cli_utils.colorize_text(f"Error fetching torrent info: {e}", color='red', style='bright'), file=sys.stderr)
            _handle_resolved_links(magnet_link, "magnet", [])
            return

    if not torrent_info:
        print(cli_utils.colorize_text("Could not retrieve torrent info after multiple attempts.", color='red', style='bright'), file=sys.stderr)
        _handle_resolved_links(magnet_link, "magnet", [])
        return

    if status == "waiting_files_selection":
        files = torrent_info.get("files", [])
        if not files:
            print(cli_utils.colorize_text("No files found in torrent or failed to retrieve file list.", color='red', style='bright'), file=sys.stderr)
            _handle_resolved_links(magnet_link, "magnet", [])
            return

        def torrent_file_display_func(file_item: Dict[str, Any]) -> str:
            return f"{file_item['path']} ({file_item['bytes']} bytes)"
        
        torrent_file_special_actions = [
            {"name": "Back", "value": "back_torrent_file_selection"}
        ]

        selected_file_value, _ = cli_utils._filter_and_select_items(
            files,
            torrent_file_display_func,
            "Select a file to download:", # Removed colorize_text
            "general_pagination_limit",
            "torrent files",
            additional_controls=torrent_file_special_actions,
            item_value_extractor=lambda f: str(f['id'])
        )

        if selected_file_value == "back_torrent_file_selection" or selected_file_value is None:
            print(cli_utils.colorize_text("Torrent file selection cancelled. Deleting torrent.", color='yellow', style='bright'), file=sys.stderr)
            rd_client.delete_torrent(torrent_id)
            _handle_resolved_links(magnet_link, "magnet", [])
            return
        
        selected_files_ids = [int(selected_file_value)]
        print(cli_utils.colorize_text(f"Selected files: {selected_files_ids}", color='blue'))

        print(cli_utils.colorize_text("Selecting files...", color='cyan'))
        rd_client.select_torrent_files(torrent_id, selected_files_ids)
        print(cli_utils.colorize_text("Files selected. Waiting for torrent to download/process...", color='blue'))

        for _ in range(60):
            time.sleep(2)
            try:
                torrent_info = rd_client.get_torrent_info(torrent_id)
                status = torrent_info.get("status", "")
                sys.stderr.write(cli_utils.colorize_text(f"\rCurrent torrent status: {status} ", color='blue'))
                sys.stderr.flush()
                if status == "downloaded":
                    sys.stderr.write("\r" + " " * 30 + "\r")
                    sys.stderr.flush()
                    break
            except rd_client.DebridAPIError as e:
                print(cli_utils.colorize_text(f"Error fetching torrent info during download check: {e}", color='red', style='bright'), file=sys.stderr)
                _handle_resolved_links(magnet_link, "magnet", [])
                return
        else:
            print(cli_utils.colorize_text("Torrent did not reach 'downloaded' status in time.", color='red', style='bright'), file=sys.stderr)
            _handle_resolved_links(magnet_link, "magnet", [])
            return

    if status == "downloaded":
        intermediate_links = torrent_info.get("links", [])
        if intermediate_links:
            print(cli_utils.colorize_text("\nFetching Direct Download Links...", color='cyan'))
            final_direct_links = []
            total_links = len(intermediate_links)
            for i, link in enumerate(intermediate_links):
                sys.stdout.write(cli_utils.colorize_text(f"\r  Processing link {i+1}/{total_links}...", color='blue'))
                sys.stdout.flush()
                try:
                    unrestrict_response = rd_client.unrestrict_link(link)
                    direct_link = unrestrict_response.get("download")
                    if direct_link:
                        final_direct_links.append(direct_link)
                    else:
                        print(cli_utils.colorize_text(f"\nWarning: Failed to unrestrict link {link}. Response: {unrestrict_response}", color='yellow', style='bright'), file=sys.stderr)
                except rd_client.DebridAPIError as e:
                    print(cli_utils.colorize_text(f"\nWarning: Error unrestricting link {link}: {e}", color='red', style='bright'), file=sys.stderr)
                except Exception as e:
                    print(cli_utils.colorize_text(f"\nWarning: Unexpected error unrestricting link {link}: {e}", color='red', style='bright'), file=sys.stderr)
            sys.stdout.write("\r" + " " * 60 + "\r")
            sys.stdout.flush()
            print(cli_utils.colorize_text("Final direct link fetching complete.", color='green'))
            
            _handle_resolved_links(magnet_link, "magnet", final_direct_links)
        else:
            print(cli_utils.colorize_text("Torrent processed, but no intermediate links found.", color='red', style='bright'), file=sys.stderr)
            _handle_resolved_links(magnet_link, "magnet", [])

    elif status == "error" or status == "magnet_error":
        print(cli_utils.colorize_text(f"Torrent processing failed with status: {status}", color='red', style='bright'), file=sys.stderr)
        if torrent_info.get("hash"):
            print(cli_utils.colorize_text(f"Error details: {torrent_info['hash']}", color='red'), file=sys.stderr)
        _handle_resolved_links(magnet_link, "magnet", [])
    else:
        print(cli_utils.colorize_text(f"Torrent finished with unexpected status: {status}", color='red', style='bright'), file=sys.stderr)
        _handle_resolved_links(magnet_link, "magnet", [])


def handle_url_link(url: str):
    """Processes a direct URL link."""
    print(cli_utils.colorize_text("Unrestricting link...", color='cyan'))
    unrestrict_response = rd_client.unrestrict_link(url)
    direct_link = unrestrict_response.get("download")
    if direct_link:
        print(cli_utils.colorize_text(f"\nDirect Link: {direct_link}", color='green'))
        _handle_resolved_links(url, "url", [direct_link])
    else:
        print(cli_utils.colorize_text(f"Failed to unrestrict link. Response:", color='red', style='bright'), unrestrict_response, file=sys.stderr)
        _handle_resolved_links(url, "url", [])

def handle_search():
    """Handles the search logic for URLs, Magnet Links, IMDB IDs, or general text queries."""
    print(cli_utils.colorize_text("\n--- Search ---", color='yellow', style='bold'))
    search_input_result = questionary.text(
        "Enter a URL, Magnet Link, IMDB ID (e.g., tt7660850), or Search Term:",
        style=theme.CUSTOM_STYLE # Use theme.CUSTOM_STYLE here
    ).ask()

    if not search_input_result:
        print(cli_utils.colorize_text("No input provided. Returning to main menu.", color='yellow'))
        return

    user_input = search_input_result.strip()
    
    try:
        if MAGNET_PATTERN.match(user_input):
            print(cli_utils.colorize_text(f"Detected Magnet Link: {user_input[:50]}...", color='blue'))
            handle_magnet_link(user_input)
        elif URL_PATTERN.match(user_input):
            print(cli_utils.colorize_text(f"Detected URL: {user_input}", color='blue'))
            handle_url_link(user_input)
        elif IMDB_ID_PATTERN.match(user_input) or IMDB_SERIES_PATTERN.match(user_input):
            print(cli_utils.colorize_text(f"Detected IMDB ID: {user_input}", color='blue'))
            imdb_id_base_match = IMDB_SERIES_PATTERN.match(user_input)
            imdb_id_for_flow = imdb_id_base_match.group(1) if imdb_id_base_match else user_input

            title_details = imdb_api.get_title_details(imdb_id_for_flow, force_fetch=False)
            if title_details and title_details.get("type") == "tvSeries":
                selected_imdb_id, selected_season, selected_episode = _get_stremio_search_params_from_imdb(imdb_id_for_flow, "tvSeries")
                if selected_imdb_id is None:
                    return
                handle_stremio_search(user_input, selected_imdb_id=selected_imdb_id, selected_season=selected_season, selected_episode=selected_episode)
            else:
                handle_stremio_search(user_input)
        elif GENERAL_TEXT_QUERY_PATTERN.match(user_input) and len(user_input) > 2:
            print(cli_utils.colorize_text(f"Detected general search term: '{user_input}'", color='blue'))
            handle_imdb_title_search(user_input)
        else:
            print(cli_utils.colorize_text("Invalid input. Please enter a valid URL, Magnet Link, IMDB ID (e.g., tt7660850), or a search term (min 3 characters).", color='red', style='bright'), file=sys.stderr)
    except (rd_client.DebridAPIError, stremio_api.StremioAPIError, imdb_api.ImdbAPIError) as e:
        print(cli_utils.colorize_text(f"\nAPI Error during search: {e}", color='red', style='bright'), file=sys.stderr)
    except ConfigError as e:
        print(cli_utils.colorize_text(f"\nConfiguration error: {e}", color='red', style='bright'), file=sys.stderr)
        print(cli_utils.colorize_text("Please ensure your API key is correctly set before using search.", color='yellow', style='bright'), file=sys.stderr)
    except Exception as e:
        print(cli_utils.colorize_text(f"\nAn unexpected error occurred during search: {e}", color='red', style='bright'), file=sys.stderr)


def handle_imdb_title_search(query: str):
    """
    Searches for titles on imdbapi.dev, presents results with interactive filtering,
    and allows user to select a title to then perform a Stremio search.
    """
    print(cli_utils.colorize_text(f"\n--- Searching IMDB for titles matching: '{query}' ---", color='cyan'))
    try:
        titles = imdb_api.search_titles(query, force_fetch=False)

        if not titles:
            print(cli_utils.colorize_text(f"No IMDB titles found for '{query}'.", color='yellow'))
            _handle_resolved_links(query, "search_term", [])
            return

        print(cli_utils.colorize_text(f"Found {len(titles)} titles. Use interactive filter to narrow down.", color='blue'))
        
        def title_display_func(title_item: Dict[str, Any]) -> str:
            primary_title = title_item.get("primaryTitle", "N/A")
            start_year = title_item.get("startYear", "N/A")
            end_year = title_item.get("endYear", "")
            title_type = title_item.get("type", "N/A")
            rating = title_item.get("rating", {}).get("aggregateRating", "N/A")
            vote_count = title_item.get("rating", {}).get("voteCount", "N/A")

            year_info = f"({start_year}-{end_year})" if end_year and end_year != start_year else f"({start_year})"
            rating_info = f"⭐ {rating} ({vote_count})" if rating != "N/A" and vote_count != "N/A" else ""
            return f"[{title_type.capitalize()}] {primary_title} {year_info} {rating_info} (IMDB: {title_item.get('id', 'N/A')})"
        
        special_controls_for_title_search = [
            {"name": "Force Fetch (Bypass Cache)", "value": "force_fetch_imdb"},
        ]

        selected_choice_value, _ = cli_utils._filter_and_select_items(
            titles,
            title_display_func,
            "Select a title:", # Removed colorize_text
            "imdb_api_results_per_page",
            "IMDB titles",
            additional_controls=special_controls_for_title_search,
            item_value_extractor=lambda t: t
        )

        if selected_choice_value == "back_control" or selected_choice_value is None:
            _handle_resolved_links(query, "search_term", [])
            return
        elif selected_choice_value == "force_fetch_imdb":
            print(cli_utils.colorize_text("Forcing fresh fetch from IMDB API...", color='yellow'), file=sys.stderr)
            handle_imdb_title_search(query)
            return 
        elif isinstance(selected_choice_value, dict):
            selected_title = selected_choice_value
            imdb_id = selected_title.get("id")
            title_type = selected_title.get("type")
            primary_title = selected_title.get("primaryTitle")
            
            if not imdb_id:
                print(cli_utils.colorize_text("Error: Selected title is missing IMDB ID. Cannot proceed.", color='red', style='bright'), file=sys.stderr)
                _handle_resolved_links(query, "search_term", [])
                return
            
            print(cli_utils.colorize_text(f"\nSelected IMDB ID: {imdb_id} for '{primary_title}'.", color='blue'))
            if title_type == "tvSeries":
                selected_imdb_id, selected_season, selected_episode = _get_stremio_search_params_from_imdb(imdb_id, title_type)
                if selected_imdb_id is None:
                    _handle_resolved_links(query, "search_term", [])
                    return
            else:
                selected_imdb_id, selected_season, selected_episode = imdb_id, None, None

            print(cli_utils.colorize_text("Now searching Stremio for selected parameters...", color='cyan'))
            _handle_resolved_links(f"IMDB API Search: {query} -> {primary_title}", "search_term", [])
            handle_stremio_search(f"Stremio: {selected_imdb_id}" + (f":{selected_season}" if selected_season is not None else "") + (f":{selected_episode}" if selected_episode is not None else ""), selected_imdb_id=selected_imdb_id, selected_season=selected_season, selected_episode=selected_episode)
            return


    except imdb_api.ImdbAPIError as e:
        print(cli_utils.colorize_text(f"\nError fetching IMDB titles: {e}", color='red', style='bright'), file=sys.stderr)
        _handle_resolved_links(query, "search_term", [])
    except Exception as e:
        print(cli_utils.colorize_text(f"\nAn unexpected error occurred during IMDB title search: {e}", color='red', style='bright'), file=sys.stderr)
        _handle_resolved_links(query, "search_term", [])


# HELPER FUNCTION FOR INTERACTIVE SEASON/EPISODE SELECTION
def _get_stremio_search_params_from_imdb(imdb_id: str, title_type: str) -> Tuple[Optional[str], Optional[int], Optional[int]]:
    """
    Interactive flow to determine season/episode for a TV series.
    Returns (imdb_id, season, episode) or (None, None, None) if cancelled.
    """
    selected_season_number: Optional[int] = None
    selected_episode_number: Optional[int] = None
    
    # Interactive Season Selection
    while True:
        seasons_response = imdb_api.get_title_seasons(imdb_id, force_fetch=False)
        seasons = seasons_response.get("seasons", []) if isinstance(seasons_response, dict) else []
        
        if not seasons:
            print(cli_utils.colorize_text(f"No seasons found for IMDB ID: {imdb_id}.", color='yellow'), file=sys.stderr)
            if questionary.confirm("No seasons found. Proceed to Stremio search without specific season/episode?", style=theme.CUSTOM_STYLE).ask():
                return imdb_id, None, None
            return None, None, None

        def season_display_func(season_item: Dict[str, Any]) -> str:
            season_num = season_item.get("season", "N/A")
            episode_count = season_item.get("episodeCount", 0)
            return f"Season {season_num} ({episode_count} episodes)"

        season_special_controls = [
            {"name": "Force Fetch Seasons (Bypass Cache)", "value": "force_fetch_seasons"},
            {"name": "Search ALL Seasons (no specific season/episode)", "value": "all_seasons_stremio_search"},
        ]

        selected_season_choice_value, _ = cli_utils._filter_and_select_items(
            seasons,
            season_display_func,
            f"Select a season for '{imdb_id}' or an action:", # Removed colorize_text
            "imdb_api_results_per_page",
            "seasons",
            additional_controls=season_special_controls,
            item_value_extractor=lambda s: int(s.get("season")) if s.get("season") is not None else None
        )

        if selected_season_choice_value == "back_control" or selected_season_choice_value is None:
            return None, None, None
        elif selected_season_choice_value == "force_fetch_seasons":
            print(cli_utils.colorize_text("Forcing fresh fetch for seasons...", color='yellow'), file=sys.stderr)
            imdb_api.get_title_seasons(imdb_id, force_fetch=True)
            continue
        elif selected_season_choice_value == "all_seasons_stremio_search":
            print(cli_utils.colorize_text("Proceeding to Stremio search for all seasons.", color='blue'), file=sys.stderr)
            return imdb_id, None, None
        else:
            selected_season_number = selected_season_choice_value
            break

    if selected_season_number is not None:
        # Interactive Episode Selection
        while True:
            episodes_response = imdb_api.get_season_episodes(imdb_id, selected_season_number, force_fetch=False)
            episodes = episodes_response.get("episodes", []) if isinstance(episodes_response, dict) else []
            
            if not episodes:
                print(cli_utils.colorize_text(f"No episodes found for IMDB ID: {imdb_id}, Season: {selected_season_number}.", color='yellow'), file=sys.stderr)
                if questionary.confirm("No episodes found. Proceed to Stremio search for this season without specific episode?", style=theme.CUSTOM_STYLE).ask():
                    return imdb_id, selected_season_number, None
                return None, None, None

            def episode_display_func(episode_item: Dict[str, Any]) -> str:
                episode_num = episode_item.get("episodeNumber", "N/A")
                title = episode_item.get("title", "N/A")
                return f"E{episode_num}: {title}"

            episode_special_controls = [
                {"name": "Force Fetch Episodes (Bypass Cache)", "value": "force_fetch_episodes"},
                {"name": "Search ALL Episodes in this Season", "value": "all_episodes_stremio_search"},
            ]

            selected_episode_choice_value, _ = cli_utils._filter_and_select_items(
                episodes,
                episode_display_func,
                f"Select an episode for S{selected_season_number} or an action:", # Removed colorize_text
                "imdb_api_results_per_page",
                f"episodes for S{selected_season_number}",
                additional_controls=episode_special_controls,
                item_value_extractor=lambda e: e.get("episodeNumber")
            )

            if selected_episode_choice_value == "back_control" or selected_episode_choice_value is None:
                return None, None, None
            elif selected_episode_choice_value == "force_fetch_episodes":
                print(cli_utils.colorize_text("Forcing fresh fetch for episodes...", color='yellow'), file=sys.stderr)
                imdb_api.get_season_episodes(imdb_id, selected_season_number, force_fetch=True)
                continue
            elif selected_episode_choice_value == "all_episodes_stremio_search":
                print(cli_utils.colorize_text(f"Proceeding to Stremio search for all episodes in S{selected_season_number}.", color='blue'), file=sys.stderr)
                return imdb_id, selected_season_number, None
            else:
                selected_episode_number = selected_episode_choice_value
                break
    
    return imdb_id, selected_season_number, selected_episode_number