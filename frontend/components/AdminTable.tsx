"use client";

import type { AdminProfileSummary } from "@/lib/api";

interface AdminTableProps {
  profiles: AdminProfileSummary[];
  onDelete: (profile: AdminProfileSummary) => void;
  onEdit?: (profile: AdminProfileSummary) => void;
}

export default function AdminTable({ profiles, onDelete, onEdit }: AdminTableProps) {
  if (profiles.length === 0) {
    return <p>No profiles yet.</p>;
  }

  return (
    <ul className="flex flex-col gap-3">
      {profiles.map((profile) => (
        <li
          key={profile.id}
          data-testid="admin-row"
          className="flex flex-wrap items-center gap-3 rounded border border-gray-300 p-3"
        >
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={profile.cover_photo_url}
            alt={profile.name}
            className="h-16 w-16 rounded object-cover"
          />
          <span className="min-w-0 flex-1 break-words font-medium">{profile.name}</span>
          {!profile.active && (
            <span
              data-testid="inactive-badge"
              className="rounded bg-gray-200 px-2 py-1 text-xs font-semibold uppercase text-gray-700"
            >
              Inactive
            </span>
          )}
          {onEdit && (
            <button
              type="button"
              onClick={() => onEdit(profile)}
              className="touch-target rounded border border-gray-400 px-4 py-2"
            >
              Edit
            </button>
          )}
          <button
            type="button"
            onClick={() => onDelete(profile)}
            aria-label={`Delete ${profile.name}`}
            className="touch-target rounded bg-red-700 px-4 py-2 text-white"
          >
            Delete
          </button>
        </li>
      ))}
    </ul>
  );
}
