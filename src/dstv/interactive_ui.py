# src/dstv/interactive_ui.py
import time
import re
import questionary
import subprocess
import os
import sys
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

def _execute_command(command: List[str], description: str, blocking: bool = False):
    """Helper to execute an external command."""
    print(f"\nAttempting to {description} with command: {' '.join(command)}")
    try:
        if blocking:
            subprocess.run(command, check=True) # Blocks until command finishes
            print(f"{description.capitalize()} complete.")
        else: # Non-blocking for play actions, previously using Popen
            subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             stdin=subprocess.DEVNULL, close_fds=True, start_new_session=True)
            print(f"{description.capitalize()} initiated. It might be running in the background.")

    except FileNotFoundError:
        print(f"Error: {command[0]} not found. Please check your config.toml 'path' setting and ensure it's in your PATH.", file=sys.stderr)
    except subprocess.CalledProcessError as e:
        print(f"Error during {description}: Command failed with exit code {e.returncode}.", file=sys.stderr)
        if e.stdout: print(f"Stdout:\n{e.stdout.decode()}", file=sys.stderr)
        if e.stderr: print(f"Stderr:\n{e.stderr.decode()}", file=sys.stderr)
    except Exception as e:
        print(f"An unexpected error occurred during {description}: {e}", file=sys.stderr)


def play_link(link: str, blocking: bool = True):
    """Plays a given direct link using the configured player."""
    player_settings = config.get_player_settings()
    player_path = player_settings["path"]
    player_args = player_settings["args"].split() if player_settings["args"] else []

    command = [player_path] + player_args + [link]
    _execute_command(command, "play link", blocking=blocking)

def play_all_links(links: List[str]):
    """Plays all given direct links sequentially, blocking between each."""
    for i, link in enumerate(links):
        print(f"\n--- Playing link {i+1}/{len(links)} ---")
        play_link(link, blocking=True)


def download_link(link: str):
    """Downloads a single direct link using the configured downloader."""
    downloader_settings = config.get_downloader_settings()
    downloader_path = downloader_settings["path"]
    downloader_args = downloader_settings["args"].split() if downloader_settings["args"] else []
    default_downloader = downloader_settings["default"]

    filename = _get_filename_from_url(link)
    
    command: List[str] = [downloader_path]
    
    if default_downloader == "aria2c":
        command += downloader_args + [link]
        if "--out" not in downloader_args and "-o" not in downloader_args:
            command += [f"--out={filename}"]
    elif default_downloader == "curl":
        command += downloader_args + [link]
        if "-o" not in downloader_args:
            command += ["-o", filename]
        elif "-o" in downloader_args and downloader_args.index("-o") == len(downloader_args) -1:
            command += [filename]
    else:
        print(f"Error: Unsupported downloader '{default_downloader}'. Please check your config.toml.", file=sys.stderr)
        return

    _execute_command(command, f"download link to {filename}", blocking=True)

def download_all_links(links: List[str]):
    """Downloads all given direct links in a single command if possible, otherwise sequentially."""
    downloader_settings = config.get_downloader_settings()
    downloader_path = downloader_settings["path"]
    downloader_args = downloader_settings["args"].split() if downloader_settings["args"] else []
    default_downloader = downloader_settings["default"]

    command: List[str] = [downloader_path]

    if default_downloader == "aria2c":
        command += downloader_args + links # aria2c takes multiple URLs directly
    elif default_downloader == "curl":
        command += downloader_args
        if "-o" not in downloader_args and "-O" not in downloader_args:
            command.append("-O") # Save with remote filename for all
        command += links
    else:
        print(f"Error: Unsupported downloader '{default_downloader}'. Please check your config.toml.", file=sys.stderr)
        return

    _execute_command(command, f"download {len(links)} links", blocking=True)


def _copy_link_to_clipboard(link: str):
    """Copies a single link to the system clipboard."""
    try:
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

def _copy_multiple_links_to_clipboard(links: List[str]):
    """Copies multiple links (each on a new line) to the system clipboard."""
    all_links_str = "\n".join(links)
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
        print(f"{len(links)} links copied to clipboard.")
    except FileNotFoundError:
        print("Clipboard tool not found. Links not copied.", file=sys.stderr)
    except Exception as e:
        print(f"Error copying links to clipboard: {e}", file=sys.stderr)

# --- New Menu Functions ---

def _post_play_action_menu(links: List[str], current_index: int) -> str:
    """
    Menu shown after a single file finishes playing.
    Returns 'next', 'previous', 'back_to_play_menu', 'back_to_main_menu', or 'exit_app'.
    """
    choices = []
    if current_index < len(links) - 1:
        choices.append({"name": "Play Next File", "value": "next"})
    if current_index > 0:
        choices.append({"name": "Play Previous File", "value": "previous"})
    
    choices.extend([
        {"name": "Return to Play Menu", "value": "back_to_play_menu"},
        {"name": "Return to Main Menu", "value": "back_to_main_menu"},
        {"name": "Exit DSTV", "value": "exit_app"}
    ])

    action = questionary.select(
        f"Finished playing: {_get_filename_from_url(links[current_index])}. What next?",
        choices=choices
    ).ask()
    return action if action is not None else "back_to_play_menu" # Default to returning to menu if cancelled


def _show_play_menu(links: List[str]):
    """Menu for playing individual or all links."""
    player_settings = config.get_player_settings()
    after_play_action = player_settings["after_play_action"]

    # Loop to manage continuous play/menu options
    current_index = 0
    while True:
        choices = [
            {"name": f"Play: {_get_filename_from_url(link)}", "value": str(i)} for i, link in enumerate(links)
        ]
        if len(links) > 1:
            choices.append({"name": "Play ALL", "value": "play_all"})
        choices.append({"name": "Back", "value": "back"})

        # Pre-select the current index if returning from after_play_action menu
        initial_choice = str(current_index) if current_index < len(links) else "back"

        choice_value = questionary.select(
            "Select a link to play:",
            choices=choices,
            default=initial_choice
        ).ask()

        if choice_value == "play_all":
            play_all_links(links) # Call the new play_all_links function
            return # Exit menu after playing all (after all players finish)
        elif choice_value == "back" or choice_value is None:
            return # Exit menu
        else: # Individual link selected (value is index as string)
            current_index = int(choice_value)
            play_link(links[current_index], blocking=True) # Ensure individual play blocks

            # After playing, check after_play_action
            if len(links) == 1: # For a single link, always ask to go back/exit etc.
                action = _post_play_action_menu(links, current_index)
                if action == "back_to_main_menu":
                    return "exit_to_main" # Signal to exit play menu
                elif action == "exit_app":
                    sys.exit(0) # Terminate app
            elif after_play_action == "play_next":
                if current_index < len(links) - 1:
                    current_index += 1 # Auto-advance
                    # Loop will continue and play the next one
                else:
                    print("No more files to play. Returning to Play Menu.")
                    current_index = 0 # Reset for next session
                    # Loop will continue and re-show play menu at start
            else: # after_play_action == "ask"
                action = _post_play_action_menu(links, current_index)
                if action == "next":
                    if current_index < len(links) - 1:
                        current_index += 1
                    else:
                        print("No more files to play. Returning to Play Menu.")
                        current_index = 0
                elif action == "previous":
                    if current_index > 0:
                        current_index -= 1
                    else:
                        print("Already at the first file. Returning to Play Menu.")
                elif action == "back_to_main_menu":
                    return "exit_to_main"
                elif action == "exit_app":
                    sys.exit(0)
                elif action == "back_to_play_menu":
                    pass # Loop will re-show play menu with current_index selected


def _show_download_menu(links: List[str]):
    """Menu for downloading individual or all links."""
    choices = [
        {"name": f"Download: {_get_filename_from_url(link)}", "value": link} for link in links
    ]
    if len(links) > 1:
        choices.append({"name": "Download ALL", "value": "download_all"})
    choices.append({"name": "Back", "value": "back"})

    while True:
        choice = questionary.select(
            "Select a link to download:",
            choices=choices
        ).ask()

        if choice == "download_all":
            download_all_links(links)
            return
        elif choice == "back" or choice is None:
            return
        else:
            download_link(choice)


def _show_copy_menu(links: List[str]):
    """Menu for copying individual or all links."""
    choices = [
        {"name": f"Copy: {_get_filename_from_url(link)}", "value": link} for link in links
    ]
    if len(links) > 1:
        choices.append({"name": "Copy ALL", "value": "copy_all"})
    choices.append({"name": "Back", "value": "back"})

    while True:
        choice = questionary.select(
            "Select a link to copy:",
            choices=choices
        ).ask()

        if choice == "copy_all":
            _copy_multiple_links_to_clipboard(links)
            return
        elif choice == "back" or choice is None:
            return
        else:
            _copy_link_to_clipboard(choice)


def _show_link_actions_menu(links: List[str]):
    """Main menu for actions on resolved links (Play, Download, Copy)."""
    while True:
        choice = questionary.select(
            "Choose an action for the resolved links:",
            choices=[
                {"name": "Play Link(s)", "value": "play_menu"},
                {"name": "Download Link(s)", "value": "download_menu"},
                {"name": "Copy Link(s)", "value": "copy_menu"},
                {"name": "Back to Main Menu", "value": "back"}
            ]
        ).ask()

        if choice == "play_menu":
            result = _show_play_menu(links)
            if result == "exit_to_main":
                return # Exit this menu back to main_menu
        elif choice == "download_menu":
            _show_download_menu(links)
        elif choice == "copy_menu":
            _show_copy_menu(links)
        elif choice == "back" or choice is None:
            return
        
def _handle_resolved_links(final_direct_links: List[str]):
    """Handles the resolved direct links based on config or user interaction."""
    if not final_direct_links:
        print("No final direct links found to process.")
        return

    default_action = config.get_default_action()
    player_settings = config.get_player_settings()
    after_play_action = player_settings["after_play_action"]

    if default_action == "play":
        if len(final_direct_links) == 1:
            play_link(final_direct_links[0], blocking=True)
            # After playing a single file automatically, check after_play_action
            if after_play_action == "ask":
                # Only show post-play menu if we're configured to ask
                action = _post_play_action_menu(final_direct_links, 0)
                if action == "exit_app":
                    sys.exit(0)
                elif action == "back_to_main_menu":
                    return # Exit to main menu
                # For 'next'/'previous', it doesn't make sense for a single file, so just return
                # which will put user back to main menu loop.
            else: # "play_next" or invalid config, for a single file just return
                pass # Return to main menu implicitly
        else: # Multiple links
            play_all_links(final_direct_links)
    elif default_action == "download":
        if len(final_direct_links) == 1:
            download_link(final_direct_links[0])
        else:
            download_all_links(final_direct_links)
    else: # "ask" or invalid default_action
        _show_link_actions_menu(final_direct_links)


# --- Existing functions ---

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
            
            _handle_resolved_links(final_direct_links)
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
        _handle_resolved_links([direct_link])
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