import type { Photo } from "@/lib/api";

interface PhotoStackProps {
  photos: Photo[];
  alt: string;
}

/** Renders photos stacked vertically, in the order received from the API. */
export default function PhotoStack({ photos, alt }: PhotoStackProps) {
  return (
    <div className="flex flex-col gap-2" data-testid="photo-stack">
      {photos.map((photo, index) => (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          key={photo.id}
          src={photo.url}
          alt={`${alt} - photo ${index + 1}`}
          className="w-full h-auto"
        />
      ))}
    </div>
  );
}
