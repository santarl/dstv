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
from . import theme # New import for CUSTOM_STYLE


def _create_strm_file(link_content: str, filename_base: str, strm_output_path: Path):
    """Helper to create a single .strm file."""
    strm_filename = f"{filename_base}.strm"
    strm_file_path = strm_output_path / strm_filename

    try:
        strm_output_path.mkdir(parents=True, exist_ok=True)
        with open(strm_file_path, "w", encoding="utf-8") as f:
            f.write(link_content)
        print(cli_utils.colorize_text(f"Created .strm file: {strm_file_path}", color='green'))
        return True
    except Exception as e:
        print(cli_utils.colorize_text(f"Error creating .strm file {strm_file_path}: {e}", color='red', style='bright'), file=sys.stderr)
        return False


def create_strm_from_direct_link(direct_links: List[str]):
    """
    Creates .strm files where each contains a direct streaming link.
    """
    strm_settings = config.get_strm_settings()
    strm_output_path = Path(strm_settings["strm_output_path"]).expanduser()

    print(cli_utils.colorize_text(f"\n--- Creating .strm files in: {strm_output_path} ---", color='cyan'))

    if not direct_links:
        print(cli_utils.colorize_text("No links provided to create .strm files.", color='yellow'))
        return

    success_count = 0
    for link in direct_links:
        filename_base = cli_utils._get_filename_from_url(link)
        if _create_strm_file(link, filename_base, strm_output_path):
            success_count += 1
    print(cli_utils.colorize_text(f"Created {success_count}/{len(direct_links)} .strm files.", color='green'))


def download_and_create_local_strm(direct_links: List[str]):
    """
    Downloads files to a configured path, then creates .strm files pointing to these local files.
    Files are downloaded sequentially.
    """
    strm_settings = config.get_strm_settings()
    download_path_for_strm = Path(strm_settings["download_path_for_strm_creation"]).expanduser()
    strm_output_path = Path(strm_settings["strm_output_path"]).expanduser()

    print(cli_utils.colorize_text(f"\n--- Downloading files to: {download_path_for_strm} ---", color='cyan'))
    print(cli_utils.colorize_text(f"--- Creating .strm files in: {strm_output_path} ---", color='cyan'))

    if not direct_links:
        print(cli_utils.colorize_text("No links provided for download and .strm creation.", color='yellow'))
        return

    download_path_for_strm.mkdir(parents=True, exist_ok=True)

    downloaded_local_paths = []
    for i, link in enumerate(direct_links):
        filename_base = cli_utils._get_filename_from_url(link)
        local_file_path = download_path_for_strm / filename_base
        
        print(cli_utils.colorize_text(f"\nDownloading {i+1}/{len(direct_links)}: {filename_base}...", color='blue'))
        
        try:
            cli_utils.download_link(link, output_dir=download_path_for_strm)
            downloaded_local_paths.append(local_file_path)
        except Exception as e:
            print(cli_utils.colorize_text(f"Error downloading {filename_base}: {e}", color='red', style='bright'), file=sys.stderr)

    success_strm_count = 0
    if downloaded_local_paths:
        print(cli_utils.colorize_text("\n--- Creating .strm files pointing to local downloads ---", color='cyan'))
        for local_path in downloaded_local_paths:
            if _create_strm_file(str(local_path), local_path.stem, strm_output_path):
                success_strm_count += 1
    print(cli_utils.colorize_text(f"Created {success_strm_count}/{len(downloaded_local_paths)} local .strm files.", color='green'))


def _show_create_remote_strm_menu(links: List[str]):
    """Menu for creating .strm files linking to remote media."""
    while True:
        strm_choices = [
            {"name": f"Create .strm for: {cli_utils._get_filename_from_url(link)}", "value": link} for link in links
        ]

        print(cli_utils.colorize_text("\n--- Create .strm files (linking to remote media) ---", color='yellow', style='bold'))
        selected_links_from_checkbox = questionary.checkbox(
            "Select media to create .strm files for (Space to select, Enter to confirm, Esc to cancel):", # Removed colorize_text
            choices=strm_choices,
            style=theme.CUSTOM_STYLE # Use theme.CUSTOM_STYLE
        ).ask()

        if selected_links_from_checkbox is None:
            print(cli_utils.colorize_text(".strm creation cancelled.", color='yellow'))
            return

        if not selected_links_from_checkbox:
            print(cli_utils.colorize_text("No media selected for .strm creation. Returning to .strm menu.", color='yellow'))
            continue
        
        create_strm_from_direct_link(selected_links_from_checkbox)


def _show_download_local_strm_menu(links: List[str]):
    """Menu for downloading media locally and then creating .strm files."""
    while True:
        local_strm_choices = [
            {"name": f"Download & Create .strm for: {cli_utils._get_filename_from_url(link)}", "value": link} for link in links
        ]

        print(cli_utils.colorize_text("\n--- Download media locally & Create .strm files (linking to local media) ---", color='yellow', style='bold'))
        selected_links_from_checkbox = questionary.checkbox(
            "Select media to download & create .strm files for (Space to select, Enter to confirm, Esc to cancel):", # Removed colorize_text
            choices=local_strm_choices,
            style=theme.CUSTOM_STYLE # Use theme.CUSTOM_STYLE
        ).ask()

        if selected_links_from_checkbox is None:
            print(cli_utils.colorize_text("Download and .strm creation cancelled.", color='yellow'))
            return

        if not selected_links_from_checkbox:
            print(cli_utils.colorize_text("No media selected for download and .strm creation. Returning to .strm menu.", color='yellow'))
            continue
        
        download_and_create_local_strm(selected_links_from_checkbox)


def _show_strm_menu(links: List[str]):
    """Main menu for .strm file operations, offering two categories."""
    while True:
        print(cli_utils.colorize_text("\n--- .strm File Operations ---", color='yellow', style='bold'))
        choice = questionary.select(
            ".strm File Operations:", # Removed colorize_text
            choices=[
                {"name": "Create .strm files (linking to remote media)", "value": "remote_strm"},
                {"name": "Download media locally & Create .strm files (linking to local media)", "value": "local_strm"},
                {"name": "Back", "value": "back"}
            ],
            style=theme.CUSTOM_STYLE # Use theme.CUSTOM_STYLE
        ).ask()

        if choice == "remote_strm":
            _show_create_remote_strm_menu(links)
        elif choice == "local_strm":
            _show_download_local_strm_menu(links)
        elif choice == "back" or choice is None:
            return