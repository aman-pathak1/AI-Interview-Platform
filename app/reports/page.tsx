"use client";

import React, { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { HistoryRecord, apiClient } from '../../services/apiClient';

export default function ReportsIndex() {
  const router = useRouter();
  const [records, setRecords] = useState<HistoryRecord[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiClient.getHistory()
      .then(setRecords)
      .catch((err) => setError(err.message || 'Failed to load reports.'))
      .finally(() => setIsLoading(false));
  }, []);

  return (
    <div className="animate-fade-in" style={{ maxWidth: '880px' }}>
      <h1 style={{ fontSize: '20px', fontWeight: 500, marginBottom: '8px' }}>Reports</h1>
      <p className="text-secondary" style={{ fontSize: '14px', marginBottom: '24px' }}>
        Open a completed session to view the evaluation report.
      </p>

      {isLoading && <p className="text-secondary">Loading reports...</p>}
      {error && <p style={{ color: '#dc2626' }}>{error}</p>}
      {!isLoading && !error && records.length === 0 && (
        <p className="text-secondary" style={{ fontSize: '13px' }}>No reports yet. Complete an interview to generate one.</p>
      )}

      <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
        {records.slice().reverse().map((record) => (
          <button
            key={record.id}
            onClick={() => router.push(`/reports/${record.id}`)}
            style={{
              textAlign: 'left',
              padding: '14px 16px',
              border: '1px solid var(--border-subtle)',
              borderRadius: 'var(--radius-lg)',
              background: 'var(--bg-surface)',
            }}
          >
            <div style={{ fontWeight: 500 }}>{record.role} · {record.company}</div>
            <div className="text-secondary" style={{ fontSize: '12px', marginTop: '4px' }}>
              {record.date} · {record.status} · Score {record.score ?? '--'}
            </div>
          </button>
        ))}
      </div>
    </div>
  );
}
