# src/dstv/interactive_ui.py
import time
import re
import questionary
from typing import List, Dict, Any, Optional

from . import config
from . import rd_client
from .config import ConfigError

# Regex patterns for identifying input types
MAGNET_PATTERN = re.compile(r"^magnet:\?xt=urn:btih:[a-zA-Z0-9]{40,}.*$")
URL_PATTERN = re.compile(r"^https?://.*$")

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
        # API key is checked within rd_client methods and raises ConfigError if needed
        if MAGNET_PATTERN.match(user_input):
            print(f"Detected Magnet Link: {user_input[:50]}...")
            handle_magnet_link(user_input)
        elif URL_PATTERN.match(user_input):
            print(f"Detected URL: {user_input}")
            handle_url_link(user_input)
        else:
            print("Invalid input. Please enter a valid URL or Magnet Link.")
    except rd_client.DebridAPIError as e:
        print(f"\nDebrid API Error during search: {e}")
    except ConfigError as e:
        print(f"\nConfiguration error: {e}")
        print("Please ensure your API key is correctly set before using search.")
    except Exception as e:
        print(f"\nAn unexpected error occurred during search: {e}")


def handle_magnet_link(magnet_link: str):
    """Processes a magnet link, including file selection for torrents."""
    print("Adding magnet link...")
    torrent_add_response = rd_client.add_magnet_link(magnet_link)
    torrent_id = torrent_add_response.get("id")
    if not torrent_id:
        print("Failed to add magnet link. Response:", torrent_add_response)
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
            print(f"Error fetching torrent info: {e}")
            return

    if not torrent_info:
        print("Could not retrieve torrent info after multiple attempts.")
        return

    if status == "waiting_files_selection":
        files = torrent_info.get("files", [])
        if not files:
            print("No files found in torrent or failed to retrieve file list.")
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

            if not selected_files_ids_str:
                print("No files selected. Deleting torrent.")
                rd_client.delete_torrent(torrent_id)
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
                print(f"Error fetching torrent info during download check: {e}")
                return
        else:
            print("Torrent did not reach 'downloaded' status in time.")
            return

    if status == "downloaded":
        # --- START OF CHANGE ---
        intermediate_links = torrent_info.get("links", [])
        if intermediate_links:
            print("\nFetching Direct Download Links...")
            final_direct_links = []
            for link in intermediate_links:
                try:
                    unrestrict_response = rd_client.unrestrict_link(link)
                    direct_link = unrestrict_response.get("download")
                    if direct_link:
                        final_direct_links.append(direct_link)
                    else:
                        print(f"Warning: Failed to unrestrict link {link}. Response: {unrestrict_response}", file=sys.stderr)
                except rd_client.DebridAPIError as e:
                    print(f"Warning: Error unrestricting link {link}: {e}", file=sys.stderr)
                except Exception as e:
                    print(f"Warning: Unexpected error unrestricting link {link}: {e}", file=sys.stderr)
            
            if final_direct_links:
                print("\nDirect Download Links:")
                for link in final_direct_links:
                    print(f"- {link}")
            else:
                print("Torrent processed, but no final direct links could be generated.")
        else:
            print("Torrent processed, but no intermediate links found.")
        # --- END OF CHANGE ---

    elif status == "error" or status == "magnet_error":
        print(f"Torrent processing failed with status: {status}")
        if torrent_info.get("hash"):
            print(f"Error details: {torrent_info['hash']}")
    else:
        print(f"Torrent finished with unexpected status: {status}")

def handle_url_link(url: str):
    """Processes a direct URL link."""
    print("Unrestricting link...")
    unrestrict_response = rd_client.unrestrict_link(url)
    direct_link = unrestrict_response.get("download")
    if direct_link:
        print(f"\nDirect Link: {direct_link}")
    else:
        print("Failed to unrestrict link. Response:", unrestrict_response)

def handle_config_menu():
    """Stub for config menu."""
    print("\n--- Configuration (Coming Soon) ---")
    print("This section will allow you to view and modify settings.")
    time.sleep(2)

def interactive_main_menu():
    """Displays the main interactive menu."""
    while True:
        print("\n--- DSTV Main Menu ---")
        choice = questionary.select(
            "What would you like to do?",
            choices=[
                {"name": "Search/Add Link", "value": "search"},
                {"name": "Configuration", "value": "config"},
                {"name": "Exit DSTV", "value": "exit"}
            ],
        ).ask()

        if choice == "search":
            handle_search()
        elif choice == "config":
            handle_config_menu()
        elif choice == "exit" or choice is None:
            print("Exiting DSTV. Goodbye!")
            break
        else:
            print("Invalid choice, please try again.")

def ensure_api_key_configured():
    """
    Ensures the API key is configured, interactively prompting if needed.
    Returns True if API key is available, False otherwise.
    """
    try:
        api_key_status = config.get_rd_api_key()
        print("Debrid service API key loaded. (masked for display)")
        return True
    except ConfigError as e:
        if "API key is not configured or is a placeholder" in str(e):
            print(f"\n{e}")
            print(f"To set it automatically, please enter your API key now.")
            print(f"(You can get it from https://real-debrid.com/apitoken)")

            try:
                new_api_key = questionary.password("Enter Debrid Service API Key: ").ask()
                if not new_api_key:
                    print("API key cannot be empty. Exiting.")
                    return False

                config.save_rd_api_key(new_api_key)
                print("API key successfully saved and loaded.")
                return True
            except Exception as save_e:
                print(f"Failed to save API key: {save_e}. Please set it manually in {config.get_config_path()}")
                return False
        else:
            print(f"\nConfiguration error: {e}")
            return False
    except Exception as e:
        print(f"\nAn unexpected error occurred during API key setup: {e}")
        return False