import { useCallback, useEffect, useState } from "react";
import { clearStoredState } from "../uiState";
import { App } from "../App";
import { PublicHome } from "./PublicHome";
import {
  configureCognitoAuth,
  currentCognitoAccessToken,
  currentCognitoSession,
  signOutCognito,
} from "../cognitoAuth";

const COGNITO_USER_POOL_ID = import.meta.env.VITE_COGNITO_USER_POOL_ID ?? "";
const COGNITO_APP_CLIENT_ID = import.meta.env.VITE_COGNITO_APP_CLIENT_ID ?? "";

function AuthShell({ title, detail, action }) {
  return (
    <main className="shell auth-shell">
      <section className="panel auth-panel">
        <p className="eyebrow">InternLens</p>
        <h1>{title}</h1>
        <p>{detail}</p>
        {action}
      </section>
    </main>
  );
}

export default function CognitoApp() {
  const [session, setSession] = useState({ loading: true, userId: "", email: "", error: "" });
  const [authMode, setAuthMode] = useState(null);
  const getAccessToken = useCallback((options) => currentCognitoAccessToken(session.userId, options), [session.userId]);
  const handleUnauthorized = useCallback(() => {
    clearStoredState(session.userId);
    setSession((current) => current.userId === session.userId
      ? { loading: false, userId: "", email: "", error: "Your session ended or changed. Please log in again." }
      : current);
    setAuthMode("signIn");
  }, [session.userId]);

  async function restoreSession() {
    const restored = await currentCognitoSession();
    setSession({ loading: false, ...restored, error: "" });
    setAuthMode(null);
  }

  useEffect(() => {
    let cancelled = false;
    if (!configureCognitoAuth({ userPoolId: COGNITO_USER_POOL_ID, userPoolClientId: COGNITO_APP_CLIENT_ID })) {
      setSession({ loading: false, userId: "", email: "", error: "Cognito account settings are incomplete." });
      return undefined;
    }

    currentCognitoSession()
      .then((restored) => {
        if (!cancelled) setSession({ loading: false, ...restored, error: "" });
      })
      .catch(() => {
        if (!cancelled) setSession({ loading: false, userId: "", email: "", error: "" });
      });

    return () => {
      cancelled = true;
    };
  }, []);

  async function handleSignOut() {
    let errorMessage = "";
    try {
      await signOutCognito();
    } catch {
      errorMessage = "Your workspace was closed, but account sign-out could not finish. Please reload and try again.";
    } finally {
      clearStoredState(session.userId);
      setSession({ loading: false, userId: "", email: "", error: errorMessage });
      setAuthMode(null);
    }
  }

  if (session.loading) {
    return <AuthShell title="Opening InternLens" detail="Checking your session." />;
  }

  if (!session.userId) {
    return (
      <PublicHome
        authMode={authMode}
        onOpenAuth={setAuthMode}
        onCloseAuth={() => setAuthMode(null)}
        onAuthenticated={restoreSession}
        errorMessage={session.error}
      />
    );
  }

  return (
    <App
      key={session.userId}
      accountUserId={session.userId}
      getAccessToken={getAccessToken}
      onUnauthorized={handleUnauthorized}
      accountEmail={session.email || "Signed in"}
      onSignOut={handleSignOut}
    />
  );
}
