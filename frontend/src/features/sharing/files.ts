export const ENDINGS = [".pdf", ".docx", ".pptx", ".xlsx", ".png", ".jpg", ".jpeg"];
const MAX_BYTES = 10 * 1024 * 1024;

/** Why a file cannot be sent at all. The server checks again. */
export function problemWith(file: File, tooBig: string): string | undefined {
  if (!ENDINGS.some((ending) => file.name.toLowerCase().endsWith(ending))) {
    return "Only PDF, Word, PowerPoint, Excel, PNG and JPG files.";
  }
  if (file.size > MAX_BYTES) return `Over 10 MB. ${tooBig}`;
  return file.size === 0 ? "This file is empty." : undefined;
}
