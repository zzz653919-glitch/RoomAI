import "./globals.css";

export const metadata = { title: "Atelier — Local AI Interior Designer" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
