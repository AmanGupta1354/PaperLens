/** The AGPL asks a website to offer its source code to the people who use it. */
export function SourceNote({ className = "" }: { className?: string }) {
  return (
    <p className={`text-sm text-muted ${className}`}>
      PaperLens is free software under the AGPL-3.0 licence.{" "}
      <a href="https://github.com/AmanGupta1354/PaperLens" target="_blank" rel="noreferrer" className="link">
        Get the source code
      </a>
    </p>
  );
}
