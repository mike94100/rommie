"""ORM mapping must configure cleanly (ambiguous-FK class of bugs fail fast here)."""

from sqlalchemy.orm import configure_mappers


def test_all_mappers_configure():
    import rommie.models  # noqa: F401  (imports every model module)

    configure_mappers()  # raises on ambiguous FKs / bad back_populates


def test_download_request_relationships_resolve():
    from rommie.models.download import DownloadRequest

    mapper = DownloadRequest.__mapper__
    for rel in ("user", "approver", "game", "source", "download_jobs"):
        assert rel in mapper.relationships, rel
