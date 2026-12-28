/** Photos are shown small, so the original never leaves the browser. */
const SIDE = 192;
const MAX_ORIGINAL = 15 * 1024 * 1024;

/** The middle of a picture as a small square, without the place or camera stored in the file. */
export async function smallPhoto(file: File): Promise<string> {
  if (!file.type.startsWith("image/") || file.size > MAX_ORIGINAL) {
    throw new Error("Choose a photo smaller than 15 MB.");
  }
  const picture = await createImageBitmap(file).catch(() => {
    throw new Error("That photo could not be read. Try a JPG or PNG.");
  });
  const side = Math.min(picture.width, picture.height);
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = SIDE;
  const draw = canvas.getContext("2d")!;
  draw.fillStyle = "white";
  draw.fillRect(0, 0, SIDE, SIDE);
  // A little above the middle, where a face usually is.
  const [left, top] = [(picture.width - side) / 2, (picture.height - side) / 3];
  draw.drawImage(picture, left, top, side, side, 0, 0, SIDE, SIDE);
  picture.close();
  return canvas.toDataURL("image/jpeg", 0.85).split(",")[1]!;
}
