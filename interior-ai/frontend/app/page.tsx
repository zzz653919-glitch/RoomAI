import Link from "next/link";

const features = [
  ["Private by design", "Your photos are processed and stored on your own computer."],
  ["Keeps your room", "ControlNet follows your walls and windows. Selected-area edits leave every other pixel untouched."],
  ["No subscriptions", "Open-weight models. No API keys, no credits, no accounts elsewhere."],
  ["Precise tools", "Replace furniture, repaint walls, change floors, lighting and curtains."],
  ["Compare & keep", "Before/after slider, variations, projects and downloads."],
  ["Plain-language requests", "Describe what you want and a local AI plans the design."],
];

export default function Landing() {
  return (
    <div>
      <header className="mx-auto flex max-w-6xl items-center justify-between p-5">
        <span className="text-xl font-bold text-brand">◆ Atelier</span>
        <Link href="/login" className="btn-soft">Sign in</Link>
      </header>
      <section className="rise mx-auto max-w-3xl px-5 py-16 text-center md:py-24">
        <span className="rounded-full bg-lavender px-4 py-1.5 text-sm font-medium text-brand">Runs entirely on your computer</span>
        <h1 className="mt-6 text-4xl font-extrabold tracking-tight md:text-6xl">Redesign your room from a single photo</h1>
        <p className="mx-auto mt-5 max-w-xl text-lg text-muted">Upload a picture, pick a style, say what you want. Local AI does the rest.</p>
        <Link href="/designer" className="btn mt-8 !px-7 !py-3 !text-base">Start designing</Link>
      </section>
      <section className="mx-auto grid max-w-6xl gap-4 px-5 pb-20 sm:grid-cols-2 lg:grid-cols-3">
        {features.map(([title, text]) => (
          <div key={title} className="card">
            <h2 className="font-semibold">{title}</h2>
            <p className="mt-1.5 text-sm text-muted">{text}</p>
          </div>
        ))}
      </section>
    </div>
  );
}
