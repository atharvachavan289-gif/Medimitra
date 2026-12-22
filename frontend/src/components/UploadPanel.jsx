import { useRef, useState } from "react";

const ACCEPT = "image/png,image/jpeg,image/webp,application/pdf";

export default function UploadPanel({ maxMb, aiConfigured, busy, onUpload, signedIn }) {
  const [file, setFile] = useState(null);
  const [title, setTitle] = useState("");
  const [error, setError] = useState("");
  const input = useRef(null);

  function pick(f) {
    setError("");
    if (!f) return setFile(null);
    if (f.size > maxMb * 1024 * 1024) {
      setFile(null);
      return setError(`That file is larger than ${maxMb} MB.`);
    }
    setFile(f);
  }

  return (
    <section className="card stack" aria-labelledby="up-title">
      <h2 id="up-title">Upload a prescription or lab report</h2>
      {!aiConfigured && (
        <div className="banner warn">
          Reading photos needs an AI key on the server, and none is configured. You can still try the sample, and everything
          after reading (checks, schedule, translation of built-in text) works without one.
        </div>
      )}
      <div className={"dropzone" + (file ? " has-file" : "")}
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => { e.preventDefault(); pick(e.dataTransfer.files?.[0]); }}>
        <p><b>{file ? file.name : "Drop a photo or PDF here"}</b></p>
        <button type="button" className="btn secondary" onClick={() => input.current?.click()}>Choose file</button>
        <input ref={input} type="file" accept={ACCEPT} className="sr-only" aria-label="Choose a prescription or report file"
          onChange={(e) => pick(e.target.files?.[0])} />
        <p className="hint">PNG, JPG, WebP or PDF, up to {maxMb} MB. The file is read once and is not kept.</p>
      </div>
      {error && <div className="banner error" role="alert">{error}</div>}
      <div className="field">
        <label htmlFor="title">Title (optional)</label>
        <input id="title" type="text" maxLength={60} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="e.g. Dr Rao, March" />
      </div>
      <div className="row">
        <button className="btn" disabled={!file || busy || !aiConfigured || !signedIn}
          onClick={() => onUpload(file, title.trim())}>
          {busy ? "Reading your document…" : "Read and check"}
        </button>
        {!signedIn && <span className="hint">Sign in to upload your own documents.</span>}
      </div>
    </section>
  );
}
