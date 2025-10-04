# src/dstv/theme.py
from questionary import Style # Corrected: Style is directly from top-level questionary
from colorama import Fore, Back, Style as ColoramaStyle

# Define a custom style for questionary prompts
CUSTOM_STYLE = Style.from_dict({
    'qmark': 'fg:cyan bold',
    'question': 'fg:cyan bold',
    'selected': 'fg:green bold',
    'pointer': 'fg:yellow bold',
    'highlighted': 'fg:yellow bold',
    'answer': 'fg:green bold',
    'text': '',
    'input': '',
    'instruction': 'fg:magenta',
    'long_instruction': 'fg:magenta',
    'skipped': 'fg:magenta',
    'fuzzy_match': 'fg:green bold',
    'separator': 'fg:blue',
    'questionary.prompt': 'fg:yellow',
})