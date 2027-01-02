/** Shown wherever choosing Gemini sends something to Google. */
export default function GeminiNotice({ sends }: { sends: string }) {
  return (
    <p className="mt-1 text-xs text-slate-500">
      Sends {sends} to Google. On the free tier Google may use it to improve its products and
      people may review it, so leave out personal or confidential information.
    </p>
  );
}
