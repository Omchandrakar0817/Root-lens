"use client";

import { useEffect } from "react";
import { Button, ErrorState } from "@/components/ui";

export default function ErrorPage({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <main id="main" className="container-x flex min-h-[60vh] items-center py-16">
      <div className="w-full max-w-xl">
        <ErrorState message="The page could not be loaded. No application data was changed." />
        <Button className="mt-4" onClick={reset}>Try again</Button>
      </div>
    </main>
  );
}
