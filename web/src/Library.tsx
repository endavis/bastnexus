import { useQuery } from "@tanstack/react-query";
import { useDeferredValue, useState } from "react";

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

function Details({ game }: { game: Game }) {
  const facts = [game.released?.slice(0, 4), ...game.genres].filter(Boolean);
  return (
    <>
      {facts.length > 0 && (
        <div>
          <small>{facts.join(", ")}</small>
        </div>
      )}
      {game.summary && (
        <details>
          <summary aria-label={`About ${game.title}`}>About</summary>
          <p>{game.summary}</p>
        </details>
      )}
    </>
  );
}

/** What an admin can do about a game that was matched wrongly, or not at all. */
function FixMatch({
  game,
  joining,
  onJoin,
}: {
  game: Game;
  joining: Game | null;
  onJoin: (game: Game | null) => void;
}) {
  const join = useChange(async (first: Game) => {
    await api("POST", `/library/games/${first.id}/join`, {
      other_id: game.id,
    });
    onJoin(null);
  });
  const separate = useChange((entry: Entry) =>
    api("POST", `/library/entries/${entry.id}/separate`),
  );
  const error = join.error ?? separate.error;

  if (joining) {
    return (
      <>
        {joining.id !== game.id && (
          <button
            disabled={join.isPending}
            aria-label={`${game.title} is the same game`}
            onClick={() => join.mutate(joining)}
          >
            This one
          </button>
        )}
        {error && <p role="alert">{error.message}</p>}
      </>
    );
  }
  return (
    <details>
      <summary aria-label={`Fix match of ${game.title}`}>Fix match</summary>
      <div className="row">
        <button onClick={() => onJoin(game)}>Join with another game</button>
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
      {error && <p role="alert">{error.message}</p>}
    </details>
  );
}

export function Library({ isAdmin }: { isAdmin: boolean }) {
  const { data, error } = useQuery({
    queryKey: ["library"],
    queryFn: () => api<Game[]>("GET", "/library"),
  });
  const [search, setSearch] = useState("");
  const [onlyMine, setOnlyMine] = useState(false);
  const [joining, setJoining] = useState<Game | null>(null);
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
              <span>Which game is the same as {joining.title}?</span>
              <button onClick={() => setJoining(null)}>Cancel</button>
            </div>
          )}
          <ul className="list">
            {games.map((game) => (
              <li key={game.id}>
                <strong>{game.title}</strong>
                <Details game={game} />
                {game.entries.map((entry) => (
                  <EntryRow key={entry.id} entry={entry} title={game.title} />
                ))}
                {isAdmin && (
                  <FixMatch game={game} joining={joining} onJoin={setJoining} />
                )}
              </li>
            ))}
          </ul>
          {data.some((game) => game.released || game.summary) && (
            <small>
              Game details from{" "}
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
