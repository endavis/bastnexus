import { useQuery } from "@tanstack/react-query";

async function fetchVersion(): Promise<string> {
  const response = await fetch("/api/v1/health/ready");
  if (!response.ok) throw new Error(`Server answered ${response.status}`);
  const health = (await response.json()) as { version: string };
  return health.version;
}

export function App() {
  const { data, isPending, isError } = useQuery({
    queryKey: ["health"],
    queryFn: fetchVersion,
    refetchInterval: 30_000,
  });

  return (
    <main>
      <h1>BastNexus</h1>
      <p>A self-hosted game library that launches your games</p>
      <p role="status">
        {isPending
          ? "Connecting to the server..."
          : isError
            ? "The server or its database can't be reached. Trying again shortly."
            : `Server ready, version ${data}`}
      </p>
    </main>
  );
}
