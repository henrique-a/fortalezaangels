import Link from "next/link";
import type { ProfileSummary } from "@/lib/api";

export interface ProfileGridProps {
  profiles: ProfileSummary[];
  loading?: boolean;
  error?: boolean;
  onRetry?: () => void;
}

export default function ProfileGrid({ profiles, loading = false, error = false, onRetry }: ProfileGridProps) {
  if (loading) {
    return (
      <p role="status" className="py-8 text-center text-gray-600">
        Loading...
      </p>
    );
  }

  if (error) {
    return (
      <div role="alert" className="flex flex-col items-center gap-3 py-8 text-center">
        <p className="text-red-700">Could not load profiles.</p>
        <button
          type="button"
          onClick={onRetry}
          className="touch-target rounded bg-gray-900 px-4 text-white"
        >
          Retry
        </button>
      </div>
    );
  }

  if (profiles.length === 0) {
    return <p className="py-8 text-center text-gray-600">No profiles available</p>;
  }

  return (
    <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
      {profiles.map((profile) => (
        <li key={profile.id} className="min-w-0">
          <Link href={`/profiles/${profile.id}`} className="block max-w-full">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={profile.cover_photo_url}
              alt={profile.name}
              className="aspect-[3/4] w-full max-w-full rounded object-cover"
            />
            <span className="mt-1 block truncate text-sm font-medium">{profile.name}</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}
