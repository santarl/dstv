# src/dstv/link_actions_ui.py
import questionary
import sys
from typing import List, Dict, Any, Optional

from . import config
from . import cli_utils
from . import strm_ui
from . import theme # New import for CUSTOM_STYLE


def _show_play_menu(links: List[str]):
    """Menu for playing individual or all links, persists until 'Back'."""
    while True:
        choices = [
            {"name": f"Play: {cli_utils._get_filename_from_url(link)}", "value": link} for link in links
        ]
        if len(links) > 1:
            choices.append({"name": "Play ALL as Playlist", "value": "play_all_playlist"})
        choices.append({"name": "Back", "value": "back"})

        choice = questionary.select(
            "Select a link to play:",
            choices=choices,
            style=theme.CUSTOM_STYLE # Use theme.CUSTOM_STYLE
        ).ask()

        if choice == "play_all_playlist":
            cli_utils.play_all_links_as_playlist(links)
        elif choice == "back" or choice is None:
            return
        else:
            cli_utils.play_link(choice, blocking=True)


def _handle_multiple_selected_downloads(selected_links: List[str]):
    """
    Presents options for how to download multiple selected links.
    """
    while True:
        choice = questionary.select(
            "How do you want to download the selected files?",
            choices=[
                {"name": "Download sequentially (one by one)", "value": "sequential"},
                {"name": "Download all at once (pass multiple links to downloader)", "value": "single_command"},
                {"name": "Back to Download Menu", "value": "back"}
            ],
            style=theme.CUSTOM_STYLE # Use theme.CUSTOM_STYLE
        ).ask()

        if choice == "sequential":
            for i, link in enumerate(selected_links):
                print(cli_utils.colorize_text(f"\n--- Downloading file {i+1}/{len(selected_links)} ---", color='blue'))
                cli_utils.download_link(link)
            return
        elif choice == "single_command":
            cli_utils.download_all_links(selected_links)
            return
        elif choice == "back" or choice is None:
            return


def _show_download_menu(links: List[str]):
    """Menu for downloading individual, multiple selected, or all links, persists until 'Back'."""
    while True:
        download_choices = [
            {"name": f"{cli_utils._get_filename_from_url(link)}", "value": link} for link in links
        ]

        print(cli_utils.colorize_text("\n--- Download Menu ---", color='yellow', style='bold'))
        selected_links_from_checkbox = questionary.checkbox(
            "Select files to download (Space to select, Enter to confirm, Esc to cancel):",
            choices=download_choices,
            style=theme.CUSTOM_STYLE # Use theme.CUSTOM_STYLE
        ).ask()

        if selected_links_from_checkbox is None:
            print(cli_utils.colorize_text("Download selection cancelled.", color='yellow'))
            return

        if not selected_links_from_checkbox:
            print(cli_utils.colorize_text("No files selected for download. Returning to download menu.", color='yellow'))
            continue

        if len(selected_links_from_checkbox) == 1:
            cli_utils.download_link(selected_links_from_checkbox[0])
        else:
            _handle_multiple_selected_downloads(selected_links_from_checkbox)


def _show_copy_menu(links: List[str]):
    """Menu for copying individual or all links, persists until 'Back'."""
    while True:
        choices = [
            {"name": f"Copy: {cli_utils._get_filename_from_url(link)}", "value": link} for link in links
        ]
        if len(links) > 1:
            choices.append({"name": "Copy ALL", "value": "copy_all"})
        choices.append({"name": "Back", "value": "back"})

        choice = questionary.select(
            "Select a link to copy:",
            choices=choices,
            style=theme.CUSTOM_STYLE # Use theme.CUSTOM_STYLE
        ).ask()

        if choice == "copy_all":
            cli_utils.copy_multiple_links_to_clipboard(links)
        elif choice == "back" or choice is None:
            return
        else:
            cli_utils.copy_link_to_clipboard(choice)


def show_link_actions_menu(links: List[str]):
    """Main menu for actions on resolved links (Play, Download, Copy, STRM), persists until 'Back'."""
    while True:
        menu_choices = [
            {"name": "Play", "value": "play_menu"},
            {"name": "Download", "value": "download_menu"},
            {"name": "Copy", "value": "copy_menu"},
        ]
        if config.get_enable_strm_options():
            menu_choices.append({"name": ".strm File Operations", "value": "strm_menu"})
        
        menu_choices.append({"name": "Back to Main Menu", "value": "back"})

        choice = questionary.select(
            "Choose an action for the resolved links:",
            choices=menu_choices,
            style=theme.CUSTOM_STYLE # Use theme.CUSTOM_STYLE
        ).ask()

        if choice == "play_menu":
            _show_play_menu(links)
        elif choice == "download_menu":
            _show_download_menu(links)
        elif choice == "copy_menu":
            _show_copy_menu(links)
        elif choice == "strm_menu":
            strm_ui._show_strm_menu(links)
        elif choice == "back" or choice is None:
            return