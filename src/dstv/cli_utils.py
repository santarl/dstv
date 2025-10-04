# src/dstv/cli_utils.py
import subprocess
import os
import sys
import re
import questionary
from pathlib import Path
from typing import List, Optional, Dict, Any, Tuple, Callable

from . import config


def _get_filename_from_url(url: str) -> str:
    """Attempts to extract a filename from a URL, sanitized for file system use."""
    path = url.split('?', 1)[0]
    filename = os.path.basename(path)
    if not filename:
        return "unknown_file"
    filename = filename.replace('%20', ' ').replace('+', ' ').strip()
    filename = re.sub(r'[\\/:*?"<>|]', '', filename) # Remove invalid characters for filenames
    return filename


def _execute_command(command: List[str], description: str, blocking: bool = False):
    """Helper to execute an external command."""
    print(f"\nAttempting to {description} with command: {' '.join(command)}")
    try:
        if blocking:
            subprocess.run(command, check=True)
            print(f"{description.capitalize()} complete.")
        else:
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

def play_all_links_as_playlist(links: List[str]):
    """Plays all given direct links as an MPV playlist in a single command."""
    if not links:
        print("No links to play as playlist.")
        return

    player_settings = config.get_player_settings()
    player_path = player_settings["path"]
    player_args = player_settings["args"].split() if player_settings["args"] else []

    command = [player_path] + player_args + links

    print(f"\n--- Playing {len(links)} links as playlist with command: {' '.join(command[:5])}... (and {len(links)-5} more links)")
    try:
        subprocess.run(command, check=True)
        print(f"Playlist playback complete.")
    except FileNotFoundError:
        print(f"Error: {command[0]} not found. Please check your config.toml 'path' setting and ensure it's in your PATH.", file=sys.stderr)
    except subprocess.CalledProcessError as e:
        print(f"Error during playlist playback: Command failed with exit code {e.returncode}.", file=sys.stderr)
        if e.stdout: print(f"Stdout:\n{e.stdout.decode()}", file=sys.stderr)
        if e.stderr: print(f"Stderr:\n{e.stderr.decode()}", file=sys.stderr)
    except Exception as e:
        print(f"An unexpected error occurred during playlist playback: {e}", file=sys.stderr)


def download_link(link: str, output_dir: Optional[Path] = None):
    """Downloads a single direct link using the configured downloader."""
    downloader_settings = config.get_downloader_settings()
    downloader_path = downloader_settings["path"]
    downloader_args = downloader_settings["args"].split() if downloader_settings["args"] else []
    default_downloader = downloader_settings["default"]

    filename = _get_filename_from_url(link)
    
    command: List[str] = [downloader_path]
    
    if default_downloader == "aria2c":
        command += downloader_args + [link]
        if output_dir:
            command += [f"--dir={output_dir}"]
        if "--out" not in downloader_args and "-o" not in downloader_args:
            command += [f"--out={filename}"]
    elif default_downloader == "curl":
        command += downloader_args + [link]
        final_output_path = (output_dir / filename) if output_dir else filename
        if "-o" not in downloader_args:
            command += ["-o", str(final_output_path)]
        elif "-o" in downloader_args and downloader_args.index("-o") == len(downloader_args) -1:
            command += [str(final_output_path)]
    else:
        print(f"Error: Unsupported downloader '{default_downloader}'. Please check your config.toml.", file=sys.stderr)
        return

    _execute_command(command, f"download link to {filename}" + (f" in {output_dir}" if output_dir else ""), blocking=True)


def download_all_links(links: List[str], output_dir: Optional[Path] = None):
    """Downloads all given direct links in a single command if possible, otherwise sequentially."""
    downloader_settings = config.get_downloader_settings()
    downloader_path = downloader_settings["path"]
    downloader_args = downloader_settings["args"].split() if downloader_settings["args"] else []
    default_downloader = downloader_settings["default"]

    command: List[str] = [downloader_path]

    if default_downloader == "aria2c":
        command += downloader_args + links
        if output_dir:
            command += [f"--dir={output_dir}"]
    elif default_downloader == "curl":
        command += downloader_args
        if output_dir:
            if "-o" not in downloader_args and "-O" not in downloader_args:
                command.append("-O")
            command += [f"--output-dir={output_dir}"]
        else:
            if "-o" not in downloader_args and "-O" not in downloader_args:
                command.append("-O")
        command += links
    else:
        print(f"Error: Unsupported downloader '{default_downloader}'. Please check your config.toml.", file=sys.stderr)
        return

    _execute_command(command, f"download {len(links)} links" + (f" to {output_dir}" if output_dir else ""), blocking=True)


def copy_link_to_clipboard(link: str):
    """Copies a single link to the system clipboard."""
    try:
        if sys.platform == "win32":
            subprocess.run(["clip"], input=link.encode('utf-8'), check=True)
        elif sys.platform == "darwin":
            subprocess.run(["pbcopy"], input=link.encode('utf-8'), check=True)
        else:
            try:
                subprocess.run(["xclip", "-selection", "clipboard"], input=link.encode('utf-8'), check=True)
            except FileNotFoundError:
                subprocess.run(["xsel", "--clipboard", "--input"], input=link.encode('utf-8'), check=True)
        print("Link copied to clipboard.")
    except FileNotFoundError:
        print("Clipboard tool not found (e.g., 'xclip' or 'xsel' on Linux). Link not copied.", file=sys.stderr)
    except Exception as e:
        print(f"Error copying link to clipboard: {e}", file=sys.stderr)

def copy_multiple_links_to_clipboard(links: List[str]):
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


def _filter_and_select_items(
    items: List[Any],
    display_func: Callable[[Any], str],
    prompt_message: str,
    pagination_limit_config_key: str,
    title_for_debug: str,
    additional_controls: Optional[List[Dict[str, Any]]] = None,
    item_value_extractor: Callable[[Any], Any] = lambda x: x,
    _original_unfiltered_items_for_context: Optional[List[Any]] = None # The full list from the very first call
) -> Tuple[Optional[Any], Optional[List[Any]]]: # Changed return type to include current filtered list
    """
    A reusable utility for displaying items with pagination and interactive filtering.
    Allows recursive filtering. Uses questionary.select for display and then a text prompt for filtering.

    Args:
        items: The list of items *currently active for this level of filtering*.
               For the initial call, this is the full unfiltered list.
               For recursive calls, this is the subset already filtered by previous steps.
        display_func: A callable that takes an item and returns its display string.
        prompt_message: The main message for the selection prompt.
        pagination_limit_config_key: The config key for results per page (e.g., 'stremio_results_per_page').
        title_for_debug: A string for logging which list is being filtered.
        additional_controls: Optional list of control choices (e.g., 'Force Fetch', 'Back').
        item_value_extractor: A callable to extract the actual value to return for a selected item.
                              Defaults to returning the item itself.
        _original_unfiltered_items_for_context: Internal parameter used for recursive calls
                                               to keep track of the *absolute original* total count.

    Returns:
        A tuple: (selected_item_value, current_filtered_list).
        selected_item_value: The selected item's value, or a special control value (e.g., 'filter_results_control', 'back_control'), or None.
        current_filtered_list: The list of items that were being displayed when a selection/control action was made.
                               This is crucial for the caller to know the context for actions like 'filter_rd_cached'.
    """
    if _original_unfiltered_items_for_context is None:
        _original_unfiltered_items_for_context = items

    current_page = 0
    current_filter_term = ""
    
    while True:
        items_per_page = config.load_config().get(pagination_limit_config_key.split('_')[0], {}).get(pagination_limit_config_key, 10)
        
        total_items_in_current_view = len(items)
        total_pages = total_items_in_current_view // items_per_page + (1 if total_items_in_current_view % items_per_page > 0 else 0)

        start_idx = current_page * items_per_page
        end_idx = start_idx + items_per_page
        
        page_items = items[start_idx:end_idx]
        
        if not page_items:
            if current_page > 0:
                print(f"No more {title_for_debug} on this page. Going back to previous page.", file=sys.stderr)
                current_page = max(0, current_page - 1)
                continue
            else:
                if current_filter_term:
                    print(f"No {title_for_debug} found matching '{current_filter_term}'. Returning to previous filter level or all items.", file=sys.stderr)
                    return "back_control", items # Signal to go back, passing the current filtered list
                else:
                    print(f"No {title_for_debug} available to display.", file=sys.stderr)
                    return None, items # No items, pass empty list or whatever was there


        item_choices = []
        for item in page_items:
            item_choices.append({"name": display_func(item), "value": item_value_extractor(item)})
        
        control_choices = []
        if current_filter_term:
            control_choices.append(questionary.Separator(f"--- Filtered by: '{current_filter_term}' ({total_items_in_current_view} results) ---"))
        else:
             control_choices.append(questionary.Separator(f"--- Showing {total_items_in_current_view} of {len(_original_unfiltered_items_for_context)} results ---"))

        control_choices.append(questionary.Separator(f"--- Page {current_page + 1}/{total_pages} (Showing {len(page_items)}) ---"))

        if current_page > 0:
            control_choices.append({"name": "< Previous Page", "value": "prev_page_control"})
        if end_idx < total_items_in_current_view:
            control_choices.append({"name": "Next Page >", "value": "next_page_control"})
        
        control_choices.append({"name": "Filter current results", "value": "filter_results_control"})
        
        if additional_controls:
            control_choices.extend(additional_controls)

        control_choices.append({"name": "Back", "value": "back_control"})


        selected_choice_value = questionary.select(
            prompt_message,
            choices=item_choices + control_choices,
        ).ask()

        if selected_choice_value == "back_control" or selected_choice_value is None:
            return "back_control", items # Signal to go back, pass the current filtered list
        elif selected_choice_value == "next_page_control":
            current_page += 1
            continue
        elif selected_choice_value == "prev_page_control":
            current_page = max(0, current_page - 1)
            continue
        elif selected_choice_value == "filter_results_control":
            filter_term = questionary.text(f"Enter filter term (current: '{current_filter_term}'):").ask()
            if filter_term is not None:
                new_filter_term = filter_term.strip()
                if new_filter_term:
                    print(f"Applying filter '{new_filter_term}'...", file=sys.stderr)
                    filtered_results_for_next_level = [
                        item for item in items if new_filter_term.lower() in display_func(item).lower()
                    ]
                else:
                    print("Filter cleared. Returning to unfiltered list.", file=sys.stderr)
                    filtered_results_for_next_level = _original_unfiltered_items_for_context
                
                result_value, returned_filtered_list = _filter_and_select_items( # Capture returned list
                    filtered_results_for_next_level,
                    display_func,
                    f"{prompt_message} (Filtered by: '{new_filter_term}' ->)",
                    pagination_limit_config_key,
                    title_for_debug,
                    additional_controls=additional_controls,
                    item_value_extractor=item_value_extractor,
                    _original_unfiltered_items_for_context=_original_unfiltered_items_for_context
                )

                if result_value == "back_control":
                    # If 'back_control' from sub-filter, we need to return the list
                    # that was active *before* the sub-filter was initiated.
                    # This means the calling function needs to re-evaluate its 'items' based on `returned_filtered_list`
                    # from the recursive call.
                    # The immediate `items` parameter to *this* call of `_filter_and_select_items`
                    # is the correct one to pass back up as the 'current filtered list'.
                    return "back_control", items # Pass the current list up
                elif result_value is not None:
                    return result_value, returned_filtered_list # An item or special control was selected, pass the list too
                # If result_value is None (cancelled), continue current loop
                # to show the current (possibly filtered) list at the current page.
                continue # Re-display current filtered list.
            else:
                continue # User cancelled filter text input, re-display current list
        else: # An actual item or an additional control was selected
            return selected_choice_value, items # Return the value and the list that was active when selected