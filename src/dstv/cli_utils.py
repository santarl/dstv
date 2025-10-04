# src/dstv/cli_utils.py
import subprocess
import os
import sys
import re
from pathlib import Path
from typing import List, Optional

from . import config # Import config to get player/downloader settings
from .config import ConfigError # Might be raised by config.get_..._settings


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
        else: # Non-blocking (e.g., if we had a non-blocking play option)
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
        subprocess.run(command, check=True) # This will block until MPV closes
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
                command.append("-O") # Use -O for multiple remote filenames
            command += [f"--output-dir={output_dir}"] # curl has output-dir for multiple if -O used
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