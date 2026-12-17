import Link from "next/link";
import { SITE_WHATSAPP_NUMBER } from "@/lib/config";
import { buildWhatsappLink } from "@/lib/whatsapp";

export default function HomePage() {
  return (
    <section className="mx-auto flex max-w-2xl flex-col items-center gap-6 px-4 py-16 text-center">
      <h1 className="text-3xl font-bold sm:text-4xl">Model Listing Site</h1>
      <p className="text-base text-gray-700 sm:text-lg">
        Browse our profiles of models and contact them directly through
        WhatsApp. Want to be listed? Get in touch with us.
      </p>
      <div className="flex w-full flex-col gap-3 sm:w-auto sm:flex-row">
        <Link
          href="/profiles"
          className="touch-target inline-flex items-center justify-center rounded bg-black px-6 py-3 text-white"
        >
          View profiles
        </Link>
        <a
          href={buildWhatsappLink(SITE_WHATSAPP_NUMBER)}
          className="touch-target inline-flex items-center justify-center rounded border border-black px-6 py-3"
        >
          Advertise
        </a>
      </div>
    </section>
  );
}
