"""The stores' own pictures, for games without a cover from IGDB."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from bastnexus.server import igdb as igdb_module
from bastnexus.server.artwork import Artwork
from bastnexus.server.metadata import Metadata
from bastnexus.server.settings import Settings

from .conftest import FakeEpic, FakeGog, FakeIgdb, FakePictures, FakeSteam, Stores, connect

JPEG = b"\xff\xd8\xff\xe0 a picture"
PNG = b"\x89PNG\r\n\x1a\n a picture"
WEBP = b"RIFF1234WEBP a picture"
HASH = "5863f214" * 8
ASSETS = {
    "asset_url_format": "steam/apps/1/${FILENAME}?t=17",
    "library_capsule": "0abc/library_600x900.jpg",
    "header": "header.jpg",
}


@pytest.fixture(autouse=True)
def fast(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(igdb_module, "_PAUSE_SECONDS", 0)


def fetch(client: TestClient) -> None:
    """Fetch what is due, without waiting for the schedule."""
    artwork: Artwork = client.app.state.artwork  # type: ignore[attr-defined]
    assert client.portal is not None
    client.portal.call(artwork.fetch_due)


def use_igdb(client: TestClient) -> None:
    """Set IGDB up and look games up there."""
    body = {"client_id": "app1", "client_secret": "igdbsecret"}
    assert client.put("/api/v1/settings/igdb", json=body).status_code == 204
    metadata: Metadata = client.app.state.metadata  # type: ignore[attr-defined]
    assert client.portal is not None
    client.portal.call(metadata.look_up_due)


def picture(client: TestClient, title: str = "Portal") -> bytes | None:
    """Return the picture that *client* sees for a game."""
    games: list[dict[str, Any]] = client.get("/api/v1/library").json()
    (cover,) = [game["cover"] for game in games if game["title"] == title]
    return client.get(f"/api/v1/library/covers/{cover}").content if cover else None


@pytest.fixture
def portal(stores: Stores, steam: FakeSteam, pictures: FakePictures) -> Stores:
    """A Steam library with one game that has both pictures."""
    stores.own("steam", "Portal")
    steam.assets[1] = ASSETS
    pictures.images = {"library_600x900": JPEG, "header": PNG}
    stores.sync("steam")
    return stores


def test_steam_pictures_work_without_igdb(portal: Stores, pictures: FakePictures) -> None:
    fetch(portal.client)
    fetch(portal.client)

    assert picture(portal.client) == JPEG
    assert pictures.fetched == [
        "https://shared.steamstatic.com/store_item_assets/steam/apps/1/0abc/library_600x900.jpg?t=17"
    ]


def test_the_wide_picture_is_second_choice(portal: Stores, pictures: FakePictures) -> None:
    del pictures.images["library_600x900"]
    fetch(portal.client)
    assert picture(portal.client) == PNG


def test_gog_and_epic_pictures(
    stores: Stores, gog: FakeGog, epic: FakeEpic, pictures: FakePictures
) -> None:
    stores.own("gog", "Hades")
    gog.box_art["1"] = f"https://images.gog-statics.com/{HASH}.png"
    stores.own("epic", "Control")
    epic.catalog["item2"]["keyImages"] = [
        {"type": "DieselGameBox", "url": "https://cdn1.epicgames.com/wide.jpg"},
        {"type": "DieselGameBoxTall", "url": "https://cdn1.epicgames.com/a tall.png"},
    ]
    pictures.images = {"_glx_vertical_cover.jpg": JPEG, "a%20tall.png?w=": WEBP}
    stores.sync("gog", "epic")

    fetch(stores.client)

    assert picture(stores.client, "Hades") == JPEG
    assert picture(stores.client, "Control") == WEBP


@pytest.mark.parametrize(
    "address",
    ["http://cdn1.epicgames.com/a.jpg", "https://cdn1.epicgames.com.evil.test/a.jpg", None, ""],
)
def test_epic_pictures_come_only_from_epic(
    stores: Stores, epic: FakeEpic, pictures: FakePictures, address: str | None
) -> None:
    stores.own("epic", "Control")
    epic.catalog["item1"]["keyImages"] = [{"type": "DieselGameBoxTall", "url": address}]
    stores.sync("epic")
    fetch(stores.client)
    assert picture(stores.client, "Control") is None
    assert pictures.fetched == []


@pytest.mark.parametrize("address", [None, "https://images.gog-statics.com/../x.jpg", "//evil/x"])
def test_games_without_box_art_at_gog(
    stores: Stores, gog: FakeGog, pictures: FakePictures, address: str | None
) -> None:
    stores.own("gog", "Hades")
    if address:
        gog.box_art["1"] = address
    stores.sync("gog")
    fetch(stores.client)
    assert picture(stores.client, "Hades") is None
    assert pictures.fetched == []


@pytest.mark.parametrize("image", [b"<svg onload=alert(1)>", JPEG + bytes(1_000_000)])
def test_only_small_pictures_are_kept(portal: Stores, pictures: FakePictures, image: bytes) -> None:
    pictures.images = {"": image}
    fetch(portal.client)
    fetch(portal.client)
    assert picture(portal.client) is None
    assert len(pictures.fetched) == 2  # both pictures, and not again


@pytest.mark.parametrize(
    ("image", "kind"), [(JPEG, "image/jpeg"), (PNG, "image/png"), (WEBP, "image/webp")]
)
def test_pictures_say_what_they_are(
    portal: Stores, pictures: FakePictures, image: bytes, kind: str
) -> None:
    pictures.images = {"": image}
    fetch(portal.client)
    (game,) = portal.games()
    answer = portal.client.get(f"/api/v1/library/covers/{game['cover']}")
    assert answer.headers["Content-Type"] == kind
    assert answer.headers["X-Content-Type-Options"] == "nosniff"


def test_igdb_covers_come_first(portal: Stores, igdb: FakeIgdb, pictures: FakePictures) -> None:
    igdb.add(1, "Portal", (1, "1"), cover={"id": 5, "image_id": "co1x7d"})
    igdb.images["co1x7d"] = JPEG + b"from IGDB"
    use_igdb(portal.client)
    fetch(portal.client)
    assert picture(portal.client) == JPEG + b"from IGDB"
    assert pictures.fetched == []


def test_igdb_covers_replace_store_pictures(
    portal: Stores, igdb: FakeIgdb, empty_database: Settings
) -> None:
    fetch(portal.client)
    igdb.add(1, "Portal", (1, "1"), cover={"id": 5, "image_id": "co1x7d"})
    igdb.images["co1x7d"] = JPEG + b"from IGDB"

    use_igdb(portal.client)
    assert picture(portal.client) == JPEG + b"from IGDB"
    fetch(portal.client)

    with connect(empty_database) as connection:
        assert connection.execute("SELECT image_id FROM covers").fetchall() == [("co1x7d",)]


@pytest.mark.parametrize("known", [True, False])
def test_store_pictures_fill_the_gaps_of_igdb(
    portal: Stores, igdb: FakeIgdb, *, known: bool
) -> None:
    """IGDB doesn't know the game, or has lost its cover."""
    if known:
        igdb.add(1, "Portal", (1, "1"), cover={"id": 5, "image_id": "gone"})
    use_igdb(portal.client)
    fetch(portal.client)
    assert picture(portal.client) == JPEG


def test_waits_for_igdb(portal: Stores, igdb: FakeIgdb, pictures: FakePictures) -> None:
    igdb.status = 500
    use_igdb(portal.client)
    fetch(portal.client)
    assert pictures.fetched == []


def test_one_failing_store_does_not_stop_the_others(
    portal: Stores, gog: FakeGog, pictures: FakePictures
) -> None:
    portal.own("gog", "Hades")
    gog.box_art["2"] = f"https://images.gog-statics.com/{HASH}.png"
    portal.sync("gog")
    pictures.images["gog"] = JPEG
    pictures.failing = {"steam": 503}

    fetch(portal.client)
    assert picture(portal.client, "Hades") == JPEG
    assert picture(portal.client) is None

    pictures.failing = {}
    fetch(portal.client)
    assert picture(portal.client) == JPEG


def test_private_games_do_not_lend_their_picture(
    portal: Stores, sam: TestClient, pictures: FakePictures
) -> None:
    """Sam sees the game at GOG, which has no picture, but not that Eric also has it on Steam."""
    portal.own("gog", "Portal")
    portal.sync("gog")
    fetch(portal.client)
    assert pictures.fetched
    accounts = portal.client.get("/api/v1/stores").json()["accounts"]
    (on_steam,) = [account["id"] for account in accounts if account["store"] == "steam"]
    path = f"/api/v1/stores/accounts/{on_steam}"
    assert picture(sam) == JPEG

    assert portal.client.patch(path, json={"is_private": True}).status_code < 300

    assert picture(sam) is None
    assert picture(portal.client) == JPEG
