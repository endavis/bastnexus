import { useQuery } from "@tanstack/react-query";
import { useDeferredValue, useEffect, useRef, useState } from "react";

import { api, STORE_NAMES, useChange, type Entry, type Game } from "./api";

function playtime(minutes: number | null) {
  if (minutes === null) return "playtime unknown";
  if (minutes === 0) return "not played";
  if (minutes < 60) return `${minutes} min`;
  return `${Math.round(minutes / 60).toLocaleString()} h`;
}

function EntryRow({ entry, title }: { entry: Entry; title: string }) {
  const [sent, setSent] = useState(false);
  const store = STORE_NAMES[entry.store];
  // GOG Galaxy can't be told to start a game, only to show it.
  const action = entry.store === "gog" ? "Open" : "Play";
  const removed = entry.copies.some((copy) => copy.is_mine && copy.removed);

  return (
    <>
      <div className="row">
        <small>
          {store}
          {entry.title !== title && ` (${entry.title})`}:{" "}
          {entry.copies
            .map(
              (copy) =>
                `${copy.is_mine ? "You" : copy.owner}, ${playtime(copy.minutes_played)}`,
            )
            .join("; ")}
        </small>
        {entry.launch_url && (
          <a
            className="end"
            href={entry.launch_url}
            aria-label={`${action} ${title} with ${store}`}
            onClick={() => setSent(true)}
          >
            {action} with {store}
          </a>
        )}
      </div>
      {removed && <small>No longer in your {store} library</small>}
      {sent && (
        <p role="status">
          Sent to {store}.{" "}
          {entry.store === "gog" &&
            "GOG Galaxy shows the game's page. Press Play there. "}
          If nothing happens, check that {store} is installed on this PC and
          that your browser may open it. It may also have opened behind this
          window.
        </p>
      )}
    </>
  );
}

/** What an admin can do about a game that was matched wrongly, or not at all. */
function FixMatch({ game, onJoin }: { game: Game; onJoin: () => void }) {
  const separate = useChange((entry: Entry) =>
    api("POST", `/library/entries/${entry.id}/separate`),
  );

  return (
    <details>
      <summary>Fix match</summary>
      <div className="row">
        <button onClick={onJoin}>Join with another game</button>
        {game.entries.length > 1 &&
          game.entries.map((entry) => (
            <button
              key={entry.id}
              disabled={separate.isPending}
              onClick={() => separate.mutate(entry)}
            >
              Separate {STORE_NAMES[entry.store]}
              {entry.title !== game.title && ` (${entry.title})`}
            </button>
          ))}
      </div>
      {separate.error && <p role="alert">{separate.error.message}</p>}
    </details>
  );
}

function GameDialog({
  game,
  isAdmin,
  onJoin,
  onClose,
}: {
  game: Game;
  isAdmin: boolean;
  onJoin: () => void;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => dialog.current?.showModal(), []);
  const facts = [game.released?.slice(0, 4), ...game.genres].filter(Boolean);

  return (
    <dialog ref={dialog} aria-labelledby="game-title" onClose={onClose}>
      <div className="row">
        <h3 id="game-title">{game.title}</h3>
        <button className="end" onClick={() => dialog.current?.close()}>
          Close
        </button>
      </div>
      {facts.length > 0 && <p>{facts.join(", ")}</p>}
      {game.entries.map((entry) => (
        <EntryRow key={entry.id} entry={entry} title={game.title} />
      ))}
      {game.summary && <p>{game.summary}</p>}
      {isAdmin && <FixMatch game={game} onJoin={onJoin} />}
    </dialog>
  );
}

export function Library({ isAdmin }: { isAdmin: boolean }) {
  const { data, error } = useQuery({
    queryKey: ["library"],
    queryFn: () => api<Game[]>("GET", "/library"),
  });
  const [search, setSearch] = useState("");
  const [onlyMine, setOnlyMine] = useState(false);
  const [openId, setOpenId] = useState<string | null>(null);
  const [joining, setJoining] = useState<Game | null>(null);
  const join = useChange(async ([first, other]: [Game, Game]) => {
    await api("POST", `/library/games/${first.id}/join`, {
      other_id: other.id,
    });
    setJoining(null);
  });
  const open = data?.find((game) => game.id === openId);

  function choose(game: Game) {
    if (!joining) setOpenId(game.id);
    else if (
      window.confirm(`Join ${joining.title} and ${game.title} for everyone?`)
    )
      join.mutate([joining, game]);
  }

  // Keeps typing smooth when the list is long.
  const wanted = useDeferredValue(search).trim().toLowerCase();
  const games = data?.filter(
    (game) =>
      game.entries.some((entry) =>
        entry.title.toLowerCase().includes(wanted),
      ) &&
      (!onlyMine ||
        game.entries.some((entry) =>
          entry.copies.some((copy) => copy.is_mine),
        )),
  );

  return (
    <section>
      <h2>Library</h2>
      {error && <p role="alert">{error.message}</p>}
      {data?.length === 0 && (
        <p>No games yet. Connect a store on the Stores page.</p>
      )}
      {data && data.length > 0 && games && (
        <>
          <div className="row">
            <input
              type="search"
              aria-label="Search games"
              placeholder="Search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
            <label>
              <input
                type="checkbox"
                checked={onlyMine}
                onChange={(event) => setOnlyMine(event.target.checked)}
              />
              Only my games
            </label>
            <span>
              {games.length} {games.length === 1 ? "game" : "games"}
            </span>
          </div>
          {joining && (
            <div className="row banner" role="status">
              <span>Choose the game that is the same as {joining.title}.</span>
              <button onClick={() => setJoining(null)}>Cancel</button>
              {join.error && <span role="alert">{join.error.message}</span>}
            </div>
          )}
          <ul className="covers">
            {games.map((game) => (
              <li key={game.id}>
                <button
                  disabled={join.isPending || joining?.id === game.id}
                  onClick={() => choose(game)}
                >
                  {game.cover ? (
                    <img
                      src={`/api/v1/library/covers/${game.cover}`}
                      alt=""
                      loading="lazy"
                      onLoad={({ currentTarget: image }) =>
                        image.classList.toggle(
                          "wide",
                          image.naturalWidth > image.naturalHeight,
                        )
                      }
                    />
                  ) : (
                    <span className="no-cover" />
                  )}
                  {game.title}
                </button>
              </li>
            ))}
          </ul>
          {open && (
            <GameDialog
              key={open.id}
              game={open}
              isAdmin={isAdmin}
              onJoin={() => {
                setOpenId(null);
                setJoining(open);
              }}
              onClose={() => setOpenId(null)}
            />
          )}
          {data.some((game) => game.released || game.summary) && (
            <small>
              Covers and details from{" "}
              <a href="https://www.igdb.com" target="_blank" rel="noreferrer">
                IGDB.com
              </a>
            </small>
          )}
        </>
      )}
    </section>
  );
}
