import { Activity } from "lucide-react";
import { type FormEvent, useState } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { useLogin } from "../../api/queries";
import { safeNext } from "../../safeNext";

export function LoginPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const login = useLogin();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");

  function submit(event: FormEvent) {
    event.preventDefault();
    login.mutate(
      { username, password },
      { onSuccess: () => navigate(safeNext(params.get("next")), { replace: true }) },
    );
  }

  return (
    <main className="oo-login" id="main">
      <div className="oo-login__card">
        <p className="oo-brand">
          <Activity aria-hidden="true" size={18} strokeWidth={2.5} /> OpenOps
        </p>
        <h1 className="oo-title">Sign in to OpenOps</h1>
        <form onSubmit={submit} noValidate>
          <div aria-live="polite">
            {login.error && (
              <p role="alert" className="oo-alert oo-tone-crit">
                {login.error.message}
              </p>
            )}
          </div>
          <div className="oo-field">
            <label htmlFor="username">Username</label>
            <input
              id="username"
              autoComplete="username"
              required
              value={username}
              onChange={(e) => setUsername(e.target.value)}
            />
          </div>
          <div className="oo-field">
            <label htmlFor="password">Password</label>
            <input
              id="password"
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>
          <button type="submit" className="oo-button oo-button--primary" disabled={login.isPending}>
            Sign in
          </button>
        </form>
      </div>
    </main>
  );
}
