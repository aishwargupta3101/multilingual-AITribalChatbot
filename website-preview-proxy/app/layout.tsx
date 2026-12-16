import type { ReactNode } from "react";

export const metadata = {
  title: "Tribal AI Preview",
  description: "Isolated website preview service",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body style={{ margin: 0, fontFamily: "system-ui, sans-serif" }}>
        {children}
      </body>
    </html>
  );
}
