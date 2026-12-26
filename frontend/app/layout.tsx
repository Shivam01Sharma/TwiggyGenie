import type { Metadata, Viewport } from "next";
import { Baloo_2, Mukta } from "next/font/google";
import { cookies } from "next/headers";
import { ArtSprite } from "@/components/art/art";
import { Motion } from "@/components/motion";
import "./globals.css";

// Both families are drawn for Latin and Devanagari, since Genie also answers in Hindi.
const baloo = Baloo_2({ variable: "--font-baloo", subsets: ["latin", "latin-ext", "devanagari"] });
const mukta = Mukta({
  variable: "--font-mukta",
  weight: ["400", "600", "700"],
  subsets: ["latin", "latin-ext", "devanagari"],
});

export const metadata: Metadata = {
  title: { default: "Twiggy Genie: make a wish, make it happen", template: "%s · Twiggy Genie" },
  description:
    "Tell Genie what you feel like eating. It checks your diet and allergies, and orders only after you say yes.",
  openGraph: { siteName: "Twiggy Genie", type: "website", locale: "en_IN" },
  twitter: { card: "summary_large_image" },
};
export const viewport: Viewport = {
  // For the insets of phones with a notch, and so that Android's keyboard makes the page smaller.
  viewportFit: "cover",
  interactiveWidget: "resizes-content",
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#faf6ec" },
    { media: "(prefers-color-scheme: dark)", color: "#121813" },
  ],
};

export default async function RootLayout({ children }: LayoutProps<"/">) {
  const theme = (await cookies()).get("theme")?.value;
  return (
    <html
      lang="en"
      data-theme={theme === "light" || theme === "dark" ? theme : undefined}
      className={`${baloo.variable} ${mukta.variable} antialiased`}
      suppressHydrationWarning
    >
      <body className="min-h-dvh">
        <ArtSprite />
        <Motion />
        {children}
      </body>
    </html>
  );
}
