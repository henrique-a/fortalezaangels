"use client";

import { useCallback, useEffect, useState } from "react";
import ProfileGrid from "@/components/ProfileGrid";
import { getProfiles, type ProfileSummary } from "@/lib/api";

export default function ProfilesPage() {
  const [profiles, setProfiles] = useState<ProfileSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(false);
    try {
      setProfiles(await getProfiles());
    } catch {
      setError(true);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div className="mx-auto max-w-5xl px-4 py-6">
      <h1 className="mb-4 text-2xl font-semibold">Profiles</h1>
      <ProfileGrid profiles={profiles} loading={loading} error={error} onRetry={load} />
    </div>
  );
}
