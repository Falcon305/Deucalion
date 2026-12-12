import "@fontsource-variable/inter";
import "./styles.css";
export const metadata = { title: "Deucalion · Incident response" };
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
