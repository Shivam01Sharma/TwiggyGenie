import { Footer } from "@/components/footer";

/** Every page but the chat, which fills the screen and has no end to scroll to. */
export default function PagesLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      {children}
      <Footer />
    </>
  );
}
