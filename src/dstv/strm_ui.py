# src/dstv/strm_ui.py
import questionary
import os
import sys
import re
from pathlib import Path
from typing import List, Dict, Any, Tuple
import subprocess

from . import config
from .config import ConfigError
# Import interactive_ui functions needed for download_link, _get_filename_from_url
# We will need to be careful with circular imports here.
# For now, let's keep _get_filename_from_url here and pass download_link as a callback if needed
# Or, centralize utility functions. For this commit, I'll put minimal helpers here.

# Re-define _get_filename_from_url locally or import a common utility
# For now, let's define locally to avoid circular dependency with interactive_ui
def _get_filename_from_url(url: str) -> str:
    """Attempts to extract a filename from a URL, used for .strm naming."""
    path = url.split('?', 1)[0]
    filename = os.path.basename(path)
    if not filename:
        return "unknown_file"
    # Sanitize filename for common file system use
    filename = filename.replace('%20', ' ').replace('+', ' ').strip()
    filename = re.sub(r'[\\/:*?"<>|]', '', filename) # Remove invalid characters
    return filename


def _create_strm_file(link_content: str, filename_base: str, strm_output_path: Path):
    """Helper to create a single .strm file."""
    strm_filename = f"{filename_base}.strm"
    strm_file_path = strm_output_path / strm_filename

    try:
        strm_output_path.mkdir(parents=True, exist_ok=True)
        with open(strm_file_path, "w", encoding="utf-8") as f:
            f.write(link_content)
        print(f"Created .strm file: {strm_file_path}")
        return True
    except Exception as e:
        print(f"Error creating .strm file {strm_file_path}: {e}", file=sys.stderr)
        return False


def create_strm_from_direct_link(direct_links: List[str]):
    """
    Creates .strm files where each contains a direct streaming link.
    """
    strm_settings = config.get_strm_settings()
    strm_output_path = Path(strm_settings["strm_output_path"]).expanduser()

    print(f"\n--- Creating .strm files in: {strm_output_path} ---")

    if not direct_links:
        print("No links provided to create .strm files.")
        return

    success_count = 0
    for link in direct_links:
        filename_base = _get_filename_from_url(link)
        if _create_strm_file(link, filename_base, strm_output_path):
            success_count += 1
    print(f"Created {success_count}/{len(direct_links)} .strm files.")


def download_and_create_local_strm(direct_links: List[str], download_callback):
    """
    Downloads files to a configured path, then creates .strm files pointing to these local files.
    Requires a callback for the actual download operation (e.g., download_link or download_all_links).
    """
    strm_settings = config.get_strm_settings()
    download_path_for_strm = Path(strm_settings["download_path_for_strm_creation"]).expanduser()
    strm_output_path = Path(strm_settings["strm_output_path"]).expanduser()

    print(f"\n--- Downloading files to: {download_path_for_strm} ---")
    print(f"--- Creating .strm files in: {strm_output_path} ---")

    if not direct_links:
        print("No links provided for download and .strm creation.")
        return

    download_path_for_strm.mkdir(parents=True, exist_ok=True) # Ensure download dir exists

    # We'll download sequentially, one by one, to ensure we get individual filenames
    downloaded_local_paths = []
    for i, link in enumerate(direct_links):
        filename_base = _get_filename_from_url(link)
        local_file_path = download_path_for_strm / filename_base
        
        print(f"\nDownloading {i+1}/{len(direct_links)}: {filename_base}...")
        
        # Here we need to call the actual download function.
        # To avoid circular imports if download_link is in interactive_ui,
        # we accept it as a callback.
        try:
            # We need to modify download_link to accept an output directory
            # or rely on it to save to the current working directory, which isn't ideal.
            # Let's adjust download_link in interactive_ui.py to take an optional save_path.
            # For now, assuming download_callback handles directory.
            
            # A simpler initial approach: call the download_link, ensure it saves to download_path_for_strm
            # We need to make download_link flexible or re-implement here.
            # Better: modify download_link to take an optional `output_dir` parameter.
            # For now, let's assume download_callback handles the filename/path.

            # This is a place where refactoring of _execute_command and download_link
            # to a common `core_actions.py` would greatly simplify the interface.
            # For this commit, I'll make a temporary assumption / explicit call logic.
            
            # Assume download_callback is configured to save to download_path_for_strm
            # if multiple links: use download_all_links with specified directory
            # if single link: use download_link with specified directory
            # This requires changes in interactive_ui.py's download_link/download_all_links.

            # Temporarily for this commit: let's re-implement simplified download here
            # to avoid immediate circular dependency headache for testing this feature.
            # This will be properly refactored in the next commit (Commit 26).
            
            # Simplified download specific to this STRM path, for now
            downloader_settings = config.get_downloader_settings()
            downloader_path = downloader_settings["path"]
            downloader_args = downloader_settings["args"].split() if downloader_settings["args"] else []
            default_downloader = downloader_settings["default"]

            cmd_base = [downloader_path] + downloader_args

            if default_downloader == "aria2c":
                download_cmd = cmd_base + [link, f"--dir={download_path_for_strm}", f"--out={filename_base}"]
                # If aria2c_args already have --dir or --out, we might duplicate.
                # This is why passing `output_dir` to a generalized download function is better.
            elif default_downloader == "curl":
                download_cmd = cmd_base + [link, "-o", str(local_file_path)]
            else:
                print(f"Error: Unsupported downloader '{default_downloader}' for STRM download. Please check your config.toml.", file=sys.stderr)
                continue

            subprocess.run(download_cmd, check=True)
            downloaded_local_paths.append(local_file_path)
            print(f"Downloaded to: {local_file_path}")

        except FileNotFoundError:
            print(f"Error: Downloader '{downloader_path}' not found. Check config.toml.", file=sys.stderr)
        except subprocess.CalledProcessError as e:
            print(f"Error downloading {filename_base}: {e}", file=sys.stderr)
        except Exception as e:
            print(f"An unexpected error occurred downloading {filename_base}: {e}", file=sys.stderr)

    success_strm_count = 0
    if downloaded_local_paths:
        print("\n--- Creating .strm files pointing to local downloads ---")
        for local_path in downloaded_local_paths:
            if _create_strm_file(str(local_path), local_path.stem, strm_output_path):
                success_strm_count += 1
    print(f"Created {success_strm_count}/{len(downloaded_local_paths)} local .strm files.")


def _show_strm_menu(links: List[str], download_single_callback, download_all_callback): # Pass callbacks
    """Menu for .strm file operations, persists until 'Back'."""
    while True:
        choices = [
            {"name": f"Create .strm with Decrypted Link (for {_get_filename_from_url(link)})", "value": f"direct_strm|{link}"} for link in links
        ]
        if len(links) > 1:
            choices.append({"name": "Create ALL .strm with Decrypted Links", "value": "direct_strm_all"})
            choices.append({"name": "Download Files & Create Local .strm (ALL)", "value": "download_local_strm_all"})
        
        # For single-file scenarios, still offer the download+local strm if user wants
        if len(links) == 1:
            choices.append({"name": "Download File & Create Local .strm", "value": "download_local_strm_single"})

        choices.append({"name": "Back", "value": "back"})

        choice = questionary.select(
            "Select an .strm file operation:",
            choices=choices
        ).ask()

        if choice == "back" or choice is None:
            return

        if choice == "direct_ststrm_all":
            create_strm_from_direct_link(links)
        elif choice == "download_local_strm_all":
            # Call download_and_create_local_strm with the download_all_callback
            download_and_create_local_strm(links, download_all_callback)
        elif choice == "download_local_strm_single" and len(links) == 1:
            download_and_create_local_strm(links, download_single_callback) # Pass single link in list
        elif choice.startswith("direct_strm|"):
            _, link = choice.split("|", 1)
            create_strm_from_direct_link([link]) # Pass single link in list
        # Loop continues