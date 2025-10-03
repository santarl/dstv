# src/dstv/interactive_ui.py
import time
import re
import questionary
import subprocess # Added for executing player/downloader
import os # Added for path manipulation, especially for download filename
import sys # Used for stderr for warnings
from typing import List, Dict, Any, Optional

from . import config
from . import rd_client
from .config import ConfigError

# Regex patterns for identifying input types
MAGNET_PATTERN = re.compile(r"^magnet:\?xt=urn:btih:[a-zA-Z0-9]{40,}.*$")
URL_PATTERN = re.compile(r"^https?://.*$")

def _get_filename_from_url(url: str) -> str:
    """Attempts to extract a filename from a URL."""
    path = url.split('?', 1)[0] # Remove query parameters
    filename = os.path.basename(path)
    if not filename:
        return "downloaded_file" # Generic fallback
    # Clean up any potential URL encoding artifacts or unwanted characters
    return filename.replace('%20', ' ').replace('+', ' ')

def _execute_command(command: List[str], description: str):
    """Helper to execute an external command."""
    print(f"\nAttempting to {description} with command: {' '.join(command)}")
    try:
        # Using Popen to allow the CLI to return while player/downloader runs in background
        # For `mpv`, we typically want it to run detached.
        # For `aria2c` or `curl`, we might want to see its output or wait.
        # This simplified version just runs it. More advanced handling (e.g., waiting for downloads)
        # would require more complex Popen management or os.system() for simple detach.

        # For player, run detached if possible. For downloader, we usually want to see output.
        if description.startswith("play"):
            # Use subprocess.DEVNULL for stdout/stderr to detach gracefully
            # On Windows, creationflags=subprocess.DETACHED_PROCESS can be used
            # On POSIX, explicit double-fork or system-specific daemonizing might be needed.
            # For cross-platform simplicity, just detach I/O and let it run.
            subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             stdin=subprocess.DEVNULL, close_fds=True) # close_fds for non-windows
            print(f"{description.capitalize()} initiated. It might be running in the background.")
        else: # For download, we often want to see progress
            subprocess.run(command, check=True)
            print(f"{description.capitalize()} complete.")

    except FileNotFoundError:
        print(f"Error: {command[0]} not found. Please check your config.toml 'path' setting and ensure it's in your PATH.", file=sys.stderr)
    except subprocess.CalledProcessError as e:
        print(f"Error during {description}: Command failed with exit code {e.returncode}.", file=sys.stderr)
        if e.stdout: print(f"Stdout:\n{e.stdout.decode()}", file=sys.stderr)
        if e.stderr: print(f"Stderr:\n{e.stderr.decode()}", file=sys.stderr)
    except Exception as e:
        print(f"An unexpected error occurred during {description}: {e}", file=sys.stderr)


def play_link(link: str):
    """Plays a given direct link using the configured player."""
    player_settings = config.get_player_settings()
    player_path = player_settings["path"]
    player_args = player_settings["args"].split() if player_settings["args"] else []

    command = [player_path] + player_args + [link]
    _execute_command(command, "play link")

def download_link(link: str):
    """Downloads a given direct link using the configured downloader."""
    downloader_settings = config.get_downloader_settings()
    downloader_path = downloader_settings["path"]
    downloader_args = downloader_settings["args"].split() if downloader_settings["args"] else []
    default_downloader = downloader_settings["default"]

    filename = _get_filename_from_url(link)
    
    command: List[str] = [downloader_path]
    
    if default_downloader == "aria2c":
        command += downloader_args + [link]
        # aria2c can infer filename, or we can use --out=filename
        if "--out" not in downloader_args and "-o" not in downloader_args:
            command += [f"--out={filename}"]
    elif default_downloader == "curl":
        # curl requires -o for output filename
        command += downloader_args + [link]
        if "-o" not in downloader_args: # ensure -o is present, or add it
            command += ["-o", filename]
        elif "-o" in downloader_args and downloader_args.index("-o") == len(downloader_args) -1:
            # If -o is the last arg, it expects the filename next, so add it
            command += [filename]
    else:
        print(f"Error: Unsupported downloader '{default_downloader}'. Please check your config.toml.", file=sys.stderr)
        return

    _execute_command(command, f"download link to {filename}")


def _process_single_link_action(link: str):
    """Determines action for a single link based on default_action config."""
    default_action = config.get_default_action()
    if default_action == "play":
        play_link(link)
    elif default_action == "download":
        download_link(link)
    else: # "ask" or invalid default_action
        _ask_link_action(link)

def _ask_link_action(link: str):
    """Presents a choice menu for a single link."""
    choice = questionary.select(
        f"Action for: {link}",
        choices=[
            {"name": "Play", "value": "play"},
            {"name": "Download", "value": "download"},
            {"name": "Copy Link to Clipboard", "value": "copy"},
            {"name": "Back to Main Menu", "value": "back"}
        ]
    ).ask()

    if choice == "play":
        play_link(link)
    elif choice == "download":
        download_link(link)
    elif choice == "copy":
        try:
            # Basic cross-platform clipboard copy
            if sys.platform == "win32":
                subprocess.run(["clip"], input=link.encode('utf-8'), check=True)
            elif sys.platform == "darwin":
                subprocess.run(["pbcopy"], input=link.encode('utf-8'), check=True)
            else: # Linux/WSL, usually requires xclip or xsel
                try:
                    subprocess.run(["xclip", "-selection", "clipboard"], input=link.encode('utf-8'), check=True)
                except FileNotFoundError:
                    subprocess.run(["xsel", "--clipboard", "--input"], input=link.encode('utf-8'), check=True)
            print("Link copied to clipboard.")
        except FileNotFoundError:
            print("Clipboard tool not found (e.g., 'xclip' or 'xsel' on Linux). Link not copied.", file=sys.stderr)
        except Exception as e:
            print(f"Error copying link to clipboard: {e}", file=sys.stderr)
    elif choice == "back" or choice is None:
        pass # Return to calling menu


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
                if len(final_direct_links) == 1:
                    print(f"- {final_direct_links[0]}")
                    _process_single_link_action(final_direct_links[0])
                else:
                    link_choices = [
                        {"name": f"Play: {_get_filename_from_url(link)}", "value": f"play|{link}"} for link in final_direct_links
                    ] + [
                        {"name": f"Download: {_get_filename_from_url(link)}", "value": f"download|{link}"} for link in final_direct_links
                    ] + [
                        {"name": "Copy ALL Links to Clipboard", "value": "copy_all"},
                        {"name": "Back to Main Menu", "value": "back"}
                    ]
                    action = questionary.select(
                        "Multiple direct links found. Choose an action:",
                        choices=link_choices
                    ).ask()

                    if action == "copy_all":
                        all_links_str = "\n".join(final_direct_links)
                        try:
                            if sys.platform == "win32":
                                subprocess.run(["clip"], input=all_links_str.encode('utf-8'), check=True)
                            elif sys.platform == "darwin":
                                subprocess.run(["pbcopy"], input=all_links_str.encode('utf-8'), check=True)
                            else:
                                try:
                                    subprocess.run(["xclip", "-selection", "clipboard"], input=all_links_str.encode('utf-8'), check=True)
                                except FileNotFoundError:
                                    subprocess.run(["xsel", "--clipboard", "--input"], input=all_links_str.encode('utf-8'), check=True)
                            print("All links copied to clipboard.")
                        except FileNotFoundError:
                            print("Clipboard tool not found. Links not copied.", file=sys.stderr)
                        except Exception as e:
                            print(f"Error copying links to clipboard: {e}", file=sys.stderr)
                    elif action and "|" in action:
                        command_type, link = action.split("|", 1)
                        if command_type == "play":
                            play_link(link)
                        elif command_type == "download":
                            download_link(link)
                    # else: do nothing for 'back' or cancelled
            else:
                print("Torrent processed, but no final direct links could be generated.")
        else:
            print("Torrent processed, but no intermediate links found.")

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
        _process_single_link_action(direct_link)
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