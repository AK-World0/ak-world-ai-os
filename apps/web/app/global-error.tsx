"use client";

export default function GlobalError({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <html lang="en">
      <body>
        <main style={{ minHeight: "100vh", display: "grid", placeItems: "center", padding: 24, fontFamily: "Inter, system-ui, sans-serif" }}>
          <div style={{ maxWidth: 560, textAlign: "center" }}>
            <p style={{ fontSize: 12, fontWeight: 700, letterSpacing: ".12em", textTransform: "uppercase" }}>AK World AI Business OS</p>
            <h1 style={{ marginTop: 12, fontSize: 28 }}>The application hit an unexpected error</h1>
            <p style={{ marginTop: 12, lineHeight: 1.6, opacity: .72 }}>A global safety boundary stopped the failed render. Retry the application shell.</p>
            <button type="button" onClick={reset} style={{ marginTop: 24, minHeight: 40, padding: "0 18px", border: 0, borderRadius: 12, background: "#1747cb", color: "white", fontWeight: 700, cursor: "pointer" }}>Try again</button>
          </div>
        </main>
      </body>
    </html>
  );
}
