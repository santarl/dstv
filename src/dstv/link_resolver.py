# src/dstv/link_resolver.py
import time
import re
import questionary
import sys
from typing import List, Dict, Any, Optional

from . import config
from . import rd_client
from .config import ConfigError
from . import cli_utils
from . import link_actions_ui
from . import history_db # New import


# Regex patterns for identifying input types
MAGNET_PATTERN = re.compile(r"^magnet:\?xt=urn:btih:[a-zA-Z0-9]{40,}.*$")
URL_PATTERN = re.compile(r"^https?://.*$")

def _handle_resolved_links(original_content: str, entry_type: str, final_direct_links: List[str]): # Added args
    """Handles the resolved direct links based on config or user interaction, and records history."""
    
    # Record history *before* action, so even if action fails, resolution is logged
    history_db.history_db.add_entry(entry_type, original_content, final_direct_links) # Record history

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


def handle_magnet_link(magnet_link: str):
    """Processes a magnet link, including file selection for torrents."""
    print("Adding magnet link...")
    torrent_add_response = rd_client.add_magnet_link(magnet_link)
    torrent_id = torrent_add_response.get("id")
    if not torrent_id:
        print("Failed to add magnet link. Response:", torrent_add_response)
        _handle_resolved_links(magnet_link, "magnet", []) # Record failure to resolve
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
            print(f"Current torrent status: {status}")
            if status in ["waiting_files_selection", "downloaded", "error", "magnet_error"]:
                break
        except rd_client.DebridAPIError as e:
            print(f"Error fetching torrent info: {e}", file=sys.stderr)
            _handle_resolved_links(magnet_link, "magnet", []) # Record failure to resolve
            return

    if not torrent_info:
        print("Could not retrieve torrent info after multiple attempts.")
        _handle_resolved_links(magnet_link, "magnet", []) # Record failure to resolve
        return

    if status == "waiting_files_selection":
        files = torrent_info.get("files", [])
        if not files:
            print("No files found in torrent or failed to retrieve file list.")
            _handle_resolved_links(magnet_link, "magnet", []) # Record failure to resolve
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
                print("Torrent file selection cancelled. Deleting torrent.")
                rd_client.delete_torrent(torrent_id)
                _handle_resolved_links(magnet_link, "magnet", []) # Record cancellation
                return
            if not selected_files_ids_str:
                print("No files selected. Deleting torrent.")
                rd_client.delete_torrent(torrent_id)
                _handle_resolved_links(magnet_link, "magnet", []) # Record cancellation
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
                print(f"Current torrent status: {status}")
                if status == "downloaded":
                    break
            except rd_client.DebridAPIError as e:
                print(f"Error fetching torrent info during download check: {e}", file=sys.stderr)
                _handle_resolved_links(magnet_link, "magnet", []) # Record failure to resolve
                return
        else:
            print("Torrent did not reach 'downloaded' status in time.")
            _handle_resolved_links(magnet_link, "magnet", []) # Record timeout failure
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
            print("Torrent processed, but no intermediate links found.")
            _handle_resolved_links(magnet_link, "magnet", []) # Record no links found

    elif status == "error" or status == "magnet_error":
        print(f"Torrent processing failed with status: {status}")
        if torrent_info.get("hash"):
            print(f"Error details: {torrent_info['hash']}")
        _handle_resolved_links(magnet_link, "magnet", []) # Record torrent processing error
    else:
        print(f"Torrent finished with unexpected status: {status}")
        _handle_resolved_links(magnet_link, "magnet", []) # Record unexpected status


def handle_url_link(url: str):
    """Processes a direct URL link."""
    print("Unrestricting link...")
    unrestrict_response = rd_client.unrestrict_link(url)
    direct_link = unrestrict_response.get("download")
    if direct_link:
        print(f"\nDirect Link: {direct_link}")
        _handle_resolved_links(url, "url", [direct_link]) # Record success
    else:
        print("Failed to unrestrict link. Response:", unrestrict_response)
        _handle_resolved_links(url, "url", []) # Record failure

def handle_search():
    """Handles the search logic for URLs or magnet links."""
    print("\n--- Search ---")
    search_input_result = questionary.text(
        "Enter a URL or a Magnet Link:",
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
        else:
            print("Invalid input. Please enter a valid URL or Magnet Link.")
            # No resolution, so no history entry for invalid input
    except rd_client.DebridAPIError as e:
        print(f"\nDebrid API Error during search: {e}")
        # If the error prevents resolution, history should capture failed attempt
        _handle_resolved_links(user_input, "url" if URL_PATTERN.match(user_input) else "magnet", [])
    except ConfigError as e:
        print(f"\nConfiguration error: {e}")
        print("Please ensure your API key is correctly set before using search.")
    except Exception as e:
        print(f"\nAn unexpected error occurred during search: {e}")
        _handle_resolved_links(user_input, "url" if URL_PATTERN.match(user_input) else "magnet", [])