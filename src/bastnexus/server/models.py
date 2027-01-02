"""The database tables."""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from uuid import UUID, uuid4, uuid7

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Index,
    LargeBinary,
    MetaData,
    String,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """The base of every table. Fixed constraint names let migrations refer to them."""

    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


def _enum(values: type[StrEnum], name: str) -> Enum:
    """Store the values as text with a check, which is easier to extend than a database type."""
    return Enum(
        values,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=20,
        values_callable=lambda members: [member.value for member in members],
    )


class Role(StrEnum):
    """What a user may do."""

    ADMIN = "admin"
    MEMBER = "member"


class User(Base):
    """A person with an account."""

    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    username: Mapped[str]
    password_hash: Mapped[str]
    role: Mapped[Role] = mapped_column(_enum(Role, "role"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# "Eric" and "eric" are the same person.
Index("uq_users_username_lower", func.lower(User.username), unique=True)


class LoginSession(Base):
    """A browser where a user is signed in."""

    __tablename__ = "sessions"

    token_hash: Mapped[bytes] = mapped_column(LargeBinary, primary_key=True)
    """Only a hash, so a copy of the database can't be used to sign in."""
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)

    user: Mapped[User] = relationship()


class ServerSecret(Base):
    """A secret that belongs to the whole server, encrypted."""

    __tablename__ = "server_secrets"

    name: Mapped[str] = mapped_column(primary_key=True)
    value: Mapped[bytes] = mapped_column(LargeBinary)


class Store(StrEnum):
    """Where games are bought."""

    STEAM = "steam"
    EPIC = "epic"
    GOG = "gog"


class StoreAccount(Base):
    """A user's account at a store."""

    __tablename__ = "store_accounts"
    __table_args__ = (UniqueConstraint("store", "external_id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    store: Mapped[Store] = mapped_column(_enum(Store, "store"))
    external_id: Mapped[str]
    """The store's own ID for the account, such as a 17-digit Steam ID."""
    name: Mapped[str]
    credentials: Mapped[bytes | None] = mapped_column(LargeBinary)
    """What renews the sign-in at the store, encrypted. Steam doesn't need any."""
    is_private: Mapped[bool] = mapped_column(server_default=false(), default=False)
    """Hides the account's games from everyone else."""
    synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    """The last complete sync."""
    sync_error: Mapped[str | None]
    """Why the sync after that failed, for the user to read."""
    sync_tried_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    """When the last sync ended, whether it worked or not."""

    user: Mapped[User] = relationship()


class Game(Base):
    """A game, whichever stores sell it."""

    __tablename__ = "games"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)


class IgdbGame(Base):
    """What IGDB says about a game. Its IDs are IGDB's."""

    __tablename__ = "igdb_games"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    name: Mapped[str]
    summary: Mapped[str]
    released: Mapped[date | None]
    genres: Mapped[list[str]] = mapped_column(ARRAY(String))
    cover: Mapped[str | None]
    """The ``image_id`` of its cover."""


class Cover(Base):
    """A cover from IGDB or a store, kept here so that browsers never have to ask there."""

    __tablename__ = "covers"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    """Random: IGDB's own ID would let anyone test whether a private account has a game."""
    image_id: Mapped[str] = mapped_column(unique=True)
    """IGDB's ID for it, or the address of a store's picture."""
    image: Mapped[bytes | None] = mapped_column(LargeBinary)
    """Empty when IGDB has none after all."""


class StoreGame(Base):
    """A game as one store sells it, shared by everyone who owns it there."""

    __tablename__ = "store_games"
    __table_args__ = (UniqueConstraint("store", "store_id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    store: Mapped[Store] = mapped_column(_enum(Store, "store"))
    store_id: Mapped[str]
    title: Mapped[str]
    game_id: Mapped[UUID | None] = mapped_column(ForeignKey("games.id"), index=True)
    """Empty only until it is matched, which happens in the same transaction."""
    match_key: Mapped[str | None] = mapped_column(index=True)
    """The title when it was matched, reduced to what has to be the same."""
    separated: Mapped[bool] = mapped_column(default=False, server_default=false())
    """An admin made this a game of its own, so it is never joined automatically."""
    igdb_id: Mapped[int | None] = mapped_column(ForeignKey("igdb_games.id"), index=True)
    igdb_tried_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    artwork: Mapped[str | None]
    """The ``image_id`` of the store's picture. Empty when it has none, or IGDB has a cover."""
    artwork_tried_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class StoreCopy(Base):
    """A game that a store account owns."""

    __tablename__ = "store_copies"

    account_id: Mapped[UUID] = mapped_column(
        ForeignKey("store_accounts.id", ondelete="CASCADE"), primary_key=True
    )
    game_id: Mapped[UUID] = mapped_column(
        ForeignKey("store_games.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    minutes_played: Mapped[int | None]
    """Empty when the store doesn't say."""
    last_played_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    """When a complete sync first came back without the game."""

    account: Mapped[StoreAccount] = relationship()
    game: Mapped[StoreGame] = relationship()


class EpicItem(Base):
    """What Epic's catalog says about an item, kept because asking takes one request each."""

    __tablename__ = "epic_items"

    namespace: Mapped[str] = mapped_column(primary_key=True)
    item_id: Mapped[str] = mapped_column(primary_key=True)
    title: Mapped[str]
    is_game: Mapped[bool]
    windows_app: Mapped[str | None]
    picture: Mapped[str | None]
    """The address of its box art."""
