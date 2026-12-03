import Link from "next/link";

/** Plain not-found page for a deleted or unknown record (ARCH-194): no page frame, no forms, one way out. */
export default function NotFound({ what }: { what: string }) {
  return (
    <main className="mx-auto max-w-md px-4 py-16 text-center">
      <h1 className="text-xl font-semibold">{what} not found</h1>
      <p className="mt-2 text-sm text-stone-600">It may have been deleted, or the link is wrong.</p>
      <Link href="/projects" className="btn mt-6 inline-block">
        Back to projects
      </Link>
    </main>
  );
}
