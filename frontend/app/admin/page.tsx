"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import AdminTable from "@/components/AdminTable";
import ConfirmDialog from "@/components/ConfirmDialog";
import ProfileForm from "@/components/ProfileForm";
import {
  AdminProfileSummary,
  ProfileDetail,
  deleteProfile,
  getAdminProfile,
  getAdminProfiles,
} from "@/lib/api";
import { clearToken, getToken, isTokenExpired } from "@/lib/auth";

export default function AdminPage() {
  const router = useRouter();
  const [authorized, setAuthorized] = useState(false);
  const [profiles, setProfiles] = useState<AdminProfileSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [pendingDelete, setPendingDelete] = useState<AdminProfileSummary | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const [formMode, setFormMode] = useState<"closed" | "create" | "edit">("closed");
  const [editing, setEditing] = useState<ProfileDetail | null>(null);
  const [editError, setEditError] = useState<string | null>(null);
  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setProfiles(await getAdminProfiles());
    } catch {
      setError("Unable to load profiles.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const token = getToken();
    if (isTokenExpired(token)) {
      clearToken();
      router.replace("/admin/login");
      return;
    }
    setAuthorized(true);
    void load();
  }, [router, load]);

  async function confirmDelete() {
    if (!pendingDelete || deleting) return;
    const target = pendingDelete;
    setDeleting(true);
    setDeleteError(null);
    try {
      await deleteProfile(target.id);
      setProfiles((current) => current.filter((l) => l.id !== target.id));
      setPendingDelete(null);
    } catch {
      setDeleteError("Unable to delete the profile. Please try again.");
      setPendingDelete(null);
    } finally {
      setDeleting(false);
    }
  }

  async function startEdit(summary: AdminProfileSummary) {
    setEditError(null);
    try {
      const detail = await getAdminProfile(summary.id);
      setEditing(detail);
      setFormMode("edit");
    } catch {
      setEditError("Unable to load the profile for editing.");
    }
  }

  function closeForm() {
    setFormMode("closed");
    setEditing(null);
  }

  function handleSaved(saved: ProfileDetail) {
    const summary: AdminProfileSummary = {
      id: saved.id,
      name: saved.name,
      cover_photo_url: saved.cover_photo_url,
      active: saved.active,
    };
    setProfiles((current) =>
      current.some((l) => l.id === summary.id)
        ? current.map((l) => (l.id === summary.id ? summary : l))
        : [summary, ...current],
    );
    closeForm();
  }

  if (!authorized) return null;

  return (
    <section className="mx-auto w-full max-w-4xl px-4 py-8">
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold">Management</h1>
        {formMode === "closed" && (
          <button
            type="button"
            onClick={() => {
              setEditError(null);
              setFormMode("create");
            }}
            className="touch-target rounded bg-black px-4 py-2 text-white"
          >
            Add profile
          </button>
        )}
      </div>
      {editError && (
        <p role="alert" className="mb-4 text-sm text-red-700">
          {editError}
        </p>
      )}
      {formMode === "create" && <ProfileForm onSaved={handleSaved} onCancel={closeForm} />}
      {formMode === "edit" && editing && (
        <ProfileForm
          key={editing.id}
          profile={editing}
          onSaved={handleSaved}
          onCancel={closeForm}
        />
      )}
      {deleteError && (
        <p role="alert" className="mb-4 text-sm text-red-700">
          {deleteError}
        </p>
      )}
      {loading && <p>Loading...</p>}
      {!loading && error && (
        <div role="alert">
          <p className="mb-2 text-red-700">{error}</p>
          <button
            type="button"
            onClick={() => void load()}
            className="touch-target rounded border border-gray-400 px-4 py-2"
          >
            Retry
          </button>
        </div>
      )}
      {!loading && !error && (
        <AdminTable
          profiles={profiles}
          onDelete={(profile) => setPendingDelete(profile)}
          onEdit={(profile) => void startEdit(profile)}
        />
      )}
      <ConfirmDialog
        open={pendingDelete !== null}
        title="Delete profile"
        message={
          pendingDelete
            ? `Delete "${pendingDelete.name}"? This cannot be undone.`
            : ""
        }
        confirmLabel="Delete"
        busy={deleting}
        onConfirm={() => void confirmDelete()}
        onCancel={() => setPendingDelete(null)}
      />
    </section>
  );
}
