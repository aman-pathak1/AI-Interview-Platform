export default function Resources() {
  return (
    <div className="animate-fade-in" style={{ maxWidth: '720px' }}>
      <h1 style={{ fontSize: '20px', fontWeight: 500, marginBottom: '8px' }}>Resources</h1>
      <p className="text-secondary" style={{ fontSize: '14px', marginBottom: '24px' }}>
        How this AI Interview System is put together.
      </p>
      <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', fontSize: '14px', lineHeight: 1.6 }}>
        <p>Frontend: Next.js 15 on port 3000.</p>
        <p>Backend: FastAPI on port 8000, proxied through <code>/api</code>.</p>
        <p>Speech: Groq Whisper Large v3 with Hugging Face ASR fallback.</p>
        <p>Questions and reports: Groq LLM using the uploaded resume text.</p>
        <p>Start a new interview from the sidebar, speak answers on camera, then open the generated report.</p>
      </div>
    </div>
  );
}
