# src/dstv/link_resolver.py
import time
import re
import questionary
import sys
import json # For pretty printing stream info (verbose mode)
from typing import List, Dict, Any, Optional

from . import config
from .config import ConfigError
from . import cli_utils
from . import link_actions_ui
from . import history_db
from . import rd_client
from . import stremio_api


# Regex patterns for identifying input types
MAGNET_PATTERN = re.compile(r"^magnet:\?xt=urn:btih:[a-zA-Z0-9]{40,}.*$")
URL_PATTERN = re.compile(r"^https?://.*$")
IMDB_PATTERN = re.compile(r"^tt\d{7,8}$")
# Stremio series/episode format: ttXXXXX:S:E or ttXXXXX:S (season only)
IMDB_SERIES_PATTERN = re.compile(r"^(tt\d{7,8})(?::(\d+))?(?::(\d+))?$")


def _handle_resolved_links(original_content: str, entry_type: str, final_direct_links: List[str]):
    """Handles the resolved direct links based on config or user interaction, and records history."""
    
    history_db.history_db.add_entry(entry_type, original_content, final_direct_links)

    if not final_direct_links:
        print("No final direct links found to process.")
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
            print("Default action 'download' for multiple links: Downloading all at once with multiple links as arguments.")
            cli_utils.download_all_links(final_direct_links)
    else:
        link_actions_ui.show_link_actions_menu(final_direct_links)


def _resolve_stremio_stream_to_direct_link(info_hash: str, file_idx: Optional[int] = None) -> List[str]:
    """
    Resolves a Torrentio stream (infoHash + fileIdx) into a Real-Debrid direct download link.
    This involves adding the magnet, selecting the file, and then getting the direct link.
    """
    api_key = config.get_rd_api_key() # Will raise ConfigError if not set

    magnet_link = f"magnet:?xt=urn:btih:{info_hash}"
    
    print("Adding magnet to Real-Debrid...")
    try:
        torrent_add_response = rd_client.add_magnet_link(magnet_link)
        torrent_id = torrent_add_response.get("id")
        if not torrent_id:
            print(f"Failed to add magnet {info_hash}. Response: {torrent_add_response}", file=sys.stderr)
            return []
        
        print(f"Magnet added. Torrent ID: {torrent_id}. Waiting for files to be ready...")
        
        # Poll for torrent info until status is ready for file selection or download
        status = ""
        torrent_info: Optional[Dict[str, Any]] = None
        for _ in range(30): # Poll for up to 30 seconds
            time.sleep(1)
            torrent_info = rd_client.get_torrent_info(torrent_id)
            status = torrent_info.get("status", "")
            sys.stderr.write(f"\rCurrent torrent status: {status} ") # Use sys.stderr.write for progress
            sys.stderr.flush()
            if status in ["waiting_files_selection", "downloaded", "error", "magnet_error"]:
                sys.stderr.write("\r" + " " * 30 + "\r") # Clear status line
                sys.stderr.flush()
                break
        else:
            print(f"Torrent {torrent_id} did not reach ready status in time.", file=sys.stderr)
            return []

        if not torrent_info:
            print("Could not retrieve torrent info.", file=sys.stderr)
            return []
        
        if status == "error" or status == "magnet_error":
            print(f"Torrent processing failed on Real-Debrid with status: {status}. Details: {torrent_info.get('hash')}", file=sys.stderr)
            return []

        if file_idx is not None:
            print(f"Selecting file index {file_idx} for torrent {torrent_id}...")
            rd_client.select_torrent_files(torrent_id, [file_idx])
        else:
            # This case might happen if Stremio response doesn't give a specific file_idx
            # but rather a direct link which needs unrestrict. Handle this by just proceeding
            # and hoping RD selected the correct file, or by adding more interactive selection.
            # For specific Stremio streams, file_idx *should* be present.
            print(f"Warning: No fileIdx provided by Stremio, proceeding without explicit file selection.", file=sys.stderr)
            
        print(f"Files selected (or default assumed). Waiting for torrent {torrent_id} to be downloaded/cached...")
        # Poll again until status is 'downloaded' and links are available
        for _ in range(60): # Poll for up to 60 seconds
            time.sleep(2)
            torrent_info = rd_client.get_torrent_info(torrent_id)
            status = torrent_info.get("status", "")
            sys.stderr.write(f"\rCurrent torrent status: {status} ") # Use sys.stderr.write for progress
            sys.stderr.flush()
            if status == "downloaded":
                sys.stderr.write("\r" + " " * 30 + "\r") # Clear status line
                sys.stderr.flush()
                break
        else:
            print(f"Torrent {torrent_id} did not reach 'downloaded' status in time.", file=sys.stderr)
            return []
        
        # Now, get the direct links
        intermediate_links = torrent_info.get("links", [])
        if not intermediate_links:
            print(f"Torrent {torrent_id} downloaded, but no intermediate links found.", file=sys.stderr)
            return []
        
        final_direct_links = []
        print("Fetching final direct download links from Real-Debrid...")
        for i, link in enumerate(intermediate_links):
            sys.stdout.write(f"\r  Unrestricting intermediate link {i+1}/{len(intermediate_links)}...")
            sys.stdout.flush()
            try:
                unrestrict_response = rd_client.unrestrict_link(link)
                direct_link = unrestrict_response.get("download")
                if direct_link:
                    final_direct_links.append(direct_link)
                else:
                    print(f"\nWarning: Failed to unrestrict link {link}. Response: {unrestrict_response}", file=sys.stderr)
            except rd_client.DebridAPIError as e:
                print(f"\nWarning: Error unrestricting link {link}: {e}", file=sys.stderr)
            except Exception as e:
                print(f"\nWarning: Unexpected error unrestricting link {link}: {e}", file=sys.stderr)
        sys.stdout.write("\r" + " " * 60 + "\r") # Clear progress line
        sys.stdout.flush()
        print("Final direct link fetching complete.")
        
        return final_direct_links

    except rd_client.DebridAPIError as e:
        print(f"Real-Debrid API error during stream resolution: {e}", file=sys.stderr)
        return []
    except Exception as e:
        print(f"An unexpected error occurred during stream resolution: {e}", file=sys.stderr)
        return []


def handle_stremio_search(imdb_id_raw: str):
    """
    Handles searching for streams via Torrentio for an IMDB ID,
    and presents them for unrestriction.
    """
    match = IMDB_SERIES_PATTERN.match(imdb_id_raw)
    if not match:
        print(f"Invalid IMDB ID format: {imdb_id_raw}. Expected ttXXXXXXX or ttXXXXXXX:S:E.", file=sys.stderr)
        return
    
    imdb_id = match.group(1)
    season_str = match.group(2)
    episode_str = match.group(3)

    media_type = "movie"
    season = None
    episode = None

    if season_str:
        media_type = "series"
        season = int(season_str)
        if episode_str:
            episode = int(episode_str)
        # else: If only season is provided, it's a season search. Torrentio often returns
        # episode-specific streams even for season-level queries, so we proceed.

    print(f"\n--- Searching Stremio/Torrentio for IMDB ID: {imdb_id} (Type: {media_type}"
          + (f", S:{season}" if season is not None else "")
          + (f", E:{episode}" if episode is not None else "") + ") ---")
    try:
        streams = stremio_api.get_stremio_streams(media_type, imdb_id, season, episode)

        if not streams:
            print("No streams found for this IMDB ID on Torrentio.")
            _handle_resolved_links(imdb_id_raw, "stremio", [])
            return

        print(f"Found {len(streams)} streams.")
        
        streams_per_page = config.get_stremio_results_per_page()
        current_page = 0
        
        while True:
            start_idx = current_page * streams_per_page
            end_idx = start_idx + streams_per_page
            
            page_streams = streams[start_idx:end_idx]
            
            if not page_streams and current_page > 0:
                print("No more streams on this page. Going back to previous page if available.", file=sys.stderr)
                current_page = max(0, current_page - 1)
                continue

            if not page_streams: # If no streams at all after initial search
                print("No streams available to display.", file=sys.stderr)
                break # Exit loop if no streams
                
            stream_choices = []
            for i, stream in enumerate(page_streams):
                # Extract useful info for display
                title_lines = stream.get("title", "").split('\n')
                stream_name = stream.get("name", "Unknown").replace('Torrentio\n', '').replace('Torrentio ', '') # Clean up name
                main_title = title_lines[0].strip() if title_lines else ""
                filename = stream.get("behaviorHints", {}).get("filename", "N/A")
                size_match = re.search(r'💾 ([\d\.]+\s*GB)', stream.get("title", ""))
                size = size_match.group(1) if size_match else "N/A"
                seeders_match = re.search(r'👤 (\d+)', stream.get("title", ""))
                seeders = seeders_match.group(1) if seeders_match else "N/A"

                display_text = f"[{stream_name}] {main_title} ({filename}) [Size: {size}, Seeders: {seeders}]"
                stream_choices.append({"name": display_text, "value": stream})
            
            # Add pagination controls
            pagination_controls = []
            if current_page > 0:
                pagination_controls.append({"name": "< Previous Page", "value": "prev_page"})
            if end_idx < len(streams):
                pagination_controls.append({"name": "Next Page >", "value": "next_page"})
            
            # Combined choices for selection and navigation
            combined_choices = stream_choices[:]
            if pagination_controls:
                combined_choices.append(questionary.Separator(f"--- Page {current_page + 1}/{len(streams)//streams_per_page + (1 if len(streams)%streams_per_page > 0 else 0)} ---"))
                combined_choices.extend(pagination_controls)
            else:
                 combined_choices.append(questionary.Separator(f"--- Page {current_page + 1} ---")) # Single page indicator

            combined_choices.append({"name": "Back to Search Input", "value": "back"})

            selected_stream_choice = questionary.select(
                "Select a stream to unrestrict or navigate pages:",
                choices=combined_choices
            ).ask()

            if selected_stream_choice == "back" or selected_stream_choice is None:
                _handle_resolved_links(imdb_id_raw, "stremio", []) # Record cancellation/exit
                return
            elif selected_stream_choice == "next_page":
                current_page += 1
                continue
            elif selected_stream_choice == "prev_page":
                current_page = max(0, current_page - 1)
                continue
            else: # A stream was selected (it's the stream dict itself)
                selected_stream = selected_stream_choice
                info_hash = selected_stream.get("infoHash")
                file_idx = selected_stream.get("fileIdx")
                stream_title_for_history = selected_stream.get("title", "").split('\n')[0].strip() # Use main title
                
                if not info_hash:
                    print("Error: Selected stream is missing 'infoHash'. Cannot unrestrict.", file=sys.stderr)
                    _handle_resolved_links(imdb_id_raw, "stremio", []) # Record failure
                    continue
                
                print(f"\nAttempting to resolve stream: {stream_title_for_history} (InfoHash: {info_hash[:10]}...)")
                resolved_links = _resolve_stremio_stream_to_direct_link(info_hash, file_idx)
                _handle_resolved_links(f"Stremio: {imdb_id_raw} -> {stream_title_for_history}", "stremio", resolved_links)
                return # After unrestrict and action, go back to search input (or main menu)


    except stremio_api.StremioAPIError as e:
        print(f"\nError fetching Stremio streams: {e}", file=sys.stderr)
        _handle_resolved_links(imdb_id_raw, "stremio", []) # Record API failure
    except ConfigError as e:
        print(f"\nConfiguration error: {e}", file=sys.stderr)
        print("Please ensure your API key is correctly set before using Stremio search.", file=sys.stderr)
        _handle_resolved_links(imdb_id_raw, "stremio", []) # Record config error
    except Exception as e:
        print(f"\nAn unexpected error occurred during Stremio search: {e}", file=sys.stderr)
        _handle_resolved_links(imdb_id_raw, "stremio", []) # Record unexpected failure


def handle_magnet_link(magnet_link: str):
    """Processes a magnet link, including file selection for torrents."""
    print("Adding magnet link...")
    torrent_add_response = rd_client.add_magnet_link(magnet_link)
    torrent_id = torrent_add_response.get("id")
    if not torrent_id:
        print("Failed to add magnet link. Response:", torrent_add_response, file=sys.stderr)
        _handle_resolved_links(magnet_link, "magnet", [])
        return

    print(f"Magnet added. Torrent ID: {torrent_id}")

    status = ""
    torrent_info: Optional[Dict[str, Any]] = None
    print("Waiting for torrent info and files to be processed (this may take a moment)...")
    for _ in range(30):
        time.sleep(1)
        try:
            torrent_info = rd_client.get_torrent_info(torrent_id)
            status = torrent_info.get("status", "")
            sys.stderr.write(f"\rCurrent torrent status: {status} ") # Use sys.stderr.write for progress
            sys.stderr.flush()
            if status in ["waiting_files_selection", "downloaded", "error", "magnet_error"]:
                sys.stderr.write("\r" + " " * 30 + "\r") # Clear status line
                sys.stderr.flush()
                break
        except rd_client.DebridAPIError as e:
            print(f"Error fetching torrent info: {e}", file=sys.stderr)
            _handle_resolved_links(magnet_link, "magnet", [])
            return

    if not torrent_info:
        print("Could not retrieve torrent info after multiple attempts.", file=sys.stderr)
        _handle_resolved_links(magnet_link, "magnet", [])
        return

    if status == "waiting_files_selection":
        files = torrent_info.get("files", [])
        if not files:
            print("No files found in torrent or failed to retrieve file list.", file=sys.stderr)
            _handle_resolved_links(magnet_link, "magnet", [])
            return

        file_choices_for_questionary = [
            {"name": f"{f['path']} ({f['bytes']} bytes)", "value": str(f['id'])}
            for f in files
        ]

        if len(file_choices_for_questionary) > 1:
            selected_files_ids_str = questionary.checkbox(
                "Select Files to Download:",
                choices=file_choices_for_questionary,
            ).ask()

            if selected_files_ids_str is None:
                print("Torrent file selection cancelled. Deleting torrent.", file=sys.stderr)
                rd_client.delete_torrent(torrent_id)
                _handle_resolved_links(magnet_link, "magnet", [])
                return
            if not selected_files_ids_str:
                print("No files selected. Deleting torrent.", file=sys.stderr)
                rd_client.delete_torrent(torrent_id)
                _handle_resolved_links(magnet_link, "magnet", [])
                return
            selected_files_ids = [int(file_id) for file_id in selected_files_ids_str]
            print(f"Selected files: {selected_files_ids}")
        else:
            print("Only one file available, automatically selecting it.")
            selected_files_ids = [int(file_choices_for_questionary[0]['value'])]


        print("Selecting files...")
        rd_client.select_torrent_files(torrent_id, selected_files_ids)
        print("Files selected. Waiting for torrent to download/process...")

        for _ in range(60):
            time.sleep(2)
            try:
                torrent_info = rd_client.get_torrent_info(torrent_id)
                status = torrent_info.get("status", "")
                sys.stderr.write(f"\rCurrent torrent status: {status} ") # Use sys.stderr.write for progress
                sys.stderr.flush()
                if status == "downloaded":
                    sys.stderr.write("\r" + " " * 30 + "\r") # Clear status line
                    sys.stderr.flush()
                    break
            except rd_client.DebridAPIError as e:
                print(f"Error fetching torrent info during download check: {e}", file=sys.stderr)
                _handle_resolved_links(magnet_link, "magnet", [])
                return
        else:
            print("Torrent did not reach 'downloaded' status in time.", file=sys.stderr)
            _handle_resolved_links(magnet_link, "magnet", [])
            return

    if status == "downloaded":
        intermediate_links = torrent_info.get("links", [])
        if intermediate_links:
            print("\nFetching Direct Download Links...")
            final_direct_links = []
            total_links = len(intermediate_links)
            for i, link in enumerate(intermediate_links):
                sys.stdout.write(f"\r  Processing link {i+1}/{total_links}...")
                sys.stdout.flush()
                try:
                    unrestrict_response = rd_client.unrestrict_link(link)
                    direct_link = unrestrict_response.get("download")
                    if direct_link:
                        final_direct_links.append(direct_link)
                    else:
                        print(f"\nWarning: Failed to unrestrict link {link}. Response: {unrestrict_response}", file=sys.stderr)
                except rd_client.DebridAPIError as e:
                    print(f"\nWarning: Error unrestricting link {link}: {e}", file=sys.stderr)
                except Exception as e:
                    print(f"\nWarning: Unexpected error unrestricting link {link}: {e}", file=sys.stderr)
            sys.stdout.write("\r" + " " * 40 + "\r")
            sys.stdout.flush()
            print("Direct link fetching complete.")
            
            _handle_resolved_links(magnet_link, "magnet", final_direct_links)
        else:
            print("Torrent processed, but no intermediate links found.", file=sys.stderr)
            _handle_resolved_links(magnet_link, "magnet", [])

    elif status == "error" or status == "magnet_error":
        print(f"Torrent processing failed with status: {status}", file=sys.stderr)
        if torrent_info.get("hash"):
            print(f"Error details: {torrent_info['hash']}", file=sys.stderr)
        _handle_resolved_links(magnet_link, "magnet", [])
    else:
        print(f"Torrent finished with unexpected status: {status}", file=sys.stderr)
        _handle_resolved_links(magnet_link, "magnet", [])


def handle_url_link(url: str):
    """Processes a direct URL link."""
    print("Unrestricting link...")
    unrestrict_response = rd_client.unrestrict_link(url)
    direct_link = unrestrict_response.get("download")
    if direct_link:
        print(f"\nDirect Link: {direct_link}")
        _handle_resolved_links(url, "url", [direct_link])
    else:
        print("Failed to unrestrict link. Response:", unrestrict_response, file=sys.stderr)
        _handle_resolved_links(url, "url", [])

def handle_search():
    """Handles the search logic for URLs, Magnet Links, or IMDB IDs."""
    print("\n--- Search ---")
    search_input_result = questionary.text(
        "Enter a URL, Magnet Link, or IMDB ID (e.g., tt1254207 or tt1254207:S:E):",
    ).ask()

    if not search_input_result:
        print("No input provided. Returning to main menu.")
        return

    user_input = search_input_result.strip()
    
    try:
        if MAGNET_PATTERN.match(user_input):
            print(f"Detected Magnet Link: {user_input[:50]}...")
            handle_magnet_link(user_input)
        elif URL_PATTERN.match(user_input):
            print(f"Detected URL: {user_input}")
            handle_url_link(user_input)
        elif IMDB_PATTERN.match(user_input) or IMDB_SERIES_PATTERN.match(user_input):
            print(f"Detected IMDB ID: {user_input}")
            handle_stremio_search(user_input)
        else:
            print("Invalid input. Please enter a valid URL, Magnet Link, or IMDB ID.", file=sys.stderr)
    except (rd_client.DebridAPIError, stremio_api.StremioAPIError) as e:
        print(f"\nAPI Error during search: {e}", file=sys.stderr)
        entry_type = "url"
        if IMDB_PATTERN.match(user_input) or IMDB_SERIES_PATTERN.match(user_input):
            entry_type = "stremio"
        elif MAGNET_PATTERN.match(user_input):
            entry_type = "magnet"
        _handle_resolved_links(user_input, entry_type, [])
    except ConfigError as e:
        print(f"\nConfiguration error: {e}", file=sys.stderr)
        print("Please ensure your API key is correctly set before using search.", file=sys.stderr)
    except Exception as e:
        print(f"\nAn unexpected error occurred during search: {e}", file=sys.stderr)
        entry_type = "url"
        if IMDB_PATTERN.match(user_input) or IMDB_SERIES_PATTERN.match(user_input):
            entry_type = "stremio"
        elif MAGNET_PATTERN.match(user_input):
            entry_type = "magnet"
        _handle_resolved_links(user_input, entry_type, [])