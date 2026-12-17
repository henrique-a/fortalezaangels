import { SITE_EMAIL, SITE_WHATSAPP_NUMBER } from "@/lib/config";

// Local helper: the shared buildWhatsappLink (lib/whatsapp.ts) is added in task 7.2.
function whatsappHref(number: string): string {
  return `https://wa.me/${number.replace(/\D/g, "")}`;
}

export default function Footer() {
  return (
    <footer className="w-full border-t border-gray-200 bg-gray-50">
      <div className="mx-auto flex max-w-5xl flex-col gap-6 px-4 py-8 sm:flex-row sm:justify-between">
        <div className="flex max-w-md flex-col gap-3">
          {/* Logo slot: replace /logo-placeholder.svg with a static asset. */}
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src="/logo-placeholder.svg"
            alt="Site logo"
            width={120}
            height={40}
            className="h-10 w-auto"
          />
          <p className="text-sm text-gray-600">
            A directory of models. Browse the profiles and get in touch
            directly through WhatsApp.
          </p>
        </div>
        <div className="flex flex-col gap-2">
          <h2 className="text-sm font-semibold uppercase tracking-wide">
            Contact
          </h2>
          <a
            href={whatsappHref(SITE_WHATSAPP_NUMBER)}
            className="touch-target justify-start text-sm underline"
            target="_blank"
            rel="noopener noreferrer"
          >
            WhatsApp: {SITE_WHATSAPP_NUMBER}
          </a>
          <a
            href={`mailto:${SITE_EMAIL}`}
            className="touch-target justify-start break-all text-sm underline"
          >
            {SITE_EMAIL}
          </a>
        </div>
      </div>
    </footer>
  );
}
