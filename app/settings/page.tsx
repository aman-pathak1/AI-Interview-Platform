export default function Settings() {
  return (
    <div className="animate-fade-in" style={{ maxWidth: '640px' }}>
      <h1 style={{ fontSize: '20px', fontWeight: 500, marginBottom: '8px' }}>Settings</h1>
      <p className="text-secondary" style={{ fontSize: '14px', marginBottom: '24px' }}>
        Runtime configuration is read from the backend <code>.env</code> file.
      </p>
      <div style={{ border: '1px solid var(--border-subtle)', borderRadius: 'var(--radius-lg)', padding: '16px', fontSize: '13px' }}>
        <p style={{ marginBottom: '8px' }}><strong>ASR provider:</strong> Groq Whisper (default)</p>
        <p style={{ marginBottom: '8px' }}><strong>Interview length:</strong> 5 questions</p>
        <p><strong>Supported resumes:</strong> PDF, DOCX, TXT (max 5MB)</p>
      </div>
    </div>
  );
}
