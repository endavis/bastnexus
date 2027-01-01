import { useQuery } from "@tanstack/react-query";
import { useDeferredValue, useState } from "react";

import { api, STORE_NAMES, type Game } from "./api";

function playtime(minutes: number | null) {
  if (minutes === null) return "playtime unknown";
  if (minutes === 0) return "not played";
  if (minutes < 60) return `${minutes} min`;
  return `${Math.round(minutes / 60).toLocaleString()} h`;
}

function GameRow({ game }: { game: Game }) {
  const [sent, setSent] = useState(false);
  const store = STORE_NAMES[game.store];
  // GOG Galaxy can't be told to start a game, only to show it.
  const action = game.store === "gog" ? "Open" : "Play";
  const removed = game.copies.some((copy) => copy.is_mine && copy.removed);

  return (
    <li>
      <div className="row">
        <strong>{game.title}</strong>
        <small>{store}</small>
        <small>
          {game.copies
            .map(
              (copy) =>
                `${copy.is_mine ? "You" : copy.owner}: ${playtime(copy.minutes_played)}`,
            )
            .join(", ")}
        </small>
        {game.launch_url && (
          <a
            className="end"
            href={game.launch_url}
            aria-label={`${action} ${game.title}`}
            onClick={() => setSent(true)}
          >
            {action}
          </a>
        )}
      </div>
      {removed && <small>No longer in your {store} library</small>}
      {sent && (
        <p role="status">
          Sent to {store}.{" "}
          {game.store === "gog" &&
            "GOG Galaxy shows the game's page. Press Play there. "}
          If nothing happens, check that {store} is installed on this PC and
          that your browser may open it. It may also have opened behind this
          window.
        </p>
      )}
    </li>
  );
}

export function Library() {
  const { data, error } = useQuery({
    queryKey: ["library"],
    queryFn: () => api<Game[]>("GET", "/library"),
  });
  const [search, setSearch] = useState("");
  const [onlyMine, setOnlyMine] = useState(false);
  // Keeps typing smooth when the list is long.
  const wanted = useDeferredValue(search).trim().toLowerCase();
  const games = data?.filter(
    (game) =>
      game.title.toLowerCase().includes(wanted) &&
      (!onlyMine || game.copies.some((copy) => copy.is_mine)),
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
          <ul className="list">
            {games.map((game) => (
              <GameRow key={game.id} game={game} />
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
