"use client";

import React, { useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { ArrowRight } from 'lucide-react';
import { TrendChart } from '../../components/ui/TrendChart';
import { HistoryRecord, apiClient } from '../../services/apiClient';
import styles from './Overview.module.css';

export default function Dashboard() {
  const router = useRouter();
  const [interviews, setInterviews] = useState<HistoryRecord[]>([]);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    apiClient.getHistory()
      .then(setInterviews)
      .catch(() => setInterviews([]))
      .finally(() => setIsLoading(false));
  }, []);

  const scored = interviews.filter((item) => typeof item.score === 'number');
  const averageScore = scored.length
    ? Math.round(scored.reduce((sum, item) => sum + (item.score || 0), 0) / scored.length)
    : 0;

  const trend = useMemo(
    () => interviews.slice(-8).map((item, index) => ({
      date: item.date || `S${index + 1}`,
      score: item.score || 0,
    })),
    [interviews]
  );

  const breakdown = [
    { category: 'Completed sessions', score: interviews.filter((i) => i.status === 'Completed').length },
    { category: 'In progress', score: interviews.filter((i) => i.status !== 'Completed').length },
    { category: 'Average score', score: averageScore },
  ];

  return (
    <div className="animate-fade-in">
      <header className={styles.header}>
        <div>
          <h1 className={styles.title}>Good Evening</h1>
          <p className={styles.subtitle}>Your interview performance at a glance.</p>
        </div>
        <Link href="/interview/new" className={styles.primaryAction}>
          Start new interview <ArrowRight size={14} />
        </Link>
      </header>

      <div className={styles.metricsGrid}>
        <div className={styles.metricCard}>
          <div className={styles.metricLabel}>Interviews</div>
          <div className={styles.metricValue}>{isLoading ? '--' : interviews.length}</div>
        </div>
        <div className={styles.metricCard}>
          <div className={styles.metricLabel}>Average Score</div>
          <div className={styles.metricValue}>{isLoading ? '--' : averageScore || '--'}</div>
        </div>
        <div className={styles.metricCard}>
          <div className={styles.metricLabel}>Completed</div>
          <div className={styles.metricValue}>{isLoading ? '--' : interviews.filter((i) => i.status === 'Completed').length}</div>
        </div>
        <div className={styles.metricCard}>
          <div className={styles.metricLabel}>In Progress</div>
          <div className={styles.metricValue}>{isLoading ? '--' : interviews.filter((i) => i.status !== 'Completed').length}</div>
        </div>
      </div>

      <section className={styles.section}>
        <h2 className={styles.sectionHeader}>Performance Trend</h2>
        <div className={styles.trendContainer}>
          {trend.length > 0 ? (
            <TrendChart data={trend} height={160} />
          ) : (
            <p className="text-secondary" style={{ fontSize: '13px' }}>Complete an interview to see your score trend.</p>
          )}
        </div>
      </section>

      <div className={styles.columns}>
        <section className={styles.section}>
          <h2 className={styles.sectionHeader}>Recent Interviews</h2>
          <div className={styles.tableContainer}>
            <table className={styles.table}>
              <thead>
                <tr>
                  <th>Role</th>
                  <th>Company</th>
                  <th>Score</th>
                  <th>Date</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {interviews.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="text-secondary" style={{ padding: '16px', fontSize: '13px' }}>
                      No interviews yet. Start one to see it here.
                    </td>
                  </tr>
                ) : interviews.slice().reverse().slice(0, 8).map((interview) => (
                  <tr 
                    key={interview.id} 
                    className={styles.tableRow}
                    onClick={() => router.push(`/reports/${interview.id}`)}
                  >
                    <td>{interview.role}</td>
                    <td className="text-secondary">{interview.company}</td>
                    <td className={styles.monoCell}>{interview.score ?? '--'}</td>
                    <td className={`${styles.monoCell} text-secondary`}>{interview.date}</td>
                    <td><span className={styles.badge}>{interview.status}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section className={styles.section}>
          <h2 className={styles.sectionHeader}>Session Snapshot</h2>
          <div className={styles.breakdownContainer}>
            {breakdown.map((item) => (
              <div key={item.category} className={styles.breakdownItem}>
                <div className={styles.breakdownLabel}>{item.category}</div>
                <div className={styles.breakdownTrack}>
                  <div 
                    className={styles.breakdownFill} 
                    style={{ width: `${Math.min(100, item.score)}%` }} 
                  />
                </div>
                <div className={styles.breakdownScore}>{item.score}</div>
              </div>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}
