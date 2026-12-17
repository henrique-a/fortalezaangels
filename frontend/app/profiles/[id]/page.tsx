"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import PhotoStack from "@/components/PhotoStack";
import { ApiError, getProfile, type ProfileDetail } from "@/lib/api";
import { formatPrice } from "@/lib/price";
import { buildWhatsappLink } from "@/lib/whatsapp";

type State =
  | { status: "loading" }
  | { status: "not_found" }
  | { status: "error" }
  | { status: "ready"; profile: ProfileDetail };

export default function ModelPage() {
  const params = useParams<{ id: string }>();
  const id = params?.id;
  const [state, setState] = useState<State>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!id) return;
    let cancelled = false;
    setState({ status: "loading" });
    getProfile(id)
      .then((profile) => {
        if (!cancelled) setState({ status: "ready", profile });
      })
      .catch((err) => {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 404) {
          setState({ status: "not_found" });
        } else {
          setState({ status: "error" });
        }
      });
    return () => {
      cancelled = true;
    };
  }, [id, attempt]);

  if (state.status === "loading") {
    return (
      <main className="mx-auto max-w-2xl p-4">
        <p>Loading...</p>
      </main>
    );
  }

  if (state.status === "not_found") {
    return (
      <main className="mx-auto max-w-2xl p-4">
        <p role="alert">Model not found</p>
      </main>
    );
  }

  if (state.status === "error") {
    return (
      <main className="mx-auto max-w-2xl p-4">
        <p role="alert">Could not load the model.</p>
        <button
          type="button"
          className="touch-target mt-2 rounded border px-4"
          onClick={() => setAttempt((n) => n + 1)}
        >
          Retry
        </button>
      </main>
    );
  }

  const { profile } = state;
  return (
    <main className="mx-auto max-w-2xl p-4">
      <PhotoStack photos={profile.photos} alt={profile.name} />
      <h1 className="mt-4 text-2xl font-bold">{profile.name}</h1>
      <p className="mt-2 whitespace-pre-line">{profile.description}</p>
      <dl className="mt-4 space-y-1">
        <div>
          <dt className="inline font-semibold">Height: </dt>
          <dd className="inline">{profile.height}</dd>
        </div>
        <div>
          <dt className="inline font-semibold">Location: </dt>
          <dd className="inline">{profile.location}</dd>
        </div>
        <div>
          <dt className="inline font-semibold">Phone: </dt>
          <dd className="inline">
            <a
              href={buildWhatsappLink(profile.phone)}
              target="_blank"
              rel="noopener noreferrer"
              className="underline"
            >
              {profile.phone}
            </a>
          </dd>
        </div>
        <div>
          <dt className="inline font-semibold">Price per session: </dt>
          <dd className="inline">{formatPrice(profile.price)}</dd>
        </div>
      </dl>
    </main>
  );
}
