import { lazy, Suspense } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/dm-sans";
import "./styles.css";
import { App } from "./App";

const mode = (import.meta.env.VITE_AUTH_MODE ?? "dev").trim().toLowerCase();
const CognitoApp = lazy(() => import("./auth/CognitoApp"));

function Root() {
  if (mode === "dev") return <App />;
  if (mode !== "cognito") return <p role="alert">Invalid VITE_AUTH_MODE. Choose dev or cognito.</p>;
  return (
    <Suspense fallback={<p className="loading" role="status">Opening InternLens…</p>}>
      <CognitoApp />
    </Suspense>
  );
}

createRoot(document.getElementById("root")).render(<Root />);
