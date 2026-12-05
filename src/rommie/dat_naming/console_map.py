"""Console to DAT source mapping."""

# Mapping of console/platform to default DAT source
CONSOLE_DAT_MAP: dict[str, str] = {
    # Nintendo
    "nes": "no-intro",
    "famicom": "no-intro",
    "fds": "no-intro",
    "snes": "no-intro",
    "super famicom": "no-intro",
    "n64": "no-intro",
    "gamecube": "redump",
    "wii": "redump",
    "wiiu": "redump",
    "game boy": "no-intro",
    "game boy color": "no-intro",
    "game boy advance": "no-intro",
    "nintendo ds": "no-intro",
    "nintendo 3ds": "no-intro",
    "nintendo switch": "no-intro",
    "virtual boy": "no-intro",
    "pokémon mini": "no-intro",
    
    # Sega
    "master system": "no-intro",
    "game gear": "no-intro",
    "genesis": "no-intro",
    "mega drive": "no-intro",
    "sega cd": "redump",
    "mega cd": "redump",
    "32x": "no-intro",
    "saturn": "redump",
    "dreamcast": "redump",
    "sg-1000": "no-intro",
    
    # Sony
    "playstation": "redump",
    "ps1": "redump",
    "playstation 2": "redump",
    "ps2": "redump",
    "playstation 3": "redump",
    "ps3": "redump",
    "playstation portable": "redump",
    "psp": "redump",
    "playstation vita": "redump",
    "psvita": "redump",
    
    # Microsoft
    "xbox": "redump",
    "xbox 360": "redump",
    "xbox one": "redump",
    
    # Atari
    "atari 2600": "no-intro",
    "atari 5200": "no-intro",
    "atari 7800": "no-intro",
    "atari lynx": "no-intro",
    "atari jaguar": "no-intro",
    "jaguar cd": "redump",
    
    # NEC
    "pc engine": "no-intro",
    "turbo grafx-16": "no-intro",
    "pc-fx": "redump",
    "supergrafx": "no-intro",
    
    # SNK
    "neo geo": "no-intro",
    "neo geo cd": "redump",
    "neo geo pocket": "no-intro",
    "neo geo pocket color": "no-intro",
    
    # Bandai
    "wonderswan": "no-intro",
    "wonderswan color": "no-intro",
    
    # Commodore
    "c64": "tosec",
    "commodore 64": "tosec",
    "amiga": "tosec",
    "amiga cd32": "redump",
    
    # Sinclair
    "zx spectrum": "tosec",
    "zx spectrum +3": "tosec",
    
    # Amstrad
    "amstrad cpc": "tosec",
    
    # MSX
    "msx": "no-intro",
    "msx2": "no-intro",
    "msx2+": "no-intro",
    "msx turbo r": "no-intro",
    
    # Other
    "3do": "redump",
    "cd-i": "redump",
    "gizmondo": "redump",
    "n-gage": "redump",
    "pocketstation": "no-intro",
    
    # Arcade (MAME)
    "arcade": "no-intro",
    "mame": "no-intro",
    
    # Computers (TOSEC)
    "dos": "tosec",
    "windows": "tosec",
    "mac": "tosec",
    "linux": "tosec",
}


def get_dat_source_for_console(console: str, default: str = "no-intro") -> str:
    """Get the default DAT source for a console.
    
    Args:
        console: Console name (case-insensitive)
        default: Default source if console not found
    
    Returns:
        DAT source name ('no-intro', 'redump', 'tosec')
    """
    normalized = console.lower().strip()
    return CONSOLE_DAT_MAP.get(normalized, default)


def get_all_consoles_for_source(source: str) -> list[str]:
    """Get all consoles mapped to a specific DAT source."""
    return [console for console, src in CONSOLE_DAT_MAP.items() if src == source]


# Reverse mapping for reference
SOURCE_CONSOLES: dict[str, list[str]] = {
    "no-intro": get_all_consoles_for_source("no-intro"),
    "redump": get_all_consoles_for_source("redump"),
    "tosec": get_all_consoles_for_source("tosec"),
}