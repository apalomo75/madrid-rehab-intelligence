import L from "leaflet";
import { read } from "./data";

// Leave room for clicks, lists and other visitors on the shared API.
export class ParcelTiles extends L.GridLayer {
  private jobs = new Map<HTMLImageElement, AbortController>();
  private static queue: (() => void)[] = [];
  private static active = 0;

  constructor(
    private path: string,
    options: L.GridLayerOptions,
  ) {
    super(options);
    this.on("tileunload", ({ tile }: L.TileEvent) => {
      const image = tile as HTMLImageElement;
      this.jobs.get(image)?.abort();
      this.jobs.delete(image);
      if (image.src) URL.revokeObjectURL(image.src);
    });
  }

  private static pump() {
    while (ParcelTiles.active < 4 && ParcelTiles.queue.length)
      ParcelTiles.queue.shift()!();
  }

  protected createTile(coords: L.Coords, done: L.DoneCallback) {
    const image = new Image();
    image.alt = "";
    const job = new AbortController();
    this.jobs.set(image, job);
    ParcelTiles.queue.push(() => {
      if (job.signal.aborted) return;
      ParcelTiles.active++;
      read(
        L.Util.template(this.path, coords),
        job.signal,
        (r) => r.blob(),
        true,
      )
        .then(async (blob) => {
          if (job.signal.aborted) return;
          image.src = URL.createObjectURL(blob);
          await image.decode();
          if (!job.signal.aborted) done(undefined, image);
        })
        .catch((error) => {
          if (!job.signal.aborted) done(error, image);
        })
        .finally(async () => {
          // Give the browser time to retire the cancelled transport before
          // replacing this slot during a filter or municipality change.
          if (job.signal.aborted)
            await new Promise((resolve) => setTimeout(resolve, 120));
          ParcelTiles.active--;
          ParcelTiles.pump();
        });
    });
    ParcelTiles.pump();
    return image;
  }
}
