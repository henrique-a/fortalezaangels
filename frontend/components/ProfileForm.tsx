"use client";
import { ChangeEvent, FormEvent, useState } from "react";
import {
  ApiError,
  ProfileDetail,
  createProfile,
  updateProfile,
} from "@/lib/api";

interface ExistingPhotoItem {
  key: string;
  kind: "existing";
  id: number;
  url: string;
}

interface NewPhotoItem {
  key: string;
  kind: "new";
  file: File;
  url: string;
}

type PhotoItem = ExistingPhotoItem | NewPhotoItem;

export interface ProfileFormProps {
  /** When provided the form is in edit mode and pre-filled with this profile. */
  profile?: ProfileDetail;
  onSaved: (profile: ProfileDetail) => void;
  onCancel: () => void;
}

/** Extracts readable messages from a FastAPI 422 response body. */
export function extractErrorMessages(body: unknown): string[] {
  if (!body || typeof body !== "object") return [];
  const detail = (body as { detail?: unknown }).detail;
  if (typeof detail === "string") return [detail];
  if (Array.isArray(detail)) {
    return detail.map((entry) => {
      if (entry && typeof entry === "object") {
        const { loc, msg } = entry as { loc?: unknown; msg?: unknown };
        const field =
          Array.isArray(loc) && loc.length > 0 ? String(loc[loc.length - 1]) : "";
        const text = typeof msg === "string" ? msg : "Invalid value";
        return field ? `${field}: ${text}` : text;
      }
      return String(entry);
    });
  }
  return [];
}

let keyCounter = 0;
function nextKey(prefix: string): string {
  keyCounter += 1;
  return `${prefix}-${keyCounter}`;
}

function initialPhotos(profile?: ProfileDetail): PhotoItem[] {
  if (!profile) return [];
  return [...profile.photos]
    .sort((a, b) => a.position - b.position)
    .map((p) => ({ key: `existing-${p.id}`, kind: "existing" as const, id: p.id, url: p.url }));
}

function initialCoverKey(profile?: ProfileDetail): string | null {
  if (!profile) return null;
  const cover = profile.photos.find((p) => p.url === profile.cover_photo_url);
  return cover ? `existing-${cover.id}` : null;
}

export default function ProfileForm({ profile, onSaved, onCancel }: ProfileFormProps) {
  const isEdit = profile !== undefined;
  const [name, setName] = useState(profile?.name ?? "");
  const [description, setDescription] = useState(profile?.description ?? "");
  const [height, setHeight] = useState(profile?.height ?? "");
  const [location, setLocation] = useState(profile?.location ?? "");
  const [phone, setPhone] = useState(profile?.phone ?? "");
  const [price, setPrice] = useState(
    profile?.price !== null && profile?.price !== undefined ? String(profile.price) : "",
  );
  const [clearPrice, setClearPrice] = useState(false);
  const [active, setActive] = useState(profile?.active ?? true);
  const [photos, setPhotos] = useState<PhotoItem[]>(() => initialPhotos(profile));
  const [removedIds, setRemovedIds] = useState<number[]>([]);
  const [coverKey, setCoverKey] = useState<string | null>(() => initialCoverKey(profile));
  const [errors, setErrors] = useState<string[]>([]);
  const [submitting, setSubmitting] = useState(false);

  function handleFiles(event: ChangeEvent<HTMLInputElement>) {
    const selected = Array.from(event.target.files ?? []);
    if (selected.length === 0) return;
    const added: NewPhotoItem[] = selected.map((file) => ({
      key: nextKey("new"),
      kind: "new",
      file,
      url:
        typeof URL !== "undefined" && typeof URL.createObjectURL === "function"
          ? URL.createObjectURL(file)
          : "",
    }));
    setPhotos((current) => [...current, ...added]);
    event.target.value = "";
  }

  function removePhoto(item: PhotoItem) {
    setPhotos((current) => current.filter((p) => p.key !== item.key));
    if (item.kind === "existing") {
      setRemovedIds((current) => [...current, item.id]);
    } else if (item.url && typeof URL.revokeObjectURL === "function") {
      URL.revokeObjectURL(item.url);
    }
    if (coverKey === item.key) setCoverKey(null);
  }

  function movePhoto(index: number, delta: -1 | 1) {
    setPhotos((current) => {
      const target = index + delta;
      if (target < 0 || target >= current.length) return current;
      const next = [...current];
      [next[index], next[target]] = [next[target], next[index]];
      return next;
    });
  }

  function buildFormData(): FormData {
    const form = new FormData();
    form.append("name", name.trim());
    form.append("description", description.trim());
    form.append("height", height.trim());
    form.append("location", location.trim());
    form.append("phone", phone.trim());
    form.append("active", active ? "true" : "false");

    const newItems = photos.filter((p): p is NewPhotoItem => p.kind === "new");
    newItems.forEach((p) => form.append("files", p.file));
    const tokenFor = (item: PhotoItem): string =>
      item.kind === "existing" ? String(item.id) : `new:${newItems.indexOf(item)}`;

    if (isEdit) {
      if (clearPrice) {
        form.append("clear_price", "true");
      } else if (price.trim() !== "") {
        form.append("price", price.trim());
      }
      form.append("remove_photo_ids", JSON.stringify(removedIds));
      form.append(
        "photo_order",
        JSON.stringify(
          photos.map((p) => (p.kind === "existing" ? p.id : `new:${newItems.indexOf(p)}`)),
        ),
      );
      const cover = photos.find((p) => p.key === coverKey);
      if (cover) form.append("cover", tokenFor(cover));
    } else {
      if (price.trim() !== "") form.append("price", price.trim());
      const coverIndex = newItems.findIndex((p) => p.key === coverKey);
      if (coverIndex >= 0) form.append("cover_index", String(coverIndex));
    }
    return form;
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting) return;
    setErrors([]);
    if (photos.length === 0) {
      setErrors(["At least one photo is required."]);
      return;
    }
    setSubmitting(true);
    try {
      const saved = isEdit
        ? await updateProfile(profile.id, buildFormData())
        : await createProfile(buildFormData());
      onSaved(saved);
    } catch (err) {
      if (err instanceof ApiError && err.status === 422) {
        const messages = extractErrorMessages(err.body);
        setErrors(messages.length > 0 ? messages : ["The submitted data is invalid."]);
      } else {
        setErrors(["Unable to save the profile. Please try again."]);
      }
    } finally {
      setSubmitting(false);
    }
  }

  const inputClass = "w-full rounded border border-gray-400 px-3 py-2";

  return (
    <form
      onSubmit={(e) => void handleSubmit(e)}
      aria-label={isEdit ? "Edit profile" : "Add profile"}
      className="mb-8 flex flex-col gap-4 rounded border border-gray-300 p-4"
    >
      <h2 className="text-xl font-semibold">{isEdit ? "Edit profile" : "Add profile"}</h2>

      {errors.length > 0 && (
        <ul role="alert" className="list-disc pl-5 text-sm text-red-700">
          {errors.map((message, i) => (
            <li key={i}>{message}</li>
          ))}
        </ul>
      )}

      <label className="flex flex-col gap-1">
        <span>Name</span>
        <input className={inputClass} value={name} onChange={(e) => setName(e.target.value)} required />
      </label>
      <label className="flex flex-col gap-1">
        <span>Description</span>
        <textarea
          className={inputClass}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          required
        />
      </label>
      <label className="flex flex-col gap-1">
        <span>Height</span>
        <input className={inputClass} value={height} onChange={(e) => setHeight(e.target.value)} required />
      </label>
      <label className="flex flex-col gap-1">
        <span>Location</span>
        <input className={inputClass} value={location} onChange={(e) => setLocation(e.target.value)} required />
      </label>
      <label className="flex flex-col gap-1">
        <span>Phone</span>
        <input className={inputClass} value={phone} onChange={(e) => setPhone(e.target.value)} required />
      </label>
      <label className="flex flex-col gap-1">
        <span>Price</span>
        <input
          className={inputClass}
          type="number"
          min="0"
          step="0.01"
          value={price}
          disabled={clearPrice}
          onChange={(e) => setPrice(e.target.value)}
        />
      </label>
      {isEdit && (
        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            checked={clearPrice}
            onChange={(e) => setClearPrice(e.target.checked)}
          />
          <span>Clear price</span>
        </label>
      )}
      <label className="flex items-center gap-2">
        <input type="checkbox" checked={active} onChange={(e) => setActive(e.target.checked)} />
        <span>Active</span>
      </label>

      <label className="flex flex-col gap-1">
        <span>Add photos</span>
        <input
          type="file"
          multiple
          accept="image/jpeg,image/png,image/webp"
          onChange={handleFiles}
          data-testid="photo-input"
        />
      </label>

      {photos.length > 0 && (
        <ul className="flex flex-col gap-2" aria-label="Photos">
          {photos.map((item, index) => (
            <li
              key={item.key}
              data-testid="photo-item"
              className="flex flex-wrap items-center gap-2 rounded border border-gray-300 p-2"
            >
              {item.url && (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={item.url}
                  alt={`Photo ${index + 1}`}
                  className="h-16 w-16 rounded object-cover"
                />
              )}
              <label className="flex items-center gap-1">
                <input
                  type="radio"
                  name="cover"
                  checked={coverKey === item.key}
                  onChange={() => setCoverKey(item.key)}
                />
                <span>Cover</span>
              </label>
              <button
                type="button"
                className="touch-target rounded border border-gray-400 px-3 py-2"
                onClick={() => movePhoto(index, -1)}
                disabled={index === 0}
                aria-label={`Move photo ${index + 1} up`}
              >
                Up
              </button>
              <button
                type="button"
                className="touch-target rounded border border-gray-400 px-3 py-2"
                onClick={() => movePhoto(index, 1)}
                disabled={index === photos.length - 1}
                aria-label={`Move photo ${index + 1} down`}
              >
                Down
              </button>
              <button
                type="button"
                className="touch-target rounded border border-red-700 px-3 py-2 text-red-700"
                onClick={() => removePhoto(item)}
                aria-label={`Remove photo ${index + 1}`}
              >
                Remove
              </button>
            </li>
          ))}
        </ul>
      )}

      <div className="flex gap-3">
        <button
          type="submit"
          disabled={submitting}
          className="touch-target rounded bg-black px-4 py-2 text-white disabled:opacity-50"
        >
          {submitting ? "Saving..." : "Save"}
        </button>
        <button
          type="button"
          onClick={onCancel}
          className="touch-target rounded border border-gray-400 px-4 py-2"
        >
          Cancel
        </button>
      </div>
    </form>
  );
}
