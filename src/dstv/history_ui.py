# src/dstv/history_ui.py
import questionary
import datetime
import sys
import re
from typing import List

from . import history_db
from . import link_resolver
from . import cli_utils # Keep cli_utils for colorize_text
from . import link_actions_ui # For 'Perform actions' menu
from . import theme # New import for CUSTOM_STYLE


def handle_history_menu():
    """Interactive menu for viewing and managing history entries."""
    while True:
        print(cli_utils.colorize_text("\n--- History ---", color='yellow', style='bold'))
        entries = history_db.history_db.get_all_entries()

        if not entries:
            print(cli_utils.colorize_text("No history entries found.", color='yellow'))
            choice = questionary.select(
                "What would you like to do?",
                choices=[
                    {"name": "Back", "value": "back"}
                ],
                style=theme.CUSTOM_STYLE # Use theme.CUSTOM_STYLE
            ).ask()
            if choice == "back" or choice is None:
                return
            continue

        history_choices = []
        for i, entry in enumerate(entries):
            timestamp_str = datetime.datetime.fromtimestamp(entry.timestamp).strftime("%Y-%m-%d %H:%M:%S")
            display_name = f"[{timestamp_str}] ({entry.entry_type.upper()}) {entry.content[:70]}{'...' if len(entry.content) > 70 else ''}"
            history_choices.append({"name": display_name, "value": i})
        
        history_choices.append(questionary.Separator())
        history_choices.append({"name": "Clear all history", "value": "clear_all"})
        history_choices.append({"name": "Back to Main Menu", "value": "back"})

        choice = questionary.select(
            "Select a history entry to view/re-resolve, or an action:",
            choices=history_choices,
            style=theme.CUSTOM_STYLE # Use theme.CUSTOM_STYLE
        ).ask()

        if choice == "back" or choice is None:
            return
        
        if choice == "clear_all":
            if questionary.confirm("Are you sure you want to clear ALL history entries? This cannot be undone.", style=theme.CUSTOM_STYLE).ask():
                history_db.history_db.clear_history()
                print(cli_utils.colorize_text("All history entries cleared.", color='green'))
            continue

        selected_entry_index = choice
        if 0 <= selected_entry_index < len(entries):
            entry = entries[selected_entry_index]
            _handle_selected_history_entry(entry, selected_entry_index)
        else:
            print(cli_utils.colorize_text("Invalid selection.", color='red', style='bright'))

def _handle_selected_history_entry(entry: history_db.HistoryEntry, index: int):
    """Menu to interact with a single history entry."""
    while True:
        print(cli_utils.colorize_text(f"\n--- History Entry Details (Selected {index+1} of {len(history_db.history_db.get_all_entries())}) ---", color='yellow', style='bold'))
        print(cli_utils.colorize_text(f"Type: {entry.entry_type.upper()}", color='blue'))
        print(cli_utils.colorize_text(f"Original Content: {entry.content}", color='blue'))
        timestamp_str = datetime.datetime.fromtimestamp(entry.timestamp).strftime("%Y-%m-%d %H:%M:%S")
        print(cli_utils.colorize_text(f"Recorded: {timestamp_str}", color='blue'))
        print(cli_utils.colorize_text(f"Resolved Link Count: {len(entry.resolved_links)}", color='blue'))

        entry_actions = [
            {"name": "View Resolved Links", "value": "view_resolved"},
            {"name": "Re-resolve (re-process this entry)", "value": "re_resolve"},
            {"name": "Perform actions on resolved links", "value": "actions"},
            {"name": "Delete this entry", "value": "delete"},
            {"name": "Back to History List", "value": "back"}
        ]

        action_choice = questionary.select(
            "What would you like to do with this entry?",
            choices=entry_actions,
            style=theme.CUSTOM_STYLE # Use theme.CUSTOM_STYLE
        ).ask()

        if action_choice == "back" or action_choice is None:
            return
        
        if action_choice == "view_resolved":
            if entry.resolved_links:
                print(cli_utils.colorize_text("\n--- Resolved Links ---", color='cyan'))
                for i, link in enumerate(entry.resolved_links):
                    print(cli_utils.colorize_text(f"  {i+1}. {cli_utils._get_filename_from_url(link)} ({link})", color='green'))
                print(cli_utils.colorize_text("--------------------", color='cyan'))
            else:
                print(cli_utils.colorize_text("No resolved links available for this entry.", color='yellow'))
            
        elif action_choice == "re_resolve":
            print(cli_utils.colorize_text(f"Re-resolving: {entry.content}", color='cyan'))
            if entry.entry_type == "magnet":
                link_resolver.handle_magnet_link(entry.content)
            elif entry.entry_type == "url":
                link_resolver.handle_url_link(entry.content)
            elif entry.entry_type == "stremio":
                imdb_match = re.search(r"Stremio: (tt\d{7,8}(?::\d+)?(?::\d+)?)", entry.content)
                if imdb_match:
                    original_imdb_id_for_search = imdb_match.group(1)
                    link_resolver.handle_stremio_search(original_imdb_id_for_search)
                else:
                    print(cli_utils.colorize_text(f"Could not extract IMDB ID from Stremio history entry: {entry.content}", color='red', style='bright'), file=sys.stderr)
            elif entry.entry_type == "search_term":
                query_match = re.search(r"IMDB API Search: (.*?) ->", entry.content)
                if query_match:
                    original_query = query_match.group(1).strip()
                    link_resolver.handle_imdb_title_search(original_query)
                else:
                    print(cli_utils.colorize_text(f"Could not extract search query from IMDB API history entry: {entry.content}", color='red', style='bright'), file=sys.stderr)
            
            print(cli_utils.colorize_text("Re-resolution attempt complete. Check output above.", color='green'))
            return
        elif action_choice == "actions":
            if entry.resolved_links:
                link_actions_ui.show_link_actions_menu(entry.resolved_links)
            else:
                print(cli_utils.colorize_text("No resolved links available for this entry to perform actions on.", color='yellow'))
        elif action_choice == "delete":
            if questionary.confirm("Are you sure you want to delete this history entry? ", style=theme.CUSTOM_STYLE).ask():
                history_db.history_db.delete_entry(index)
                print(cli_utils.colorize_text("Entry deleted.", color='green'))
                return