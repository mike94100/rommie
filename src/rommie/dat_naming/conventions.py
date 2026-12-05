"""DAT naming convention implementations."""

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional


@dataclass
class ParsedDATName:
    """Parsed components of a DAT name."""
    name: str
    region: Optional[str] = None
    revision: Optional[str] = None
    version: Optional[str] = None
    disc: Optional[str] = None
    side: Optional[str] = None
    language: Optional[str] = None
    developer: Optional[str] = None
    publisher: Optional[str] = None
    year: Optional[str] = None
    flags: list[str] = None
    
    def __post_init__(self):
        if self.flags is None:
            self.flags = []


class DATNamingConvention(ABC):
    """Base class for DAT naming conventions."""
    
    @property
    @abstractmethod
    def name(self) -> str:
        """Convention name (e.g., 'no-intro', 'redump', 'tosec')."""
        pass
    
    @property
    @abstractmethod
    def pattern(self) -> str:
        """Regex pattern for validating names."""
        pass
    
    @abstractmethod
    def parse(self, filename: str) -> Optional[ParsedDATName]:
        """Parse a filename into components."""
        pass
    
    @abstractmethod
    def format(self, parsed: ParsedDATName, extension: str = "") -> str:
        """Format parsed components back into a filename."""
        pass
    
    def validate(self, filename: str) -> bool:
        """Validate filename against convention pattern."""
        return bool(re.match(self.pattern, filename, re.IGNORECASE))
    
    def extract_base_name(self, filename: str) -> str:
        """Extract base name without extension."""
        return filename.rsplit(".", 1)[0] if "." in filename else filename


class NoIntroNaming(DATNamingConvention):
    """No-Intro naming convention.
    
    Format: Game Name (Region) (Rev X) (Additional).ext
    Examples:
        - Super Mario Bros. (USA).nes
        - Sonic the Hedgehog (Europe) (Rev 1).md
        - Pokemon Red (USA) (SGB Enhanced).gb
    """
    
    @property
    def name(self) -> str:
        return "no-intro"
    
    @property
    def pattern(self) -> str:
        return r"^.+\(.+\).*$"
    
    # Region codes
    REGIONS = [
        "USA", "Europe", "Japan", "World", "Asia", "Australia", "Brazil",
        "Canada", "China", "France", "Germany", "Hong Kong", "Italy",
        "Korea", "Netherlands", "Russia", "Spain", "Sweden", "Taiwan",
        "Argentina", "Chile", "Denmark", "Finland", "Greece", "India",
        "Mexico", "Norway", "Poland", "Portugal", "Saudi Arabia", "South Africa",
    ]
    
    def parse(self, filename: str) -> Optional[ParsedDATName]:
        base = self.extract_base_name(filename)
        
        # Pattern: Name (Region) (Rev X) (Flags...)
        # Regions are in parentheses, flags in parentheses
        pattern = r"^(.+?)\s+(\([^)]+\))+.*$"
        match = re.match(pattern, base)
        if not match:
            return None
        
        name_part = match.group(1).strip()
        remaining = base[len(match.group(1)):].strip()
        
        parsed = ParsedDATName(name=name_part)
        
        # Extract parenthetical groups
        paren_pattern = r"\(([^)]+)\)"
        groups = re.findall(paren_pattern, remaining)
        
        for group in groups:
            group = group.strip()
            # Check for region
            if group in self.REGIONS:
                parsed.region = group
            # Check for revision
            elif group.lower().startswith("rev "):
                parsed.revision = group[4:].strip()
            # Check for version
            elif group.lower().startswith("v") and group[1:].replace(".", "").isdigit():
                parsed.version = group
            # Check for flags
            else:
                parsed.flags.append(group)
        
        return parsed
    
    def format(self, parsed: ParsedDATName, extension: str = "") -> str:
        parts = [parsed.name]
        
        if parsed.region:
            parts.append(f"({parsed.region})")
        if parsed.revision:
            parts.append(f"(Rev {parsed.revision})")
        if parsed.version:
            parts.append(f"({parsed.version})")
        for flag in parsed.flags:
            parts.append(f"({flag})")
        
        result = " ".join(parts)
        if extension:
            result += f".{extension.lstrip('.')}"
        return result


class RedumpNaming(DATNamingConvention):
    """Redump naming convention (for optical media).
    
    Format: Game Name (Region) (Disc X) (Side X) (Additional).ext
    Examples:
        - Final Fantasy VII (USA) (Disc 1).iso
        - Metal Gear Solid (Europe) (Disc 1) (Side A).cue
        - Gran Turismo 2 (USA) (Disc 1) (En,Fr,De,Es,It).iso
    """
    
    @property
    def name(self) -> str:
        return "redump"
    
    @property
    def pattern(self) -> str:
        return r"^.+\(.+\).*$"
    
    REGIONS = [
        "USA", "Europe", "Japan", "World", "Asia", "Australia", "Brazil",
        "Canada", "China", "France", "Germany", "Hong Kong", "Italy",
        "Korea", "Netherlands", "Russia", "Spain", "Sweden", "Taiwan",
    ]
    
    def parse(self, filename: str) -> Optional[ParsedDATName]:
        base = self.extract_base_name(filename)
        
        pattern = r"^(.+?)\s+(\([^)]+\))+.*$"
        match = re.match(pattern, base)
        if not match:
            return None
        
        name_part = match.group(1).strip()
        remaining = base[len(match.group(1)):].strip()
        
        parsed = ParsedDATName(name=name_part)
        
        paren_pattern = r"\(([^)]+)\)"
        groups = re.findall(paren_pattern, remaining)
        
        for group in groups:
            group = group.strip()
            # Check for region
            if group in self.REGIONS:
                parsed.region = group
            # Check for disc
            elif group.lower().startswith("disc "):
                parsed.disc = group[5:].strip()
            # Check for side
            elif group.lower().startswith("side "):
                parsed.side = group[5:].strip()
            # Check for language
            elif re.match(r"^[A-Z]{2}(,[A-Z]{2})*$", group):
                parsed.flags.append(f"Lang: {group}")
            # Check for revision
            elif group.lower().startswith("rev "):
                parsed.revision = group[4:].strip()
            # Other flags
            else:
                parsed.flags.append(group)
        
        return parsed
    
    def format(self, parsed: ParsedDATName, extension: str = "") -> str:
        parts = [parsed.name]
        
        if parsed.region:
            parts.append(f"({parsed.region})")
        if parsed.disc:
            parts.append(f"(Disc {parsed.disc})")
        if parsed.side:
            parts.append(f"(Side {parsed.side})")
        if parsed.revision:
            parts.append(f"(Rev {parsed.revision})")
        for flag in parsed.flags:
            parts.append(f"({flag})")
        
        result = " ".join(parts)
        if extension:
            result += f".{extension.lstrip('.')}"
        return result


class TOSECNaming(DATNamingConvention):
    """TOSEC naming convention.
    
    Format: Game Name (Year)(Publisher)[Flags].ext
    Examples:
        - Super Mario Bros. (1985)(Nintendo)[!].nes
        - Sonic the Hedgehog (1991)(Sega)[a1].md
        - Elite (1984)(Acornsoft)[h].ssd
    """
    
    @property
    def name(self) -> str:
        return "tosec"
    
    @property
    def pattern(self) -> str:
        return r"^.+\(\d{4}\)\([^)]+\)\[.+\].*$"
    
    # TOSEC flags
    FLAGS = {
        "!": "Verified good dump",
        "a": "Alternate version",
        "b": "Bad dump",
        "h": "Hack",
        "o": "Overdump",
        "p": "Pirate",
        "t": "Trained",
        "T": "Translation",
        "x": "Bad checksum",
        "f": "Fixed",
        "v": "Virus",
        "b": "Beta",
    }
    
    def parse(self, filename: str) -> Optional[ParsedDATName]:
        base = self.extract_base_name(filename)
        
        # Pattern: Name (Year)(Publisher)[Flags]
        pattern = r"^(.+?)\s*\((\d{4})\)\(([^)]+)\)\[([^\]]+)\]"
        match = re.match(pattern, base)
        if not match:
            return None
        
        parsed = ParsedDATName(
            name=match.group(1).strip(),
            year=match.group(2),
            publisher=match.group(3).strip(),
        )
        
        flags_str = match.group(4)
        # Parse individual flags
        for flag in flags_str:
            if flag in self.FLAGS:
                parsed.flags.append(f"{flag}: {self.FLAGS[flag]}")
            else:
                parsed.flags.append(flag)
        
        # Check for additional parenthetical info after flags
        remaining = base[match.end():].strip()
        if remaining:
            paren_pattern = r"\(([^)]+)\)"
            for group in re.findall(paren_pattern, remaining):
                parsed.flags.append(group)
        
        return parsed
    
    def format(self, parsed: ParsedDATName, extension: str = "") -> str:
        parts = [parsed.name]
        
        if parsed.year:
            parts.append(f"({parsed.year})")
        if parsed.publisher:
            parts.append(f"({parsed.publisher})")
        
        # Format flags
        flag_chars = []
        for flag in parsed.flags:
            # Try to extract single-char flag
            if ": " in flag:
                char = flag.split(": ")[0]
                if len(char) == 1:
                    flag_chars.append(char)
        
        if flag_chars:
            parts.append(f"[{''.join(flag_chars)}]")
        
        result = " ".join(parts)
        if extension:
            result += f".{extension.lstrip('.')}"
        return result


# Convention instances
NO_INTRO = NoIntroNaming()
REDUMP = RedumpNaming()
TOSEC = TOSECNaming()


def get_convention(source: str) -> DATNamingConvention:
    """Get naming convention by source name."""
    source = source.lower()
    if source == "no-intro":
        return NO_INTRO
    elif source == "redump":
        return REDUMP
    elif source == "tosec":
        return TOSEC
    else:
        raise ValueError(f"Unknown DAT source: {source}")


def enforce_dat_name(
    filename: str,
    source: str,
    extension: str = "",
) -> str:
    """Enforce DAT naming convention on a filename.
    
    Args:
        filename: Original filename
        source: DAT source ('no-intro', 'redump', 'tosec')
        extension: File extension (optional)
    
    Returns:
        Filename conforming to the convention
    """
    convention = get_convention(source)
    
    # If already valid, return as-is
    if convention.validate(filename):
        return filename
    
    # Try to parse and reformat
    parsed = convention.parse(filename)
    if parsed:
        return convention.format(parsed, extension)
    
    # If parsing fails, return sanitized original
    from rommie.utils.paths import sanitize_filename
    base = sanitize_filename(filename.rsplit(".", 1)[0] if "." in filename else filename)
    ext = extension or (filename.rsplit(".", 1)[1] if "." in filename else "")
    return f"{base}.{ext}" if ext else base


def parse_dat_name(filename: str, source: str) -> Optional[ParsedDATName]:
    """Parse a filename using the specified DAT convention."""
    convention = get_convention(source)
    return convention.parse(filename)