# src/dstv/strm_ui.py
import questionary
import os
import sys
import re
from pathlib import Path
from typing import List, Dict, Any

from . import config
from .config import ConfigError
from . import cli_utils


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
        filename_base = cli_utils._get_filename_from_url(link)
        if _create_strm_file(link, filename_base, strm_output_path):
            success_count += 1
    print(f"Created {success_count}/{len(direct_links)} .strm files.")


def download_and_create_local_strm(direct_links: List[str]):
    """
    Downloads files to a configured path, then creates .strm files pointing to these local files.
    Files are downloaded sequentially.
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

    downloaded_local_paths = []
    for i, link in enumerate(direct_links):
        filename_base = cli_utils._get_filename_from_url(link)
        local_file_path = download_path_for_strm / filename_base
        
        print(f"\nDownloading {i+1}/{len(direct_links)}: {filename_base}...")
        
        try:
            cli_utils.download_link(link, output_dir=download_path_for_strm)
            downloaded_local_paths.append(local_file_path)
        except Exception as e:
            print(f"Error downloading {filename_base}: {e}", file=sys.stderr)

    success_strm_count = 0
    if downloaded_local_paths:
        print("\n--- Creating .strm files pointing to local downloads ---")
        for local_path in downloaded_local_paths:
            if _create_strm_file(str(local_path), local_path.stem, strm_output_path):
                success_strm_count += 1
    print(f"Created {success_strm_count}/{len(downloaded_local_paths)} local .strm files.")


def _show_create_remote_strm_menu(links: List[str]):
    """Menu for creating .strm files linking to remote media."""
    while True:
        remote_strm_choices = [
            {"name": f"Create .strm for: {cli_utils._get_filename_from_url(link)}", "value": link} for link in links
        ]
        if len(links) > 1:
            remote_strm_choices.append({"name": "Create .strm for ALL remote media", "value": "create_strm_all"})
        remote_strm_choices.append({"name": "Back", "value": "back"})

        choice = questionary.select(
            "Create .strm files (linking to remote media):",
            choices=remote_strm_choices
        ).ask()

        if choice == "create_strm_all":
            create_strm_from_direct_link(links)
        elif choice == "back" or choice is None:
            return
        else: # Individual link selected
            create_strm_from_direct_link([choice])


def _show_download_local_strm_menu(links: List[str]):
    """Menu for downloading media locally and then creating .strm files."""
    while True:
        local_strm_choices = [
            {"name": f"Download & Create .strm for: {cli_utils._get_filename_from_url(link)}", "value": link} for link in links
        ]
        if len(links) > 1:
            local_strm_choices.append({"name": "Download & Create .strm for ALL local media", "value": "download_local_strm_all"})
        local_strm_choices.append({"name": "Back", "value": "back"})

        choice = questionary.select(
            "Download media locally & Create .strm files (linking to local media):",
            choices=local_strm_choices
        ).ask()

        if choice == "download_local_strm_all":
            download_and_create_local_strm(links)
        elif choice == "back" or choice is None:
            return
        else: # Individual link selected
            download_and_create_local_strm([choice])


def _show_strm_menu(links: List[str]):
    """Main menu for .strm file operations, offering two categories."""
    while True:
        choice = questionary.select(
            ".strm File Operations:",
            choices=[
                {"name": "Create .strm files (linking to remote media)", "value": "remote_strm"},
                {"name": "Download media locally & Create .strm files (linking to local media)", "value": "local_strm"},
                {"name": "Back", "value": "back"}
            ]
        ).ask()

        if choice == "remote_strm":
            _show_create_remote_strm_menu(links)
        elif choice == "local_strm":
            _show_download_local_strm_menu(links)
        elif choice == "back" or choice is None:
            return
        # Loop continues