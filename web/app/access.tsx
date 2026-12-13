import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { KeyRound, Waves } from "lucide-react";

type User = {
  name: string;
  workspace: string;
  local: boolean;
  role: string;
  starts: boolean;
  reviews: boolean;
  writes: boolean;
};
type Access = {
  user: User;
  signOut: () => void;
  api: (
    path: string,
    body?: object,
    token?: string,
    signal?: AbortSignal,
  ) => Promise<any>;
};
const Context = createContext<Access | null>(null);
export function useAccess() {
  const access = useContext(Context);
  if (!access) throw Error("Missing workspace");
  return access;
}
function request(
  path: string,
  key: string,
  body?: object,
  signal?: AbortSignal,
) {
  return fetch("/api/" + path, {
    cache: "no-store",
    signal,
    method: body ? "POST" : "GET",
    headers: {
      ...(key ? { Authorization: "Bearer " + key } : {}),
      ...(body ? { "Content-Type": "application/json" } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
}
export function AccessGate({ children }: { children: ReactNode }) {
  const [access, set] = useState<Access | null>(null);
  const [loading, wait] = useState(true);
  const [error, fail] = useState("");
  const enter = useCallback(async (key: string, signal?: AbortSignal) => {
    wait(true);
    fail("");
    try {
      const response = await request("session", key, undefined, signal);
      if (response.status === 401 && !key) return;
      if (!response.ok)
        throw Error(
          response.status === 401 || response.status === 403
            ? "This key does not grant dashboard access."
            : "Workspace service unavailable.",
        );
      const user: User = await response.json();
      if (signal?.aborted) return;
      const session: Access = {
        user,
        signOut: () => set((current) => (current === session ? null : current)),
        api: async (path, body, token, abort) => {
          const result = await request(
            path,
            user.local ? token || "" : key,
            body,
            abort,
          );
          if (
            !user.local &&
            (result.status === 401 ||
              result.status === 503 ||
              (result.status === 403 && path === "incidents"))
          )
            session.signOut();
          if (!result.ok)
            throw Error((await result.json()).detail || "Request failed");
          return result.json();
        },
      };
      set(session);
    } catch (e) {
      if (!signal?.aborted)
        fail(
          e instanceof Error
            ? e.message
            : "Unable to reach the workspace service.",
        );
    } finally {
      if (!signal?.aborted) wait(false);
    }
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    enter("", controller.signal);
    return () => controller.abort();
  }, [enter]);
  if (access)
    return <Context.Provider value={access}>{children}</Context.Provider>;
  return (
    <main className="accessGate">
      <section>
        <strong>
          <Waves />
          Deucalion
        </strong>
        <h1>Open a workspace</h1>
        <p>
          Use the personal access key issued for your workspace. Refreshing this
          page signs you out.
        </p>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const key = String(new FormData(e.currentTarget).get("key")).trim();
            e.currentTarget.reset();
            if (key) enter(key);
          }}
        >
          <label htmlFor="key">Workspace key</label>
          <input
            id="key"
            name="key"
            required
            type="password"
            autoComplete="off"
            disabled={loading}
          />
          {error && <p role="alert">{error}</p>}
          <button className="primary" disabled={loading}>
            <KeyRound />
            {loading ? "Connecting…" : "Sign in"}
          </button>
        </form>
      </section>
    </main>
  );
}
