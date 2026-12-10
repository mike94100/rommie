"""Download sources package."""

from rommie.sources.http.lolroms import LOLROMsSource
from rommie.sources.registry import SourceRegistry, get_source_registry
from rommie.sources.torrent.minerva import MinervaSource
from rommie.sources.torrent.qbittorrent import QBittorrentClient

__all__ = [
    "SourceRegistry",
    "get_source_registry",
    "LOLROMsSource",
    "MinervaSource",
    "QBittorrentClient",
]
